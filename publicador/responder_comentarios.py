#!/usr/bin/env python3
"""Privado automático a quien comenta los posts de BomberoFlash (sustituye a LinkDM).

Cada pocos minutos, GitHub ejecuta este script. Mira los comentarios de los posts y reels
publicados desde cola.json y, a cada persona que comenta, le manda UN privado con la tarjeta
«Probar 7 días gratis» y el enlace a /planes. Funciona con el ordenador apagado, porque corre
en GitHub y usa la API oficial de Instagram (el mismo token que el publicador).

Qué comentarios reciben privado:
  - Reels: cualquier comentario.
  - Carruseles e imágenes con «palabra_linkdm» en cola.json: solo si el comentario contiene esa
    palabra (sin mirar mayúsculas ni tildes). Sin palabra: cualquier comentario.
  - Nunca los de la propia cuenta, ni las historias.
  - Una vez por persona y post. Instagram además solo deja responder en privado una vez a cada
    comentario y durante 7 días.
  - Solo posts publicados desde DESDE (los anteriores los lleva LinkDM; así nadie recibe dos).

No escribe en los registros de GitHub (que son públicos) nombres de usuario ni textos de
comentarios: solo cuentas. En el estado guarda huellas (hash) de los comentarios y personas ya
atendidos, no los nombres.

Modos:
  python publicador/responder_comentarios.py              responde lo que toque
  python publicador/responder_comentarios.py --comprobar  lee los comentarios y dice cuántos
                                                          respondería, sin mandar nada
  python publicador/responder_comentarios.py --recientes  solo los posts de los últimos 3 días

Variables de entorno: IG_ACCESS_TOKEN, IG_USER_ID (opcional), IG_API_VERSION,
DESDE (por defecto 2026-11-29), MAX_PRIVADOS (por defecto 40 por ejecución).
"""
import hashlib
import json
import os
import sys
import unicodedata
import urllib.parse
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from publicar import ErrorInstagram, cargar_cola, id_cuenta, llamar  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESTADO = os.path.join(RAIZ, "estado", "comentarios_respondidos.json")
DESDE = os.environ.get("DESDE", "2026-11-29")
MAX_PRIVADOS = int(os.environ.get("MAX_PRIVADOS", "40"))
DIAS_VIGILANCIA = 60  # cuántos días se vigila cada post
DIAS_VENTANA = 7  # Instagram no deja responder en privado a comentarios de más de 7 días

CUENTA = "bombero_flash"
TITULO = "¡Gracias por comentar! 🔥 ¿Para qué convocatoria te preparas? Contéstame"
SUBTITULO = "Más de 500 exámenes oficiales de bombero. 7 días gratis."
BOTON = "Probar 7 días gratis"  # máximo 20 caracteres
IMAGEN = ("https://raw.githubusercontent.com/angelfernandezmartinez9-glitch/bomberoflash-publicador/"
          "main/linkdm/tarjeta-privado-prueba7-cuadrada-500.jpg")
URL = "https://bomberoflash.es/planes?utm_source=instagram&utm_medium=dm&utm_campaign={campana}#empezar"
TEXTO = ("¡Gracias por comentar! 🔥 Aquí tienes 7 días gratis para probar Bombero Flash, "
         "con más de 500 exámenes oficiales: {url}\n\n"
         "¿Para qué convocatoria te preparas? Contéstame y te digo qué exámenes de tu zona tienes dentro.")


def normal(texto):
    texto = unicodedata.normalize("NFD", texto or "").lower()
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def huella(*partes):
    return hashlib.sha256(":".join(str(p) for p in partes).encode()).hexdigest()[:20]


def cargar_estado():
    try:
        with open(ESTADO, encoding="utf-8") as f:
            estado = json.load(f)
    except FileNotFoundError:
        estado = {}
    estado.setdefault("comentarios", {})
    estado.setdefault("personas", {})
    return estado


def guardar_estado(estado):
    limite = (datetime.now(timezone.utc) - timedelta(days=DIAS_VIGILANCIA + 10)).strftime("%Y-%m-%d")
    for clave in ("comentarios", "personas"):
        estado[clave] = {h: d for h, d in sorted(estado[clave].items()) if d >= limite}
    os.makedirs(os.path.dirname(ESTADO), exist_ok=True)
    with open(ESTADO, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def campana(post):
    palabra = (post.get("palabra_linkdm") or "").strip().lower()
    if palabra and palabra != "flash":
        return palabra
    base = post["id"].split("_", 1)[-1]
    return normal(base.split("-", 1)[-1] if base[:1].isdigit() else base)[:30] or "comentario"


def posts_vigilados(cola, solo_recientes=False):
    """Posts y reels publicados desde DESDE y en los últimos días (comentarios aún contestables).

    Con solo_recientes, solo los de los últimos 3 días (las pasadas rápidas; los viejos reciben
    pocos comentarios y se miran cada varias pasadas, para no gastar llamadas a Instagram).
    """
    ahora = datetime.now(timezone.utc)
    vigilados = []
    for post in cola["posts"]:
        if post.get("estado") != "publicado" or not post.get("instagram_id"):
            continue
        if post.get("tipo") == "historia":
            continue
        publicado = post.get("publicado_en") or post.get("fecha", "")
        if publicado[:10] < DESDE:
            continue
        try:
            cuando = datetime.fromisoformat(publicado)
            if cuando.tzinfo is None:
                cuando = cuando.replace(tzinfo=timezone(timedelta(hours=1)))
        except ValueError:
            continue
        # Un post viejo puede recibir comentarios nuevos; se vigila 60 días.
        if ahora - cuando > timedelta(days=DIAS_VIGILANCIA):
            continue
        if solo_recientes and ahora - cuando > timedelta(days=3):
            continue
        vigilados.append(post)
    return vigilados


def comentarios(media_id):
    datos = llamar("GET", f"{media_id}/comments", fields="id,text,timestamp,username,from", limit=50)
    lista = list(datos.get("data", []))
    siguiente = datos.get("paging", {}).get("next")
    paginas = 0
    while siguiente and paginas < 10:
        # La URL «next» ya trae sus parámetros (cursor, token): se separan para que llamar() los rearme bien.
        partes = urllib.parse.urlsplit(siguiente)
        params = dict(urllib.parse.parse_qsl(partes.query))
        params.pop("access_token", None)
        datos = llamar("GET", f"{partes.scheme}://{partes.netloc}{partes.path}", **params)
        lista.extend(datos.get("data", []))
        siguiente = datos.get("paging", {}).get("next")
        paginas += 1
    return lista


def toca_responder(post, comentario):
    if post.get("tipo") == "reel":
        return True
    palabra = normal(post.get("palabra_linkdm") or "").strip()
    return not palabra or palabra in normal(comentario.get("text"))


def privado_del_post(post):
    """Mensaje del post: el de la prueba de 7 días, o el propio si cola.json trae «privado».

    «privado» admite: enlace, titulo (máx. 80), subtitulo (máx. 80), boton (máx. 20), imagen
    (URL; "" para sin imagen) y texto (el de reserva si Instagram no acepta la tarjeta; puede
    llevar {url}). Lo que falte se toma de la prueba de 7 días.
    """
    propio = post.get("privado") or {}
    url = propio.get("enlace") or URL.format(campana=campana(post))
    return {
        "url": url,
        "titulo": (propio.get("titulo") or TITULO)[:80],
        "subtitulo": (propio.get("subtitulo") or SUBTITULO)[:80],
        "boton": (propio.get("boton") or BOTON)[:20],
        "imagen": propio.get("imagen", IMAGEN),
        "texto": (propio.get("texto") or TEXTO).replace("{url}", url),
    }


def mandar_privado(uid, comentario_id, m):
    destinatario = json.dumps({"comment_id": comentario_id})
    elemento = {
        "title": m["titulo"], "subtitle": m["subtitulo"],
        "default_action": {"type": "web_url", "url": m["url"]},
        "buttons": [{"type": "web_url", "url": m["url"], "title": m["boton"]}],
    }
    if m["imagen"]:
        elemento["image_url"] = m["imagen"]
    tarjeta = {"attachment": {"type": "template", "payload": {"template_type": "generic", "elements": [elemento]}}}
    try:
        llamar("POST", f"{uid}/messages", recipient=destinatario, message=json.dumps(tarjeta, ensure_ascii=False))
        return "tarjeta"
    except ErrorInstagram as e:
        if "template" not in str(e).lower() and "attachment" not in str(e).lower() and "(#100)" not in str(e):
            raise
    llamar("POST", f"{uid}/messages", recipient=destinatario,
           message=json.dumps({"text": m["texto"]}, ensure_ascii=False))
    return "texto"


def principal(comprobar=False, solo_recientes=False):
    if not os.environ.get("IG_ACCESS_TOKEN"):
        print("Falta IG_ACCESS_TOKEN: no hago nada.")
        return 0
    uid = id_cuenta()
    cola = cargar_cola()
    estado = cargar_estado()
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    limite_comentario = datetime.now(timezone.utc) - timedelta(days=DIAS_VENTANA)
    vigilados = posts_vigilados(cola, solo_recientes)
    print(f"Posts vigilados: {len(vigilados)} (publicados desde {DESDE}).")

    enviados = errores = ya = 0
    formas = {}
    for post in vigilados:
        try:
            lista = comentarios(post["instagram_id"])
        except ErrorInstagram as e:
            print(f"  {post['id']}: no puedo leer los comentarios ({e}).")
            errores += 1
            continue
        nuevos = 0
        for c in lista:
            autor = c.get("from") or {}
            if str(autor.get("id", "")) == str(uid) or (c.get("username") or autor.get("username")) == CUENTA:
                continue
            if not toca_responder(post, c):
                continue
            hc = huella("c", c["id"])
            hp = huella("p", post["instagram_id"], autor.get("id") or c.get("username"))
            if hc in estado["comentarios"] or hp in estado["personas"]:
                ya += 1
                continue
            try:
                cuando = datetime.strptime(c["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            except (KeyError, ValueError):
                continue
            if cuando < limite_comentario:
                continue
            nuevos += 1
            if comprobar or enviados >= MAX_PRIVADOS:
                continue
            try:
                forma = mandar_privado(uid, c["id"], privado_del_post(post))
                formas[forma] = formas.get(forma, 0) + 1
                enviados += 1
            except ErrorInstagram as e:
                errores += 1
                print(f"  {post['id']}: no se pudo mandar un privado ({e}).")
                # Si Instagram dice que ya se respondió a ese comentario, no se vuelve a intentar.
                if "already" not in str(e).lower() and "ya " not in str(e).lower():
                    continue
            estado["comentarios"][hc] = hoy
            estado["personas"][hp] = hoy
        print(f"  {post['id']}: {len(lista)} comentarios, {nuevos} por responder.")

    if comprobar:
        print("Modo comprobar: no he mandado nada.")
    else:
        guardar_estado(estado)
    print(f"Privados mandados: {enviados} {formas or ''}; ya atendidos: {ya}; errores: {errores}.")
    return 0


if __name__ == "__main__":
    sys.exit(principal(comprobar="--comprobar" in sys.argv, solo_recientes="--recientes" in sys.argv))
