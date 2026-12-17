"""Regla del dueño (12-12-2026): el PDF de regalo solo se lee dentro de la app mientras
hay prueba o plan; no se descarga ni se queda si cancela. Ningún texto que mandamos
puede prometer «es tuyo», «para siempre» ni «aunque canceles».

Se ejecuta con: python -m unittest discover -s tests
"""
import json
import pathlib
import re
import unittest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
PROHIBIDO = re.compile(r"aunque\s+cancel|tuyo\s+para\s+siempre|es\s+tuyo\s+aunque", re.IGNORECASE)
ARCHIVOS = ["cola.json", "publicador/responder_comentarios.py"]


def textos(valor, ruta="$"):
    if isinstance(valor, dict):
        for clave, v in valor.items():
            yield from textos(v, f"{ruta}.{clave}")
    elif isinstance(valor, list):
        for i, v in enumerate(valor):
            yield from textos(v, f"{ruta}[{i}]")
    elif isinstance(valor, str):
        yield ruta, valor


class TextosPrivados(unittest.TestCase):
    def test_cola_sin_promesas_de_regalo_para_siempre(self):
        cola = json.loads((RAIZ / "cola.json").read_text(encoding="utf-8"))
        malos = [f"{r}: {t[:90]}" for r, t in textos(cola) if PROHIBIDO.search(t)]
        self.assertEqual(malos, [], "Textos con «aunque canceles / es tuyo / para siempre»")

    def test_codigo_sin_promesas_de_regalo_para_siempre(self):
        for nombre in ARCHIVOS[1:]:
            texto = (RAIZ / nombre).read_text(encoding="utf-8")
            self.assertIsNone(PROHIBIDO.search(texto), nombre)


if __name__ == "__main__":
    unittest.main()
