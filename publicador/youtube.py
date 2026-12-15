#!/usr/bin/env python3
"""Publicador automático de BomberoFlash para YouTube Shorts.

Sube a YouTube, como Short público, cada reel de cola.json a su hora (la misma que en
Instagram), con la API oficial de YouTube (YouTube Data API v3). Es gratis y solo usa la
librería estándar de Python.

Modos:
  python publicador/youtube.py              sube lo que toque (por defecto)
  python publicador/youtube.py --simular    enseña lo que subiría, sin tocar YouTube
  python publicador/youtube.py --comprobar  comprueba la conexión con el canal
  python publicador/youtube.py --conectar   cambia el código de autorización (YT_CODIGO)
                                            por la clave permanente y la deja en TOKEN_OUT

Qué se sube:
  - Solo reels (vídeo vertical de menos de 3 minutos = Short). Ni carruseles ni historias.
  - Solo los de fecha desde "youtube_desde" (en cola.json).
  - No los reels de prueba ("prueba"), que son variantes de un reel que ya sale.
  - Un post puede llevar "redes" (si no incluye "youtube", no sale aquí), "titulo_youtube"
    y "texto_youtube" para usar otro título u otra descripción.
  El estado queda en el apartado "youtube" de cada post: publicado (con el id del vídeo),
  pendiente o error.

Variables de entorno:
  YT_CLIENT_ID, YT_CLIENT_SECRET   del cliente OAuth de Google Cloud (CONFIGURAR_YOUTUBE.md)
  YT_REFRESH_TOKEN                 clave permanente del canal (la deja --conectar)
  YT_REDIRECT_URI                  la misma que en Google Cloud (por defecto, la página
                                   youtube/ de GitHub Pages)
  YT_PRIVACIDAD                    public (por defecto), unlisted o private
  TOKEN_OUT                        fichero donde se escribe la clave al conectar
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLA = os.path.join(RAIZ, "cola.json")
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
SUBIDA = "https://www.googleapis.com/upload/youtube/v3/videos"
MAX_INTENTOS = 3
CATEGORIA_EDUCACION = "27"

# En YouTube no hay privado automático: la llamada a comentar se cambia por el enlace.
CTA_YOUTUBE = "🔗 Prueba Bombero Flash 7 días gratis: https://bomberoflash.es/yt"  # /yt lleva la etiqueta utm_source=youtube (15-12)


class ErrorYouTube(Exception):
    pass


# ---------------------------------------------------------------- llamadas a la API

def _peticion(url, datos=None, cabeceras=None, metodo=None, json_cuerpo=None, devolver_cabeceras=False):
    cabeceras = dict(cabeceras or {})
    if json_cuerpo is not None:
        datos = json.dumps(json_cuerpo).encode()
        cabeceras["Content-Type"] = "application/json; charset=UTF-8"
    peticion = urllib.request.Request(url, data=datos, headers=cabeceras, method=metodo)
    try:
        with urllib.request.urlopen(peticion, timeout=600) as r:
            cuerpo = r.read().decode() or "{}"
            info = dict(r.headers)
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode(errors="replace")
        raise ErrorYouTube(f"YouTube respondió {e.code}: {_detalle(cuerpo)}") from None
    try:
        respuesta = json.loads(cuerpo)
    except ValueError:
        respuesta = {}
    return (respuesta, info) if devolver_cabeceras else respuesta


def _detalle(cuerpo):
    try:
        j = json.loads(cuerpo)
    except ValueError:
        return cuerpo[:300]
    e = j.get("error")
    if isinstance(e, dict):
        motivos = ", ".join(x.get("reason", "") for x in e.get("errors", []) if x.get("reason"))
        return f"{e.get('message', '')} {('(' + motivos + ')') if motivos else ''}".strip()
    return f"{e} · {j.get('error_description', '')}"


def pedir_token(**campos):
    cliente = os.environ.get("YT_CLIENT_ID", "").strip()
    secreto = os.environ.get("YT_CLIENT_SECRET", "").strip()
    if not cliente or not secreto:
        raise ErrorYouTube("Faltan los secretos YT_CLIENT_ID y YT_CLIENT_SECRET (CONFIGURAR_YOUTUBE.md).")
    campos.update(client_id=cliente, client_secret=secreto)
    return _peticion(TOKEN_URL, datos=urllib.parse.urlencode(campos).encode(),
                     cabeceras={"Content-Type": "application/x-www-form-urlencoded"}, metodo="POST")


def token_de_acceso():
    refresco = os.environ.get("YT_REFRESH_TOKEN", "").strip()
    if not refresco:
        raise ErrorYouTube("Falta el secreto YT_REFRESH_TOKEN (conecta el canal: CONFIGURAR_YOUTUBE.md).")
    return pedir_token(grant_type="refresh_token", refresh_token=refresco)["access_token"]


def canal(token):
    r = _peticion(f"{API}/channels?part=snippet,statistics&mine=true",
                  cabeceras={"Authorization": f"Bearer {token}"})
    items = r.get("items", [])
    if not items:
        raise ErrorYouTube("La cuenta conectada no tiene canal de YouTube: créalo en youtube.com y vuelve a conectar.")
    return items[0]


# ---------------------------------------------------------------- textos

def _limpiar(texto):
    # YouTube no admite < ni > en título ni descripción.
    return texto.replace("<", "‹").replace(">", "›")


def descripcion_youtube(post):
    if post.get("texto_youtube"):
        texto = post["texto_youtube"].strip()
    else:
        salida, cambiado = [], False
        for linea in post.get("texto", "").splitlines():
            if (re.search(r"(?i)\bcomenta\b", linea) or re.search(r"(?i)enlace en (la|mi) (bio|perfil)", linea)) \
                    and not re.search(r"(?i)comenta\s+a\s+o\s+b", linea):
                if not cambiado:
                    salida.append(CTA_YOUTUBE)
                    cambiado = True
                continue
            salida.append(linea)
        texto = "\n".join(salida).strip()
        if not cambiado:
            texto = f"{texto}\n\n{CTA_YOUTUBE}"
    if "#shorts" not in texto.lower():
        texto += "\n#Shorts"
    texto = _limpiar(texto)
    return texto if len(texto.encode()) <= 4900 else texto[:3000].rstrip() + "…"


def titulo_youtube(post):
    if post.get("titulo_youtube"):
        t = post["titulo_youtube"].strip()
    else:
        t = next((l.strip() for l in post.get("texto", "").splitlines() if l.strip()), post["id"])
    t = re.sub(r"\s+", " ", _limpiar(t))
    if len(t) > 90:
        corte = t[:90].rsplit(" ", 1)[0]
        t = corte.rstrip(",.:;·-") + "…"
    return t + " #Shorts" if len(t) <= 91 else t


# ---------------------------------------------------------------- subir

def subir_short(token, post):
    ruta = os.path.join(RAIZ, post["video"])
    if not os.path.exists(ruta):
        raise ErrorYouTube(f"No encuentro el vídeo {post['video']}.")
    tam = os.path.getsize(ruta)
    privacidad = os.environ.get("YT_PRIVACIDAD", "public").strip() or "public"
    meta = {
        "snippet": {
            "title": titulo_youtube(post),
            "description": descripcion_youtube(post),
            "tags": ["bomberos", "oposiciones bombero", "test bombero", "bombero flash", "oposiciones"],
            "categoryId": CATEGORIA_EDUCACION,
            "defaultLanguage": "es",
            "defaultAudioLanguage": "es",
        },
        "status": {"privacyStatus": privacidad, "selfDeclaredMadeForKids": False,
                   "embeddable": True, "license": "youtube"},
    }
    _, info = _peticion(f"{SUBIDA}?uploadType=resumable&part=snippet,status", json_cuerpo=meta, metodo="POST",
                        cabeceras={"Authorization": f"Bearer {token}", "X-Upload-Content-Type": "video/mp4",
                                   "X-Upload-Content-Length": str(tam)}, devolver_cabeceras=True)
    destino = info.get("Location") or info.get("location")
    if not destino:
        raise ErrorYouTube("YouTube no dio dirección de subida.")
    with open(ruta, "rb") as f:
        datos = f.read()
    r = _peticion(destino, datos=datos, metodo="PUT",
                  cabeceras={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4"})
    if not r.get("id"):
        raise ErrorYouTube(f"La subida no devolvió el id del vídeo: {str(r)[:200]}")
    return r["id"], r.get("status", {}).get("privacyStatus", privacidad)


# ---------------------------------------------------------------- cola

def cargar_cola():
    with open(COLA, encoding="utf-8") as f:
        return json.load(f)


def guardar_cola(cola):
    with open(COLA, "w", encoding="utf-8") as f:
        json.dump(cola, f, ensure_ascii=False, indent=2)
        f.write("\n")


def va_a_youtube(post, cola):
    if post.get("tipo") != "reel" or post.get("estado") == "archivado" or post.get("prueba"):
        return False
    redes = post.get("redes")
    if redes is not None and "youtube" not in redes:
        return False
    desde = cola.get("youtube_desde")
    return bool(desde) and post["fecha"] >= desde


def pendientes(cola):
    zona = ZoneInfo(cola.get("zona", "Europe/Madrid"))
    ahora = datetime.now(zona)
    listos = []
    for post in cola["posts"]:
        if not va_a_youtube(post, cola):
            continue
        if post.get("youtube", {}).get("estado", "pendiente") != "pendiente":
            continue
        fecha = datetime.strptime(post["fecha"], "%Y-%m-%d %H:%M").replace(tzinfo=zona)
        if fecha <= ahora:
            listos.append((fecha, post))
    listos.sort(key=lambda p: p[0])
    return [p for _, p in listos]


def resumen(texto):
    print(texto)
    ruta = os.environ.get("GITHUB_STEP_SUMMARY")
    if ruta:
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(texto + "\n")


# ---------------------------------------------------------------- modos

def modo_publicar(simular=False):
    cola = cargar_cola()
    listos = pendientes(cola)
    if not listos:
        resumen("YouTube: no hay nada que subir ahora.")
        return 0
    lote = listos[:1]  # uno por ejecución: si hay atrasados, salen de uno en uno
    if simular:
        for post in lote:
            resumen(f"[simulación YouTube] {post['fecha']} · {post['id']}")
            print("    título:", titulo_youtube(post))
            print("    descripción:", descripcion_youtube(post).replace("\n", " ⏎ ")[:300])
        return 0
    if not os.environ.get("YT_REFRESH_TOKEN", "").strip():
        resumen(f"YouTube: esperando a que se conecte el canal. Hay {len(listos)} Short(s) listos.")
        return 0
    token = token_de_acceso()
    zona = ZoneInfo(cola.get("zona", "Europe/Madrid"))
    fallos = 0
    for post in lote:
        yt = post.setdefault("youtube", {})
        try:
            vid, priv = subir_short(token, post)
            yt.update(estado="publicado", id=vid, url=f"https://youtube.com/shorts/{vid}", privacidad=priv,
                      publicado_en=datetime.now(zona).isoformat(timespec="minutes"))
            yt.pop("error", None)
            resumen(f"YouTube: {post['id']} subido ({priv}): https://youtube.com/shorts/{vid}")
        except (ErrorYouTube, KeyError, OSError) as e:
            fallos += 1
            yt["intentos"] = yt.get("intentos", 0) + 1
            yt["error"] = str(e)
            yt["estado"] = "error" if yt["intentos"] >= MAX_INTENTOS else "pendiente"
            resumen(f"YouTube: ERROR en {post['id']} (intento {yt['intentos']}): {e}")
            if "quota" in str(e).lower():
                yt["intentos"] -= 1  # sin cupo hoy: se reintenta mañana sin gastar intento
                yt["estado"] = "pendiente"
        guardar_cola(cola)
    return 1 if fallos else 0


def modo_comprobar():
    if not os.environ.get("YT_REFRESH_TOKEN", "").strip():
        resumen("YouTube: todavía sin conectar (CONFIGURAR_YOUTUBE.md).")
        return 0
    c = canal(token_de_acceso())
    sn, st = c.get("snippet", {}), c.get("statistics", {})
    resumen(f"YouTube conectado: canal «{sn.get('title')}» ({st.get('subscriberCount', '?')} suscriptores, "
            f"{st.get('videoCount', '?')} vídeos).")
    cola = cargar_cola()
    pend = [p for p in cola["posts"] if va_a_youtube(p, cola)
            and p.get("youtube", {}).get("estado", "pendiente") == "pendiente"]
    resumen(f"En la cola de YouTube: {len(pend)} Shorts pendientes. Próximo: "
            f"{min((p['fecha'] for p in pend), default='ninguno')}.")
    return 0


def modo_conectar():
    codigo = urllib.parse.unquote(os.environ.get("YT_CODIGO", "").strip())
    if not codigo:
        raise ErrorYouTube("Falta el código de Google (pégalo al lanzar «Conectar YouTube»).")
    redireccion = os.environ.get("YT_REDIRECT_URI", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if not redireccion and "/" in repo:
        dueno, nombre = repo.split("/", 1)
        redireccion = f"https://{dueno.lower()}.github.io/{nombre}/youtube/"
    r = pedir_token(grant_type="authorization_code", code=codigo, redirect_uri=redireccion)
    if not r.get("refresh_token"):
        raise ErrorYouTube("Google no dio clave permanente. Vuelve a conectar desde la página (pide permiso otra vez).")
    salida = os.environ.get("TOKEN_OUT")
    if salida:
        with open(salida, "w", encoding="utf-8") as f:
            f.write(r["refresh_token"])
    c = canal(r["access_token"])
    resumen(f"Canal de YouTube conectado: «{c.get('snippet', {}).get('title')}». Permisos: {r.get('scope')}.")
    return 0


if __name__ == "__main__":
    args = set(sys.argv[1:])
    try:
        if "--comprobar" in args:
            sys.exit(modo_comprobar())
        if "--conectar" in args:
            sys.exit(modo_conectar())
        sys.exit(modo_publicar(simular="--simular" in args))
    except ErrorYouTube as e:
        resumen(f"YouTube: ERROR: {e}")
        sys.exit(1)
