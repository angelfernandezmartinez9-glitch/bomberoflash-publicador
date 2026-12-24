#!/usr/bin/env python3
"""Lista los comentarios recientes de los últimos posts para contestarlos a mano.

Uso: leer_comentarios.py <desde ISO> <salida.json>. Escribe un JSON (se cifra en el
workflow con respuestas_arreglo/clave_lectura.pem antes de salir al registro, que es
público): por post, id, enlace y comentarios de otros desde <desde> con sus respuestas.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from publicar import llamar  # noqa: E402
from responder_comentarios import comentarios  # noqa: E402


def main():
    desde, salida = sys.argv[1], sys.argv[2]
    uid = os.environ["IG_USER_ID"].strip()
    medios = llamar("GET", f"{uid}/media", fields="id,permalink,timestamp,caption", limit=30).get("data", [])
    res = []
    for m in medios:
        if (m.get("timestamp") or "") < desde[:10]:
            continue
        lista = []
        for c in comentarios(m["id"]):
            if (c.get("timestamp") or "") < desde:
                continue
            rep = llamar("GET", f"{c['id']}/replies", fields="username,text,timestamp", limit=50).get("data", [])
            lista.append({"id": c["id"], "u": c.get("username"), "t": c.get("text"),
                          "ts": c.get("timestamp"), "rep": rep})
        res.append({"media": m["id"], "link": m.get("permalink"), "ts": m.get("timestamp"),
                    "cap": (m.get("caption") or "")[:300], "comentarios": lista})
        print(f"{m['timestamp'][:16]}: {len(lista)} comentarios")
    json.dump(res, open(salida, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
