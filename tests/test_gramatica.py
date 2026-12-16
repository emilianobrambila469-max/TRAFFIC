"""
Pruebas de la gramática LL(1): conjuntos FIRST y FOLLOW y matriz predictiva (hito H3).

Los conjuntos esperados se calcularon a mano con las reglas del curso; la prueba verifica
que el algoritmo de punto fijo de gramatica.py llegue a lo mismo.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from traffic.compiler.gramatica import (CONFLICTOS, EPSILON, FIN, MATRIZ, NO_TERMINALES, PRIMEROS,  # noqa: E402
                                        PRODUCCIONES, SIGUIENTES, TERMINALES, celda, primeros, texto_celda)
from traffic.compiler.tokens import CODIGOS  # noqa: E402

COLORES = {"KW_VERDE", "KW_AMARILLO", "KW_ROJO"}
OPS = {"OP_IGUAL", "OP_DISTINTO", "OP_MENOR_EQ", "OP_MAYOR_EQ", "OP_MENOR", "OP_MAYOR"}
INICIO = {"KW_SI"} | COLORES

FIRST_A_MANO = {
    "programa": INICIO | {"SALTO", EPSILON},
    "saltos": {"SALTO", EPSILON},
    "sentencias": INICIO | {EPSILON},
    "sentencia": INICIO,
    "bloque_si": {"KW_SI"},
    "luces": COLORES | {EPSILON},
    "luz": COLORES,
    "color": COLORES,
    "condicion": {"ID", "ENTERO"},
    "op_rel": OPS,
    "operando": {"ID", "ENTERO"},
}
FOLLOW_A_MANO = {
    "programa": {FIN},
    "saltos": INICIO | {FIN},
    "sentencias": {FIN},
    "sentencia": INICIO | {FIN},
    "bloque_si": INICIO | {FIN},
    "luces": {"KW_FIN"},
    "luz": INICIO | {"KW_FIN", FIN},
    "color": {"TIEMPO"},
    "condicion": {"SALTO"},
    "op_rel": {"ID", "ENTERO"},
    "operando": OPS | {"SALTO"},
}


class PrimerosYSiguientes(unittest.TestCase):
    def test_first_igual_al_calculado_a_mano(self):
        self.assertEqual(set(PRIMEROS), set(FIRST_A_MANO))
        for a, esperado in FIRST_A_MANO.items():
            with self.subTest(no_terminal=a):
                self.assertEqual(set(PRIMEROS[a]), esperado)

    def test_follow_igual_al_calculado_a_mano(self):
        for a, esperado in FOLLOW_A_MANO.items():
            with self.subTest(no_terminal=a):
                self.assertEqual(set(SIGUIENTES[a]), esperado)

    def test_first_de_una_cadena(self):
        self.assertEqual(primeros(["saltos", "sentencias"]), FIRST_A_MANO["programa"])
        self.assertEqual(primeros(["operando", "op_rel"]), {"ID", "ENTERO"})
        self.assertEqual(primeros([]), {EPSILON})
        self.assertEqual(primeros(["luces", "KW_FIN"]), COLORES | {"KW_FIN"})


class MatrizPredictiva(unittest.TestCase):
    def test_sin_conflictos_la_gramatica_es_ll1(self):
        self.assertEqual(CONFLICTOS, [])

    def test_condiciones_ll1(self):
        """Para A → α | β: FIRST(α) y FIRST(β) disjuntos; si β ⇒* ε, FIRST(α) y FOLLOW(A) disjuntos."""
        for a in NO_TERMINALES:
            prods = [p for p in PRODUCCIONES if p.izquierda == a]
            for i, p in enumerate(prods):
                for q in prods[i + 1:]:
                    fp, fq = primeros(p.derecha), primeros(q.derecha)
                    with self.subTest(p=p.numero, q=q.numero):
                        self.assertFalse((fp & fq) - {EPSILON})
                        if EPSILON in fq:
                            self.assertFalse(fp & SIGUIENTES[a])
                        if EPSILON in fp:
                            self.assertFalse(fq & SIGUIENTES[a])

    def test_celdas(self):
        self.assertEqual(MATRIZ["sentencias", "KW_SI"].numero, 4)
        self.assertEqual(MATRIZ["sentencias", FIN].numero, 5)
        self.assertEqual(MATRIZ["luces", "KW_FIN"].numero, 10)
        self.assertEqual(MATRIZ["luces", "KW_ROJO"].numero, 9)
        self.assertEqual(MATRIZ["op_rel", "OP_MAYOR_EQ"].numero, 19)
        self.assertNotIn(("luz", "KW_SI"), MATRIZ)
        self.assertNotIn(("luces", "KW_SI"), MATRIZ)          # solo la producción de error
        self.assertEqual(celda("luces", "KW_SI").error, "TR-E204")
        self.assertEqual(texto_celda("luces", "KW_SI"), "24*")
        self.assertEqual(texto_celda("sentencias", "KW_FIN"), "E203")
        self.assertEqual(texto_celda("luces", FIN), "E202")
        self.assertEqual(texto_celda("color", "ID"), "")

    def test_cada_produccion_esta_en_la_matriz(self):
        usadas = {p.numero for p in MATRIZ.values()}
        self.assertEqual(usadas, {p.numero for p in PRODUCCIONES})

    def test_terminales_son_los_tokens_del_lexico(self):
        """Toda columna es un tipo de token que entrega el léxico (más $ = FIN_ARCHIVO)."""
        for t in TERMINALES:
            with self.subTest(terminal=t):
                self.assertIn("FIN_ARCHIVO" if t == FIN else t, CODIGOS)

    def test_ninguna_celda_acepta_error_ni_cadena(self):
        for a in NO_TERMINALES:
            for t in ("ERROR", "CADENA"):
                self.assertIsNone(celda(a, t))


if __name__ == "__main__":
    unittest.main()
