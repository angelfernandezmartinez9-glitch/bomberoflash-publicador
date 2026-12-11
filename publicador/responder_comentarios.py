#!/usr/bin/env python3
"""Privado automático a quien comenta los posts de BomberoFlash (sustituye a LinkDM).

Cada pocos minutos, GitHub ejecuta este script. Mira los comentarios de los posts y reels
publicados desde cola.json y, a cada persona que comenta, le manda UN privado con la tarjeta
«Probar 7 días gratis» y el enlace a /planes. Funciona con el ordenador apagado, porque corre
en GitHub y usa la API oficial de Instagram (el mismo token que el publicador).

Qué comentarios reciben privado:
  - Reels, carruseles e imágenes con «palabra_linkdm» en cola.json: solo si el comentario contiene
    esa palabra (sin mirar mayúsculas ni tildes). Sin palabra: cualquier comentario.
  - Reels de pregunta (id con «pregunta» o «todos_los_comentarios»: true): cualquier comentario,
    porque la gente contesta con la letra.
  - Nunca comentarios sin letras (solo emojis) ni escritos en otro alfabeto (cirílico, árabe…).
  - Solo España (07-12-2026): Instagram no dice el país de quien comenta, así que se descartan
    los comentarios con señales de fuera (bandera que no es la de España, portugués, palabras de
    Latinoamérica o nombres de otros países). Ver parece_de_fuera().
  - Frenos: como mucho MAX_DIA_POST privados al día por post y MAX_DIA privados al día en total.
    Si un post se hace viral fuera de España, el robot se para solo en ese post ese día.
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

Variables de entorno: IG_ACCESS_TOKEN, IG_USER_ID (opcional), IG_API_VERSION,
DESDE (por defecto 2026-11-29), MAX_PRIVADOS (por defecto 40 por ejecución),
MAX_DIA_POST (25 al día por post) y MAX_DIA (60 al día en total).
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
MAX_DIA_POST = int(os.environ.get("MAX_DIA_POST", "25"))
MAX_DIA = int(os.environ.get("MAX_DIA", "60"))
DIAS_VIGILANCIA = 60  # cuántos días se guardan las huellas
DIAS_RESPUESTA = int(os.environ.get("DIAS_RESPUESTA", "4"))  # 08-12: solo se escribe a quien comenta un post de los últimos días; los viejos virales (Astaná, gases) traían sobre todo gente de fuera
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
    estado.setdefault("propios", {})
    estado.setdefault("contador", {})
    return estado


def guardar_estado(estado):
    limite = (datetime.now(timezone.utc) - timedelta(days=DIAS_VIGILANCIA + 10)).strftime("%Y-%m-%d")
    for clave in ("comentarios", "personas", "propios"):
        estado[clave] = {h: d for h, d in sorted(estado[clave].items()) if d >= limite}
    # Contador de privados por día: solo hacen falta los últimos días.
    ayer = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%d")
    estado["contador"] = {d: v for d, v in sorted(estado.get("contador", {}).items()) if d >= ayer}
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


def posts_vigilados(cola):
    """Posts y reels publicados desde DESDE y en los últimos días (comentarios aún contestables)."""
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
        if ahora - cuando > timedelta(days=DIAS_RESPUESTA):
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


def escritura_latina(texto):
    """True si el comentario tiene letras y todas son del alfabeto latino. Un comentario en
    cirílico, árabe, chino… no es de alguien de España: no se le escribe (06-12-2026, el reel
    de Astaná se movió por Kazajistán y Rusia y el robot mandó 135 privados en dos días)."""
    letras = [c for c in (texto or "") if c.isalpha()]
    return bool(letras) and all(unicodedata.name(c, "").startswith("LATIN") for c in letras)


# Señales de que quien comenta no está en España. Instagram no da el país; esto es lo que se ve
# en el texto. Palabras enteras, ya sin tildes ni mayúsculas (normal()).
FUERA_PALABRAS = {
    # portugués
    "voce", "obrigado", "obrigada", "nao", "muito", "tambem", "pra", "voces", "bombeiro", "bombeiros",
    # Latinoamérica
    "wey", "guey", "boludo", "pibe", "parce", "parcero", "chamo", "chevere", "bacan",
    "ahorita", "chido", "orale", "cachai", "weon", "huevon", "pana", "platicar",
    "mexico", "argentina", "colombia", "peru", "chile", "venezuela", "ecuador", "bolivia", "uruguay",
    "paraguay", "guatemala", "honduras", "nicaragua", "panama", "dominicana", "brasil",
    "mexicano", "mexicana", "argentino", "argentina", "colombiano", "colombiana", "peruano", "peruana",
    "chileno", "chilena", "venezolano", "venezolana", "ecuatoriano", "boliviano", "uruguayo",
    "kazajistan", "astana", "rusia",
}
FUERA_FRASES = ("costa rica", "el salvador", "puerto rico", "republica dominicana")


def parece_de_fuera(texto):
    """True si el comentario tiene alguna señal de no ser de España (07-12-2026)."""
    t = texto or ""
    # Banderas: dos «regional indicator». La única que vale es la de España (ES).
    regionales = [c for c in t if 0x1F1E6 <= ord(c) <= 0x1F1FF]
    banderas = {"".join(regionales[i:i + 2]) for i in range(0, len(regionales) - 1, 2)}
    if any(b != "\U0001F1EA\U0001F1F8" for b in banderas):
        return True
    # ã/õ/ê solo salen en portugués (ni el castellano, ni el catalán, ni el gallego las usan).
    if any(c in t.lower() for c in "ãõê"):
        return True
    n = normal(t)
    palabras = set("".join(c if c.isalnum() else " " for c in n).split())
    return bool(palabras & FUERA_PALABRAS) or any(f in n for f in FUERA_FRASES)


def toca_responder(post, comentario):
    texto = comentario.get("text") or ""
    if not escritura_latina(texto) or parece_de_fuera(texto):
        return False
    # Reels de pregunta tipo test: la gente comenta la letra (A, B…), no la palabra.
    if post.get("todos_los_comentarios") or "pregunta" in str(post.get("id", "")):
        return True
    palabra = normal(post.get("palabra_linkdm") or "").strip()
    # Reels, carruseles e imágenes: solo quien escribe la palabra del post. Sin palabra, nadie
    # (08-12-2026: los posts sin palabra mandaban la tarjeta a cualquier comentario, sobre todo de fuera).
    return bool(palabra) and palabra in normal(texto)


RAW = "https://raw.githubusercontent.com/angelfernandezmartinez9-glitch/bomberoflash-publicador/main/"
PAGES = "https://angelfernandezmartinez9-glitch.github.io/bomberoflash-publicador/"


def enlace_que_abre(url):
    """11-12-2026: raw.githubusercontent sirve los PDF como application/octet-stream con nosniff,
    y en el navegador de Instagram del móvil no se abren. GitHub Pages los sirve como application/pdf."""
    return PAGES + url[len(RAW):] if url.startswith(RAW) else url


def mandar_privado(uid, comentario_id, url, propio=None):
    """Manda la tarjeta. «propio» (campo «privado» del post en cola.json) cambia título,
    subtítulo, botón, enlace, imagen o texto: p. ej. el reel del grupo manda el enlace de Telegram."""
    p = propio or {}
    url = enlace_que_abre(p.get("url") or url)
    destinatario = json.dumps({"comment_id": comentario_id})
    tarjeta = {"attachment": {"type": "template", "payload": {"template_type": "generic", "elements": [{
        "title": p.get("titulo", TITULO), "subtitle": p.get("subtitulo", SUBTITULO), "image_url": p.get("imagen", IMAGEN),
        "default_action": {"type": "web_url", "url": url},
        "buttons": [{"type": "web_url", "url": url, "title": p.get("boton", BOTON)[:20]}],
    }]}}}
    try:
        llamar("POST", f"{uid}/messages", recipient=destinatario, message=json.dumps(tarjeta, ensure_ascii=False))
        return "tarjeta"
    except ErrorInstagram as e:
        if "template" not in str(e).lower() and "attachment" not in str(e).lower() and "(#100)" not in str(e):
            raise
    llamar("POST", f"{uid}/messages", recipient=destinatario,
           message=json.dumps({"text": p.get("texto", TEXTO).format(url=url)}, ensure_ascii=False))
    return "texto"


COMENTARIO_DESDE = os.environ.get("COMENTARIO_DESDE", "2026-12-02")
COMENTARIO_DEFECTO = ("¿Te imaginas tener más de 500 exámenes reales de bombero en el móvil? 👀🚒 "
                      "Comenta {palabra} y te mando 7 días gratis para probarlo.")
COMENTARIO_SIN_PALABRA = ("¿Te imaginas tener más de 500 exámenes reales de bombero en el móvil? 👀🚒 "
                          "Pruébalo 7 días gratis: enlace en la bio.")


def comentario_propio(post):
    """Texto del comentario que la cuenta deja en su propio post (para fijarlo luego en la app).
    Campo «comentario» en cola.json; false = ninguno. Por defecto, en todo post (no historias) desde COMENTARIO_DESDE (regla del dueño, 2-12)."""
    texto = post.get("comentario")
    if texto is False:
        return None
    if texto:
        return texto
    publicado = (post.get("publicado_en") or post.get("fecha", ""))[:10]
    if post.get("tipo") == "historia" or publicado < COMENTARIO_DESDE:
        return None
    palabra = (post.get("palabra_linkdm") or "").strip().upper()
    return COMENTARIO_DEFECTO.format(palabra=palabra) if palabra else COMENTARIO_SIN_PALABRA


def principal(comprobar=False):
    if not os.environ.get("IG_ACCESS_TOKEN"):
        print("Falta IG_ACCESS_TOKEN: no hago nada.")
        return 0
    uid = id_cuenta()
    cola = cargar_cola()
    estado = cargar_estado()
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    limite_comentario = datetime.now(timezone.utc) - timedelta(days=DIAS_VENTANA)
    vigilados = posts_vigilados(cola)
    print(f"Posts vigilados: {len(vigilados)} (publicados desde {DESDE}).")

    enviados = errores = ya = frenados = 0
    formas = {}
    cuenta_hoy = estado["contador"].setdefault(hoy, {})
    for post in vigilados:
        try:
            lista = comentarios(post["instagram_id"])
        except ErrorInstagram as e:
            print(f"  {post['id']}: no puedo leer los comentarios ({e}).")
            errores += 1
            continue
        texto_propio = comentario_propio(post)
        if texto_propio and post["instagram_id"] not in estado["propios"]:
            ya_esta = any(str((c.get("from") or {}).get("id", "")) == str(uid) and
                          normal(c.get("text"))[:40] == normal(texto_propio)[:40] for c in lista)
            if comprobar:
                print(f"  {post['id']}: falta el comentario propio.")
            elif ya_esta:
                estado["propios"][post["instagram_id"]] = hoy
            else:
                try:
                    llamar("POST", f"{post['instagram_id']}/comments", message=texto_propio)
                    estado["propios"][post["instagram_id"]] = hoy
                    print(f"  {post['id']}: comentario propio publicado (fíjalo desde la app).")
                except ErrorInstagram as e:
                    errores += 1
                    print(f"  {post['id']}: no se pudo poner el comentario propio ({e}).")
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
            # Frenos diarios: si un post se dispara (p. ej. viral fuera de España), se para ese día.
            if cuenta_hoy.get("total", 0) >= MAX_DIA or cuenta_hoy.get(post["id"], 0) >= MAX_DIA_POST:
                frenados += 1
                continue
            url = URL.format(campana=campana(post))
            try:
                forma = mandar_privado(uid, c["id"], url, post.get("privado"))
                formas[forma] = formas.get(forma, 0) + 1
                enviados += 1
                cuenta_hoy["total"] = cuenta_hoy.get("total", 0) + 1
                cuenta_hoy[post["id"]] = cuenta_hoy.get(post["id"], 0) + 1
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
    if frenados:
        print(f"AVISO: {frenados} privado(s) frenados por el tope diario ({MAX_DIA_POST} por post, "
              f"{MAX_DIA} en total). Hoy van {cuenta_hoy.get('total', 0)}. Revisa si algún post se ha "
              "hecho viral fuera de España.")
    return 0


if __name__ == "__main__":
    sys.exit(principal(comprobar="--comprobar" in sys.argv))
