#!/usr/bin/env python3
"""Arregla respuestas que quedaron sueltas: responde anidado y borra la suelta.

Lee respuestas_arreglo/<archivo>.json:
{"modo": "comprobar"|"arreglar", "desde": "2026-12-09T22:00:00",
 "posts": [{"media": id, "respuestas": [{"persona": huella, "contiene": trozo,
            "texto": respuesta, "forzar": false}]}]}
1) Para cada respuesta busca el comentario original (huella del usuario + trozo) y le
   responde DENTRO del hilo (POST /{comentario}/replies), salvo que ya tenga una
   respuesta nuestra posterior a «desde» (o cualquiera, si no lleva «forzar»).
2) Borra los comentarios sueltos de la cuenta en ese post: de primer nivel, de
   bombero_flash, que empiezan por «@» y son posteriores a «desde».
En los registros (públicos) no salen nombres ni textos.
"""
import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from publicar import api, llamar  # noqa: E402
from responder_comentarios import comentarios, normal  # noqa: E402

CUENTA = "bombero_flash"


def huella(u):
    return hashlib.sha256((u or "").encode()).hexdigest()[:16]


def borrar(cid):
    token = os.environ["IG_ACCESS_TOKEN"].strip()
    q = urllib.parse.urlencode({"access_token": token})
    req = urllib.request.Request(f"{api()}/{cid}?{q}", method="DELETE")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode() or "{}")


def main():
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    arreglar = cfg.get("modo") == "arreglar"
    desde = cfg["desde"]
    fallos = 0
    for n, post in enumerate(cfg["posts"], 1):
        try:
            lista = comentarios(post["media"])
        except Exception as e:  # noqa: BLE001
            print(f"Post {n}: no se pudo leer ({str(e)[:80]})")
            fallos += 1
            continue
        print(f"Post {n}: {len(lista)} comentarios de primer nivel")
        for i, r in enumerate(post["respuestas"], 1):
            cand = [c for c in lista if huella(c.get("username")) == r["persona"]
                    and normal(r.get("contiene", "")) in normal(c.get("text"))]
            if len(cand) != 1:
                print(f"  #{i}: {len(cand)} coinciden, no se responde")
                fallos += 1
                continue
            cid = cand[0]["id"]
            ya = llamar("GET", f"{cid}/replies", fields="id,username,timestamp", limit=50).get("data", [])
            nuestras = [x for x in ya if x.get("username") == CUENTA]
            if r.get("forzar"):
                nuestras = [x for x in nuestras if (x.get("timestamp") or "") >= desde]
            if nuestras:
                print(f"  #{i}: ya tiene respuesta nuestra en el hilo")
                continue
            if not arreglar:
                print(f"  #{i}: se respondería en el hilo")
                continue
            res = llamar("POST", f"{cid}/replies", message=r["texto"])
            time.sleep(6)
            print(f"  #{i}: respondida en el hilo ({'ok' if res.get('id') else 'sin id'})")
        sueltas = [c for c in lista if c.get("username") == CUENTA
                   and (c.get("text") or "").startswith("@") and (c.get("timestamp") or "") >= desde]
        for c in sueltas:
            if not arreglar:
                print("  suelta: se borraría")
                continue
            try:
                res = borrar(c["id"])
                print(f"  suelta borrada ({'ok' if res.get('success') else res})")
            except Exception as e:  # noqa: BLE001
                print(f"  suelta NO borrada: {e}")
                fallos += 1
        print(f"  sueltas encontradas: {len(sueltas)}")
    if fallos:
        sys.exit(1)


if __name__ == "__main__":
    main()
