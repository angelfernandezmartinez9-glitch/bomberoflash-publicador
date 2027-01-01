#!/usr/bin/env python3
"""Publicador automático de BomberoFlash para Instagram.

Lee cola.json y publica en Instagram los posts cuya fecha ya ha llegado, usando la
API oficial de Instagram (Instagram API with Instagram Login). Solo usa la librería
estándar de Python, así que no hace falta instalar nada.

Modos:
  python publicador/publicar.py              publica lo que toque (por defecto)
  python publicador/publicar.py --simular    enseña lo que publicaría, sin tocar Instagram
  python publicador/publicar.py --comprobar  comprueba el token y el cupo diario
  python publicador/publicar.py --renovar    renueva el token y lo deja en el fichero TOKEN_OUT

Tipos de entrada en cola.json ("tipo"):
  imagen / carrusel  "imagenes": 1 a 10 JPG y "texto"
  historia           "imagenes": [un JPG] o "video": "media/....mp4" (sin texto: Instagram no lo admite)

Historias pegadas (pregunta y respuesta):
  Una entrada con "tras": "<id>" (o cuyo id acaba en "_respuesta" y existe el mismo id
  acabado en "_pregunta") sale SIEMPRE justo después de esa: en la misma ejecución,
  PAUSA_PEGADA_SEG segundos después (60 por defecto) y sin nada entre medias, sea cual
  sea su "fecha". Nunca sale antes que aquella.
  reel               "video": "media/....mp4" y "texto"; "solo_reels": true para no sacarlo en el feed

Variables de entorno:
  IG_ACCESS_TOKEN    token de larga duración de la cuenta de Instagram (obligatorio salvo al simular)
  IG_USER_ID         id de la cuenta de Instagram (si falta, se consulta)
  MEDIA_BASE_URL     URL pública de la carpeta del repositorio donde están las imágenes
                     (por defecto, raw.githubusercontent.com de este repositorio)
  IG_API_VERSION     versión de la API (por defecto v23.0)
  MAX_POR_EJECUCION  posts como máximo por ejecución (por defecto 1)
  TOKEN_OUT          fichero donde --renovar escribe el token nuevo
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLA = os.path.join(RAIZ, "cola.json")
VERSION = os.environ.get("IG_API_VERSION", "v23.0")


def es_token_facebook():
    """Los tokens del inicio de sesión unificado/Facebook empiezan por EAA y van por graph.facebook.com."""
    return os.environ.get("IG_ACCESS_TOKEN", "").strip().startswith("EAA")


def api():
    host = "graph.facebook.com" if es_token_facebook() else "graph.instagram.com"
    return f"https://{host}/{VERSION}"
MAX_INTENTOS = 3
PAUSA_PEGADA = int(os.environ.get("PAUSA_PEGADA_SEG", "60"))


class ErrorInstagram(Exception):
    pass


class ErrorGuardado(Exception):
    """No se pudo subir cola.json a GitHub. No es un fallo de Instagram: no cuenta como intento."""


def llamar(metodo, ruta, **params):
    """Llama a la API de Instagram y devuelve el JSON de la respuesta."""
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        raise ErrorInstagram("Falta IG_ACCESS_TOKEN (el secreto de GitHub con el token de Instagram).")
    params["access_token"] = token
    datos = urllib.parse.urlencode(params).encode()
    url = ruta if ruta.startswith("http") else f"{api()}/{ruta}"
    if metodo == "GET":
        peticion = urllib.request.Request(f"{url}?{datos.decode()}")
    else:
        peticion = urllib.request.Request(url, data=datos, method="POST")
    try:
        with urllib.request.urlopen(peticion, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode(errors="replace")
        try:
            detalle = json.loads(cuerpo).get("error", {}).get("message", cuerpo)
        except ValueError:
            detalle = cuerpo
        raise ErrorInstagram(f"Instagram respondió {e.code}: {detalle}") from None


def id_cuenta():
    uid = os.environ.get("IG_USER_ID", "").strip()
    if uid:
        return uid
    if es_token_facebook():
        raise ErrorInstagram("Con este tipo de token hace falta el secreto IG_USER_ID (el ID de Instagram).")
    return str(llamar("GET", "me", fields="user_id")["user_id"])


def esperar_contenedor(contenedor, maximo=120):
    """Espera a que Instagram termine de procesar la imagen o el carrusel."""
    inicio = time.time()
    while True:
        estado = llamar("GET", contenedor, fields="status_code").get("status_code")
        if estado == "FINISHED":
            return
        if estado in ("ERROR", "EXPIRED"):
            raise ErrorInstagram(f"Instagram no pudo procesar el contenido ({estado}).")
        if time.time() - inicio > maximo:
            raise ErrorInstagram("Instagram tardó demasiado en procesar el contenido.")
        time.sleep(4)


def url_publica(ruta):
    base = os.environ.get("MEDIA_BASE_URL", "").strip()
    if not base:
        repo = os.environ.get("GITHUB_REPOSITORY")
        rama = os.environ.get("GITHUB_REF_NAME", "main")
        if not repo:
            raise ErrorInstagram("Falta MEDIA_BASE_URL (la dirección pública de las imágenes).")
        base = f"https://raw.githubusercontent.com/{repo}/{rama}/"
    return base.rstrip("/") + "/" + urllib.parse.quote(ruta.lstrip("/"))


def es_video(ruta):
    return ruta.lower().rsplit(".", 1)[-1] in ("mp4", "mov")


def contenedor_simple(uid, url, **extra):
    """Crea el contenedor de una imagen o un vídeo sueltos (post, historia o reel)."""
    if es_video(url):
        return llamar("POST", f"{uid}/media", video_url=url, **extra)["id"]
    return llamar("POST", f"{uid}/media", image_url=url, **extra)["id"]


def extra_encuesta(post):
    """Encuesta nativa de Instagram debajo del texto (A/B/C/D) en reels y posts.

    En cola.json: "encuesta": ["Opción A", "Opción B", "Opción C"] (de 2 a 4, máximo 25
    caracteres cada una). El texto del post hace de pregunta. Dura 3 días; con
    "encuesta_abierta": true se queda abierta siempre. Solo funciona con el token de
    Facebook (EAA...). Las historias no admiten encuestas por la API.
    """
    opciones = post.get("encuesta")
    if not opciones:
        return {}
    if not isinstance(opciones, list) or not 2 <= len(opciones) <= 4:
        raise ErrorInstagram("La encuesta necesita entre 2 y 4 opciones.")
    opciones = [str(o).strip() for o in opciones]
    for o in opciones:
        if not 1 <= len(o) <= 25:
            raise ErrorInstagram(f"Opción de encuesta de 1 a 25 caracteres: «{o}» tiene {len(o)}.")
    if not (post.get("texto") or "").strip():
        raise ErrorInstagram("Una encuesta necesita texto: el texto del post es la pregunta.")
    valor = json.dumps(dict(zip(["option_a", "option_b", "option_c", "option_d"], opciones)),
                       ensure_ascii=False, separators=(",", ":"))
    if len(valor) > 200:
        raise ErrorInstagram("Las opciones de la encuesta suman demasiado (máximo 200 caracteres).")
    extra = {"poll_attachment": valor}
    if post.get("encuesta_abierta"):
        extra["is_poll_duration_extended"] = "true"
    return extra


def crear_con_encuesta(post, crear):
    """Crea el contenedor con la encuesta; si Instagram la rechaza, lo crea sin ella.

    Así una encuesta nunca deja la publicación sin salir: se avisa en el registro.
    """
    encuesta = extra_encuesta(post)
    if not encuesta:
        return crear({})
    try:
        return crear(encuesta)
    except ErrorInstagram as e:
        resumen(f"⚠️ Instagram no ha aceptado la encuesta de {post.get('id', '?')} ({e}); se publica sin ella.")
        return crear({})


def publicar_post(post, uid):
    tipo = post.get("tipo", "imagen")
    if tipo == "reel":
        video = url_publica(post["video"])
        extra = {}
        if post.get("portada_ms") is not None:
            # Fotograma de portada (milisegundos desde el inicio). Sin él, Instagram
            # elige uno al azar y a veces sale una palabra suelta de los subtítulos.
            extra["thumb_offset"] = int(post["portada_ms"])
        if post.get("portada"):
            # Portada propia (imagen 1080x1920 en media/portadas/). Manda sobre portada_ms.
            extra["cover_url"] = url_publica(post["portada"])
        if post.get("prueba"):
            # Reel de prueba: Instagram lo enseña solo a quien NO nos sigue.
            # "auto" (o true): si funciona bien, Instagram lo pasa solo a los seguidores
            # (SS_PERFORMANCE). "manual": se queda de prueba hasta pasarlo a mano en la app.
            estrategia = "MANUAL" if str(post["prueba"]).lower() == "manual" else "SS_PERFORMANCE"
            extra["trial_params"] = json.dumps({"graduation_strategy": estrategia})
        contenedor = crear_con_encuesta(post, lambda enc: llamar(
            "POST", f"{uid}/media", media_type="REELS", video_url=video,
            caption=post.get("texto", ""),
            share_to_feed="false" if post.get("solo_reels") else "true",
            **extra, **enc)["id"])
        esperar_contenedor(contenedor, maximo=600)
    elif tipo == "historia":
        # Una historia no lleva texto: lo que se quiera decir va dentro de la imagen o el vídeo.
        ruta = post.get("video") or post["imagenes"][0]
        contenedor = contenedor_simple(uid, url_publica(ruta), media_type="STORIES")
        esperar_contenedor(contenedor, maximo=600 if es_video(ruta) else 120)
    else:
        imagenes = [url_publica(r) for r in post["imagenes"]]
        if not 1 <= len(imagenes) <= 10:
            raise ErrorInstagram("Un post necesita entre 1 y 10 imágenes.")
        if len(imagenes) == 1:
            contenedor = crear_con_encuesta(post, lambda enc: llamar(
                "POST", f"{uid}/media", image_url=imagenes[0], caption=post["texto"], **enc)["id"])
        else:
            hijos = []
            for url in imagenes:
                hijo = llamar("POST", f"{uid}/media", image_url=url, is_carousel_item="true")["id"]
                esperar_contenedor(hijo)
                hijos.append(hijo)
            contenedor = crear_con_encuesta(post, lambda enc: llamar(
                "POST", f"{uid}/media", media_type="CAROUSEL",
                children=",".join(hijos), caption=post["texto"], **enc)["id"])
        esperar_contenedor(contenedor)
    esperar_contenedor(contenedor)
    media_id = llamar("POST", f"{uid}/media_publish", creation_id=contenedor)["id"]
    try:
        enlace = llamar("GET", media_id, fields="permalink").get("permalink", "")
    except ErrorInstagram:
        enlace = ""
    return media_id, enlace


def cargar_cola():
    with open(COLA, encoding="utf-8") as f:
        return json.load(f)


def guardar_cola(cola):
    with open(COLA, "w", encoding="utf-8") as f:
        json.dump(cola, f, ensure_ascii=False, indent=2)
        f.write("\n")


def va_tras(cola, post):
    """Id del post al que va pegado (la pregunta de una respuesta) o None."""
    if post.get("tras"):
        return post["tras"]
    pid = post.get("id", "")
    if pid.endswith("_respuesta"):
        pregunta = pid[: -len("_respuesta")] + "_pregunta"
        if buscar_post(cola, pregunta):
            return pregunta
    return None


def pegados_a(cola, post_id):
    """Posts pendientes que tienen que salir justo después de post_id."""
    return [p for p in cola["posts"]
            if p.get("estado", "pendiente") == "pendiente" and va_tras(cola, p) == post_id
            and ("redes" not in p or "instagram" in p["redes"])]  # los de solo TikTok no van a Instagram


def pendientes_para_ahora(cola):
    zona = ZoneInfo(cola.get("zona", "Europe/Madrid"))
    ahora = datetime.now(zona)
    listos = []
    for post in cola["posts"]:
        if post.get("estado", "pendiente") != "pendiente":
            continue
        previo = va_tras(cola, post)
        if previo and (buscar_post(cola, previo) or {}).get("estado") != "publicado":
            continue  # la respuesta nunca sale antes que su pregunta; sale pegada a ella
        if "redes" in post and "instagram" not in post["redes"]:
            continue  # solo para TikTok (publicador/tiktok.py)
        fecha = datetime.strptime(post["fecha"], "%Y-%m-%d %H:%M").replace(tzinfo=zona)
        if fecha <= ahora:
            listos.append((fecha, post))
    listos.sort(key=lambda p: p[0])
    return [p for _, p in listos]


def resumen(texto):
    ruta = os.environ.get("GITHUB_STEP_SUMMARY")
    print(texto)
    if ruta:
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(texto + "\n")


def hay_atraso_reciente(cola, listos):
    """Si el primer post lleva más de 2 h de retraso (el publicador estuvo parado),
    no publica si ya salió otro en las últimas 20 h: así los atrasados salen de uno en uno al día."""
    zona = ZoneInfo(cola.get("zona", "Europe/Madrid"))
    ahora = datetime.now(zona)
    primero = datetime.strptime(listos[0]["fecha"], "%Y-%m-%d %H:%M").replace(tzinfo=zona)
    if (ahora - primero).total_seconds() < 2 * 3600:
        return False
    fechas = [datetime.fromisoformat(p["publicado_en"]) for p in cola["posts"]
              if p.get("publicado_en") and p.get("tipo") != "historia"]
    return bool(fechas) and (ahora - max(fechas)).total_seconds() < 20 * 3600


def en_github():
    return os.environ.get("GITHUB_ACTIONS") == "true"


def git(*args):
    return subprocess.run(["git", "-C", RAIZ, *args], capture_output=True, text=True)


def cambiar_en_remoto(cambio, mensaje):
    """Aplica cambio(cola) sobre la cola más reciente de origin/main y la sube en el acto.

    Así dos ejecuciones de «Publicar» que se solapen no pueden publicar el mismo post:
    la segunda ve el post ya «publicando» o «publicado». Si cambio devuelve False no se
    sube nada. Si otra ejecución sube antes, se repite con su versión.
    Solo en GitHub Actions; en local se trabaja con el cola.json del disco."""
    if not en_github():
        cola = cargar_cola()
        resultado = cambio(cola)
        if resultado is not False:
            guardar_cola(cola)
        return resultado
    for _ in range(6):
        if git("fetch", "-q", "origin", "main").returncode != 0:
            time.sleep(5)
            continue
        git("reset", "-q", "--hard", "origin/main")
        cola = cargar_cola()
        resultado = cambio(cola)
        if resultado is False:
            return False
        guardar_cola(cola)
        git("add", "cola.json")
        git("-c", "user.name=publicador-bomberoflash",
            "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit", "-q", "-m", mensaje)
        if git("push", "-q", "origin", "HEAD:main").returncode == 0:
            return resultado
        time.sleep(3)
    raise ErrorGuardado("No se pudo guardar cola.json en GitHub (6 intentos).")


def buscar_post(cola, post_id):
    return next((p for p in cola["posts"] if p.get("id") == post_id), None)


def ya_en_instagram(uid, post):
    """Busca entre las últimas publicaciones de la cuenta una con el mismo texto (últimas 24 h).
    Es la última red de seguridad contra duplicados. Las historias no llevan texto: no se comprueban."""
    texto = (post.get("texto") or "").strip()
    if post.get("tipo") == "historia" or not texto:
        return None
    try:
        datos = llamar("GET", f"{uid}/media", fields="caption,timestamp,permalink", limit="10").get("data", [])
    except ErrorInstagram:
        return None
    limite = datetime.now(ZoneInfo("UTC")) - timedelta(hours=24)
    for m in datos:
        try:
            cuando = datetime.strptime(m.get("timestamp", ""), "%Y-%m-%dT%H:%M:%S%z")
        except ValueError:
            continue
        if cuando >= limite and (m.get("caption") or "").strip() == texto:
            return m.get("id"), m.get("permalink", "")
    return None


def modo_publicar(simular=False):
    cola = cargar_cola()
    listos = pendientes_para_ahora(cola)
    maximo = int(os.environ.get("MAX_POR_EJECUCION", "1"))
    if not listos:
        resumen("No hay nada que publicar ahora.")
        return 0
    # Las historias van aparte: salen todas las que toquen, en orden, y no cuentan para el límite.
    historias = [p for p in listos if p.get("tipo") == "historia"]
    feed = [p for p in listos if p.get("tipo") != "historia"]
    if feed and hay_atraso_reciente(cola, feed):
        resumen(f"Hay {len(feed)} post(s) atrasados; el siguiente saldrá cuando pasen 20 h desde el último.")
        feed = []
    listos = historias + feed[:maximo]
    if not listos:
        return 0
    if not simular and not os.environ.get("IG_ACCESS_TOKEN", "").strip():
        # Aún sin conectar Instagram (CONFIGURAR.md): esperar sin dar error cada hora.
        resumen(f"Esperando el token de Instagram. Hay {len(listos)} post(s) listos; saldrán cuando esté configurado.")
        return 0
    # Cada post lleva detrás, en el acto, los que van pegados a él (la respuesta tras su pregunta).
    pegada = set()
    ordenados = []
    for post in listos:
        if post["id"] in {p["id"] for p in ordenados}:
            continue
        ordenados.append(post)
        for p in pegados_a(cola, post["id"]):
            ordenados = [x for x in ordenados if x["id"] != p["id"]] + [p]
            pegada.add(p["id"])
    listos = ordenados
    uid = None if simular else id_cuenta()
    fallos = 0
    publicados = set()
    for post in listos:
        if post["id"] in pegada:
            previo = va_tras(cola, post)
            if not simular and previo not in publicados and (buscar_post(cola, previo) or {}).get("estado") != "publicado":
                resumen(f"{post['id']} espera a que salga {previo}.")
                continue
            if simular:
                resumen(f"[simulación] {PAUSA_PEGADA} s después, pegada a {previo}:")
            elif previo in publicados:
                time.sleep(PAUSA_PEGADA)
        if simular:
            archivos = [post["video"]] if post.get("video") else post.get("imagenes", [])
            resumen(f"[simulación] {post['fecha']} · {post.get('tipo', 'imagen')} · {post['id']} · {len(archivos)} archivo(s)")
            for r in archivos:
                print("   ", url_publica(r) if os.environ.get("MEDIA_BASE_URL") or os.environ.get("GITHUB_REPOSITORY") else r)
            continue
        zona = ZoneInfo(cola.get("zona", "Europe/Madrid"))

        def reservar(c, pid=post["id"]):
            p = buscar_post(c, pid)
            if not p or p.get("estado", "pendiente") != "pendiente":
                return False
            p["estado"] = "publicando"
            p["publicando_desde"] = datetime.now(zona).isoformat(timespec="minutes")
            return True

        try:
            reservado = cambiar_en_remoto(reservar, f"Cola: publicando {post['id']}")
        except ErrorGuardado as g:
            fallos += 1
            resumen(f"No publico {post['id']}: {g}")
            continue
        if not reservado:
            resumen(f"{post['id']} ya lo está publicando otra ejecución o ya salió: no lo repito.")
            continue
        try:
            previo = ya_en_instagram(uid, post)
            if previo:
                media_id, enlace = previo
                resumen(f"{post['id']} ya estaba en Instagram ({enlace or media_id}): no lo repito.")
            else:
                media_id, enlace = publicar_post(post, uid)
                resumen(f"Publicado {post['id']} · {enlace or media_id}")
        except ErrorInstagram as e:
            fallos += 1
            resumen(f"ERROR en {post['id']}: {e}")

            def fallo(c, pid=post["id"], error=str(e)):
                p = buscar_post(c, pid)
                if not p:
                    return False
                p["intentos"] = p.get("intentos", 0) + 1
                p["error"] = error
                p["estado"] = "error" if p["intentos"] >= MAX_INTENTOS else "pendiente"
                p.pop("publicando_desde", None)
                return True

            try:
                cambiar_en_remoto(fallo, f"Cola: error en {post['id']}")
            except ErrorGuardado as g:
                # Se queda en «publicando»: no se reintenta solo, pero tampoco se duplica.
                resumen(f"AVISO: {g} {post['id']} se queda en «publicando»; revísalo a mano.")
            continue

        def hecho(c, pid=post["id"], media_id=media_id, enlace=enlace):
            p = buscar_post(c, pid)
            if not p:
                return False
            p.update(estado="publicado", instagram_id=media_id, enlace=enlace,
                     publicado_en=datetime.now(zona).isoformat(timespec="minutes"))
            p.pop("error", None)
            p.pop("publicando_desde", None)
            return True

        publicados.add(post["id"])
        try:
            cambiar_en_remoto(hecho, f"Cola: publicado {post['id']}")
        except ErrorGuardado as g:
            # Ya está en Instagram: nunca volver a «pendiente». En GitHub sigue en «publicando»
            # (nadie lo repite) y el último paso del flujo intenta guardar el cola.json local.
            fallos += 1
            local = cargar_cola()
            if hecho(local):
                guardar_cola(local)
            resumen(f"AVISO: {post['id']} salió ({enlace or media_id}), pero {g}")
    return 1 if fallos else 0


def modo_comprobar():
    uid = os.environ.get("IG_USER_ID", "").strip()
    if es_token_facebook():
        if not uid:
            raise ErrorInstagram("Con este tipo de token hace falta el secreto IG_USER_ID (el ID de Instagram).")
        yo = llamar("GET", uid, fields="username")
        yo["user_id"] = uid
    else:
        yo = llamar("GET", "me", fields="user_id,username")
        uid = uid or yo["user_id"]
    cupo = llamar("GET", f"{uid}/content_publishing_limit", fields="quota_usage,config")
    usado = cupo.get("data", [{}])[0]
    resumen(f"Token válido para @{yo.get('username')} (id {yo.get('user_id')}).")
    resumen(f"Publicaciones por API en las últimas 24 h: {usado.get('quota_usage', '?')} "
            f"de {usado.get('config', {}).get('quota_total', '?')}.")
    cola = cargar_cola()
    pend = [p for p in cola["posts"] if p.get("estado", "pendiente") == "pendiente"]
    resumen(f"En la cola: {len(pend)} pendientes. Próximo: {min((p['fecha'] for p in pend), default='ninguno')}.")
    return 0


def modo_renovar():
    if not os.environ.get("IG_ACCESS_TOKEN", "").strip():
        resumen("Todavía no hay token de Instagram: nada que renovar.")
        return 0
    if es_token_facebook():
        resumen("El token es de usuario del sistema o de Facebook: no caduca o no se renueva así. Nada que hacer.")
        return 0
    r = llamar("GET", "https://graph.instagram.com/refresh_access_token", grant_type="ig_refresh_token")
    nuevo = r["access_token"]
    dias = int(r.get("expires_in", 0)) // 86400
    salida = os.environ.get("TOKEN_OUT")
    if salida:
        with open(salida, "w", encoding="utf-8") as f:
            f.write(nuevo)
    resumen(f"Token renovado: vale {dias} días más.")
    return 0


if __name__ == "__main__":
    args = set(sys.argv[1:])
    try:
        if "--comprobar" in args:
            sys.exit(modo_comprobar())
        if "--renovar" in args:
            sys.exit(modo_renovar())
        sys.exit(modo_publicar(simular="--simular" in args))
    except ErrorInstagram as e:
        resumen(f"ERROR: {e}")
        sys.exit(1)
