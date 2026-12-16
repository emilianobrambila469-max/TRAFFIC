"""
Pruebas del acomodo de los árboles que dibuja la ventana (árbol de derivación y AST).
No necesitan pantalla: el acomodo no usa tkinter.
"""

import glob
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from traffic.arbol_layout import acomodar, tamano_total  # noqa: E402
from traffic.compiler.ast_nodes import hijos  # noqa: E402
from traffic.compiler.pipeline import compilar  # noqa: E402

RAIZ = os.path.join(os.path.dirname(__file__), "..")
PROGRAMAS = sorted(glob.glob(os.path.join(RAIZ, "ejemplos", "validos", "*.trf"))) + \
    sorted(glob.glob(os.path.join(RAIZ, "ejemplos", "errores", "*.trf")))[:10]


def medida(nodo):
    """Tamaño aproximado de la etiqueta, como lo haría la ventana."""
    texto = getattr(nodo, "simbolo", type(nodo).__name__)
    return (8 * len(texto) + 20, 24 if not hasattr(nodo, "luces") else 40)


class Acomodo(unittest.TestCase):
    def revisar(self, cajas):
        por_nivel = {}
        for c in cajas.values():
            por_nivel.setdefault(c.nivel, []).append(c)
        for nivel, fila in por_nivel.items():
            fila.sort(key=lambda c: c.x)
            for a, b in zip(fila, fila[1:]):
                self.assertLessEqual(a.derecha, b.izquierda + 1e-6, f"nivel {nivel}: nodos encimados")
            self.assertEqual(len({round(c.y, 6) for c in fila}), 1)       # un renglón por nivel
        for c in cajas.values():
            if c.hijos:
                self.assertAlmostEqual(c.x, (c.hijos[0].x + c.hijos[-1].x) / 2)
                for h in c.hijos:                                          # los hijos, debajo y sin tocarlo
                    self.assertGreater(h.y - h.alto / 2, c.y + c.alto / 2)
                xs = [h.x for h in c.hijos]
                self.assertEqual(xs, sorted(xs))                           # en el orden de la producción
        ancho, alto = tamano_total(cajas)
        self.assertTrue(all(c.izquierda >= 0 and c.derecha <= ancho for c in cajas.values()))

    def test_arboles_de_derivacion(self):
        for ruta in PROGRAMAS:
            with self.subTest(programa=os.path.basename(ruta)):
                r = compilar(open(ruta, encoding="utf-8").read())
                cajas = acomodar(r.derivacion, lambda n: n.hijos, medida)
                self.assertEqual(len(cajas), sum(1 for _ in _nodos(r.derivacion)))
                self.revisar(cajas)

    def test_ast(self):
        for ruta in PROGRAMAS:
            with self.subTest(programa=os.path.basename(ruta)):
                r = compilar(open(ruta, encoding="utf-8").read())
                self.revisar(acomodar(r.ast, hijos, medida))

    def test_un_solo_nodo(self):
        cajas = acomodar("raiz", lambda n: [], lambda n: (50, 20))
        (c,) = cajas.values()
        self.assertEqual((c.x, c.y, c.ancho), (45, 30, 50))


def _nodos(n):
    yield n
    for h in n.hijos:
        yield from _nodos(h)


if __name__ == "__main__":
    unittest.main()
