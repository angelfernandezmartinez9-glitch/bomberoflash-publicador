#!/usr/bin/env python3
"""Respuestas a mano, anidadas bajo cada comentario (POST /{comentario}/replies).

Lee respuestas/<archivo>.json: {"media": id, "respuestas": [{"persona": huella del usuario,
"contiene"/"excluye": trozo del comentario (opcional), "texto": respuesta}]}.
No responde dos veces: si el comentario ya tiene una respuesta de la cuenta, lo salta.
En los registros (públicos) solo salen cuentas, nunca nombres ni textos.
Uso: python publicador/responder_en_hilo.py respuestas/x.json [--comprobar]
Si falta «persona», basta con «contiene».
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from publicar import llamar  # noqa: E402
from responder_comentarios import comentarios, normal  # noqa: E402

CUENTA = "bombero_flash"


def huella(u):
    return hashlib.sha256((u or "").encode()).hexdigest()[:16]


def main():
    archivo = sys.argv[1]
    comprobar = "--comprobar" in sys.argv
    cfg = json.load(open(archivo, encoding="utf-8"))
    lista = comentarios(cfg["media"])
    print(f"Comentarios en el post: {len(lista)}")
    hechas = saltadas = sin_encontrar = 0
    for i, r in enumerate(cfg["respuestas"], 1):
        cand = [c for c in lista if (not r.get("persona") or huella(c.get("username")) == r["persona"])
                and (not r.get("contiene") or normal(r["contiene"]) in normal(c.get("text")))
                and (not r.get("excluye") or normal(r["excluye"]) not in normal(c.get("text")))]
        if len(cand) != 1:
            print(f"#{i}: {len(cand)} comentarios coinciden, no se responde")
            sin_encontrar += 1
            continue
        cid = cand[0]["id"]
        ya = llamar("GET", f"{cid}/replies", fields="id,username", limit=50).get("data", [])
        if any(x.get("username") == CUENTA for x in ya):
            print(f"#{i}: ya tenía respuesta nuestra")
            saltadas += 1
            continue
        if comprobar:
            print(f"#{i}: se respondería")
            continue
        res = llamar("POST", f"{cid}/replies", message=r["texto"])
        print(f"#{i}: respondida ({'ok' if res.get('id') else 'sin id'})")
        hechas += 1
    print(f"Hechas {hechas}, ya estaban {saltadas}, sin encontrar {sin_encontrar}")
    if sin_encontrar:
        sys.exit(1)


if __name__ == "__main__":
    main()
