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
    import urllib.request
    url = "https://raw.githubusercontent.com/angelfernandezmartinez9-glitch/bomberoflash-publicador/main/cola.json"
    cola = json.loads(urllib.request.urlopen(url, timeout=60).read().decode())
    cola = cola["posts"] if isinstance(cola, dict) and "posts" in cola else list(cola.values())[0]
    medios = []
    for p in cola:
        if p.get("instagram_id") and p.get("tipo") != "historia" and str(p.get("fecha", "")) >= desde[:10]:
            medios.append({"id": p["instagram_id"], "permalink": p.get("id"), "timestamp": str(p.get("fecha")),
                           "caption": p.get("texto")})
    res = []
    for m in medios:
        if (m.get("timestamp") or "") < desde[:10]:
            continue
        lista = []
        try:
            todos = comentarios(m["id"])
        except Exception as e:  # noqa: BLE001
            print(f"{m['timestamp'][:16]}: no se pudo leer ({str(e)[:60]})")
            continue
        for c in todos:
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
