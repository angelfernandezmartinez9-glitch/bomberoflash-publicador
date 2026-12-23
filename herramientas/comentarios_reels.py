"""Lee los comentarios de todos los reels de @bombero_flash (solo lectura).

Guarda texto y fecha de cada comentario (sin nombres de usuario) y si es
nuestro. Intenta también los seguidores diarios de la cuenta. No publica nada.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "publicador"))
import publicar  # noqa: E402


def todos(ruta, **params):
    filas = []
    while True:
        r = publicar.llamar("GET", ruta, **params)
        filas += r.get("data", [])
        despues = r.get("paging", {}).get("cursors", {}).get("after")
        if not despues or not r.get("paging", {}).get("next") or len(filas) > 1500:
            return filas
        params["after"] = despues


def main(salida):
    usuario = os.environ["IG_USER_ID"].strip()
    cuenta = publicar.llamar("GET", usuario, fields="username,followers_count,follows_count,media_count")
    nombre = cuenta.get("username")
    extra = {"cuenta": cuenta}
    for metrica, periodo in (("follower_count", "day"), ("reach", "day")):
        try:
            extra[metrica] = publicar.llamar("GET", f"{usuario}/insights", metric=metrica, period=periodo)
        except Exception as e:  # noqa: BLE001
            extra[metrica] = str(e)[:200]
    medios = todos(f"{usuario}/media", fields="id,permalink,timestamp,media_product_type,comments_count", limit=50)
    salida_medios = []
    for m in medios:
        if not m.get("comments_count"):
            continue
        try:
            cs = todos(f"{m['id']}/comments", fields="text,timestamp,username,like_count,replies{text,username}", limit=50)
        except Exception as e:  # noqa: BLE001
            salida_medios.append({"permalink": m["permalink"], "error": str(e)[:200]})
            continue
        lista = []
        for c in cs:
            respuestas = (c.get("replies") or {}).get("data", [])
            lista.append({"t": c.get("timestamp"), "texto": c.get("text"), "likes": c.get("like_count"),
                          "nuestro": c.get("username") == nombre,
                          "respondido": any(r.get("username") == nombre for r in respuestas)})
        salida_medios.append({"permalink": m["permalink"], "timestamp": m["timestamp"],
                              "tipo": m.get("media_product_type"), "comentarios": lista})
    extra["medios"] = salida_medios
    with open(salida, "w", encoding="utf-8") as f:
        json.dump(extra, f, ensure_ascii=False, indent=1)
    print(len(salida_medios), "publicaciones con comentarios")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "comentarios.json")
