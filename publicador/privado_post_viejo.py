#!/usr/bin/env python3
"""Privado a quien comentó la palabra en un post que el robot ya no vigila.

Lee privados_viejos/<archivo>.json: {"modo": "comprobar"|"mandar", "comentario": id de un
comentario del post, "palabra": "ataque", "respuesta": texto de la respuesta en el hilo}.
Lista los comentarios del post; a los que llevan la palabra y tienen menos de 7 días
(límite de Instagram) les manda la tarjeta de 7 días y les responde dentro del hilo,
salvo que ya tengan respuesta nuestra. En los registros no salen nombres.
"""
import datetime as dt
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from publicar import llamar  # noqa: E402
from responder_comentarios import URL, comentarios, mandar_privado, normal  # noqa: E402

CUENTA = "bombero_flash"


def main():
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    mandar = cfg.get("modo") == "mandar"
    solo = set(cfg.get("solo") or [])  # sha256(usuario)[:16]; vacío = todos
    uid = os.environ["IG_USER_ID"].strip()
    media = llamar("GET", cfg["comentario"], fields="media").get("media", {}).get("id")
    lista = comentarios(media)
    ahora = dt.datetime.now(dt.timezone.utc)
    print(f"Comentarios de primer nivel: {len(lista)}")
    for c in sorted(lista, key=lambda x: x.get("timestamp", "")):
        if c.get("username") == CUENTA:
            continue
        ts = dt.datetime.strptime(c["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        dias = (ahora - ts).days
        con_palabra = normal(cfg["palabra"]) in normal(c.get("text"))
        ya = [x for x in llamar("GET", f"{c['id']}/replies", fields="username", limit=50).get("data", [])
              if x.get("username") == CUENTA]
        estado = f"{c['timestamp'][:16]} palabra={'si' if con_palabra else 'no'} respuesta_nuestra={'si' if ya else 'no'}"
        if not con_palabra or dias >= 7:
            print(f"  {estado} -> fuera de plazo o sin palabra")
            continue
        if ya:
            print(f"  {estado} -> ya atendido")
            continue
        if solo and hashlib.sha256(c.get("username", "").encode()).hexdigest()[:16] not in solo:
            print(f"  {estado} -> fuera de la lista (ya tenía privado o no es de España)")
            continue
        if not mandar:
            print(f"  {estado} -> se le mandaría")
            continue
        tipo = mandar_privado(uid, c["id"], URL.format(campana="ataque_viejo"))
        r = llamar("POST", f"{c['id']}/replies", message=cfg["respuesta"])
        print(f"  {estado} -> privado ({tipo}) y respuesta en hilo ({'ok' if r.get('id') else 'sin id'})")


if __name__ == "__main__":
    main()
