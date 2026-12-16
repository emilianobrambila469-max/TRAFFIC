"""
Corpus de ejemplos (Documentación técnica §11.2 y Anexo A).

- Cada programa de ejemplos/errores/ tiene su diagnóstico esperado (código, línea y columna)
  en ejemplos/esperados.json, y debe coincidir exactamente.
- Cada programa de ejemplos/validos/ debe compilar sin errores ni advertencias.
- Todo código que emita el compilador está en el catálogo de diagnostics.py.
"""

import glob
import json
import os
import sys
import unittest

RAIZ = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, RAIZ)

from traffic.compiler.diagnostics import CATALOGO  # noqa: E402
from traffic.compiler.pipeline import compilar  # noqa: E402

ERRORES = os.path.join(RAIZ, "ejemplos", "errores")
VALIDOS = os.path.join(RAIZ, "ejemplos", "validos")


def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


def esperados():
    return json.loads(leer(os.path.join(RAIZ, "ejemplos", "esperados.json")))


class Corpus(unittest.TestCase):
    def test_cada_programa_tiene_su_esperado_y_viceversa(self):
        archivos = {os.path.basename(f) for f in glob.glob(os.path.join(ERRORES, "*.trf"))}
        self.assertGreaterEqual(len(archivos), 20)
        self.assertEqual(archivos, set(esperados()))

    def test_diagnosticos_esperados(self):
        for nombre, datos in sorted(esperados().items()):
            with self.subTest(archivo=nombre):
                obtenido = [{"codigo": d.codigo, "linea": d.linea, "columna": d.columna}
                            for d in compilar(leer(os.path.join(ERRORES, nombre))).diagnosticos]
                self.assertEqual(obtenido, datos["diagnosticos"])

    def test_cubre_todos_los_codigos_de_las_fases_1_a_3(self):
        cubiertos = {d["codigo"] for datos in esperados().values() for d in datos["diagnosticos"]}
        de_fases_1_a_3 = {c for c, (fase, _) in CATALOGO.items() if fase in ("léxica", "sintáctica", "semántica")}
        self.assertEqual(de_fases_1_a_3 - cubiertos, set())

    def test_validos_sin_diagnosticos(self):
        archivos = sorted(glob.glob(os.path.join(VALIDOS, "*.trf")))
        self.assertGreaterEqual(len(archivos), 5)
        for trf in archivos:
            with self.subTest(archivo=os.path.basename(trf)):
                self.assertEqual(compilar(leer(trf)).diagnosticos, [])

    def test_todo_codigo_emitido_esta_en_el_catalogo(self):
        for trf in glob.glob(os.path.join(RAIZ, "ejemplos", "**", "*.trf"), recursive=True):
            for d in compilar(leer(trf)).diagnosticos:
                with self.subTest(archivo=os.path.basename(trf), codigo=d.codigo):
                    self.assertIn(d.codigo, CATALOGO)
                    self.assertEqual(CATALOGO[d.codigo][0], d.fase)


if __name__ == "__main__":
    unittest.main()
