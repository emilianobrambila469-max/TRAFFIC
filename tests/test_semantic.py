"""
Pruebas del análisis semántico y de la tabla de declaraciones (hito H4).
Reglas S-01 a S-07 (Documentación técnica §6.7), tabla §7.3, casos TC-09 a TC-11 (§11.1)
y posiciones del Anexo A.2.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from traffic.compiler.ast_nodes import ast_texto  # noqa: E402
from traffic.compiler.pipeline import compilar  # noqa: E402
from traffic.compiler.semantic import Conjunto  # noqa: E402
from traffic.compiler.declaraciones import Declaracion, TablaDeclaraciones  # noqa: E402

REFERENCIA = ("# Reglas para la calle con obra\n"
              "SI autos > 40\n    VERDE 60s\n    AMARILLO 5s\n    ROJO 30s\nFIN\n"
              "SI autos <= 40\n    VERDE 30s\n    AMARILLO 5s\n    ROJO 45s\nFIN\n")
LUCES = "    VERDE 60s\n    AMARILLO 5s\n    ROJO 30s\n"


def diags(fuente):
    return [(d.codigo, d.linea, d.columna) for d in compilar(fuente).diagnosticos]


class TablaDeDeclaraciones(unittest.TestCase):
    def test_precarga_de_la_seccion_7_3(self):
        t = TablaDeclaraciones.precargada()
        self.assertEqual([(s.nombre, s.categoria, s.tipo, s.ambito) for s in t], [
            ("autos", "sensor", "entero", "sensores"),
            ("VERDE", "acción", "(duración) → luz", "integrado"),
            ("AMARILLO", "acción", "(duración) → luz", "integrado"),
            ("ROJO", "acción", "(duración) → luz", "integrado"),
        ])
        self.assertEqual(t.sensores(), ["autos"])

    def test_registra_los_usos(self):
        r = compilar(REFERENCIA)
        usos = {s.nombre: s.usos for s in r.declaraciones}
        self.assertEqual(usos["autos"], [(2, 4), (7, 4)])
        self.assertEqual(usos["VERDE"], [(3, 5), (8, 5)])
        self.assertEqual(usos["ROJO"], [(5, 5), (10, 5)])

    def test_no_admite_duplicados(self):
        t = TablaDeclaraciones.precargada()
        with self.assertRaises(ValueError):
            t.declarar(Declaracion("autos", "sensor", "entero", "sensores", ""))

    def test_no_se_ejecuta_con_errores_previos(self):
        r = compilar("SI autos > 40\n    VERDE 60\nFIN\n")
        self.assertIsNone(r.declaraciones)
        self.assertEqual([d.fase for d in r.diagnosticos], ["sintáctica"])


class ProgramaDeReferencia(unittest.TestCase):
    """Secciones 6.9, 7.1 y 7.3."""

    def test_33_tokens_y_sin_diagnosticos(self):
        r = compilar(REFERENCIA)
        self.assertEqual(len(r.tokens), 33)
        self.assertEqual(r.diagnosticos, [])

    def test_ast_anotado(self):
        r = compilar(REFERENCIA)
        texto = ast_texto(r.ast, r.anotacion)
        self.assertIn("CONDICION >   [entero > entero OK]  autos ∈ [41, ∞)", texto)
        self.assertIn("CONDICION <=   [entero <= entero OK]  autos ∈ [0, 40]", texto)
        self.assertIn("LUZ VERDE 60s (línea 3)   [duración 60 s OK]", texto)
        self.assertIn("IDENTIFICADOR(autos)   [sensor, entero]", texto)


class ReglasSemanticas(unittest.TestCase):
    """Cada regla con la posición del Anexo A.2."""

    def test_s01_tc09_sensor_no_declarado(self):
        self.assertEqual(diags("SI velocidad > 40\n" + LUCES + "FIN\n"), [("TR-E301", 1, 4)])

    def test_s01_sugiere_el_sensor_parecido(self):
        (d,) = compilar("SI auto > 4\n" + LUCES + "FIN\n").diagnosticos
        self.assertEqual(d.sugerencia, "¿quiso decir autos?")

    def test_s01_en_el_lado_derecho(self):
        self.assertEqual(diags("SI 40 < velocidad\n" + LUCES + "FIN\n"), [("TR-E301", 1, 9)])

    def test_s02_tc10_duraciones(self):
        self.assertEqual(diags("ROJO 0s\n"), [("TR-E302", 1, 6)])
        self.assertEqual(diags("VERDE 3601s\n"), [("TR-E302", 1, 7)])
        self.assertEqual(diags("VERDE 1s\nAMARILLO 3600s\nROJO 1s\n"), [])

    def test_s03_entero_de_32_bits(self):
        self.assertEqual(diags("SI autos > 3000000000\n" + LUCES + "FIN\n"), [("TR-E303", 1, 12)])
        self.assertEqual(diags("SI autos < 2147483647\n" + LUCES + "FIN\n"), [])
        self.assertEqual(diags("SI autos < 2147483648\n" + LUCES + "FIN\n"), [("TR-E303", 1, 12)])

    def test_s04_tc11_condiciones_constantes(self):
        casos = {
            "5 > 3": "verdadera", "3 > 5": "falsa", "autos < 0": "falsa", "0 > autos": "falsa",
            "autos >= 0": "verdadera", "0 <= autos": "verdadera", "autos == autos": "verdadera",
            "autos != autos": "falsa",
        }
        for cond, cual in casos.items():
            with self.subTest(cond=cond):
                (d,) = compilar(f"SI {cond}\n" + LUCES + "FIN\n").diagnosticos
                self.assertEqual((d.codigo, d.linea, d.columna), ("TR-W301", 1, 4))
                self.assertIn(f"siempre {cual}: {cond}", d.mensaje)

    def test_s04_condiciones_no_constantes(self):
        for cond in ("autos > 0", "autos <= 0", "autos != 0", "autos == 0", "1 > autos", "autos < 1"):
            with self.subTest(cond=cond):
                self.assertEqual(diags(f"SI {cond}\n" + LUCES + "FIN\n"), [])

    def test_s05_bloque_vacio(self):
        self.assertEqual(diags("SI autos > 40\nFIN\n"), [("TR-W302", 1, 1)])

    def test_s06_verde_seguido_de_rojo(self):
        self.assertEqual(diags("VERDE 60s\nROJO 30s\n"), [("TR-W303", 2, 1)])
        self.assertEqual(diags("SI autos > 1\n  VERDE 6s\n  ROJO 3s\nFIN\n"), [("TR-W303", 3, 3)])
        self.assertEqual(diags("VERDE 60s\nAMARILLO 5s\nROJO 30s\n"), [])
        self.assertEqual(diags("ROJO 30s\nVERDE 60s\n"), [])

    def test_s06_un_bloque_corta_la_secuencia_de_luces_sueltas(self):
        self.assertEqual(diags("VERDE 6s\nSI autos > 1\n  AMARILLO 1s\nFIN\nROJO 3s\n"), [])

    def test_s07_condiciones_solapadas(self):
        fuente = "SI autos > 40\n" + LUCES + "FIN\nSI autos > 30\n" + LUCES + "FIN\n"
        (d,) = compilar(fuente).diagnosticos
        self.assertEqual((d.codigo, d.linea, d.columna), ("TR-W304", 6, 1))
        self.assertIn("[41, ∞) y [31, ∞)", d.mensaje)

    def test_s07_intervalos_disjuntos(self):
        self.assertEqual(diags(REFERENCIA), [])
        fuente = ("SI autos != 0\n" + LUCES + "FIN\nSI autos == 0\n" + LUCES + "FIN\n")
        self.assertEqual(diags(fuente), [])

    def test_s07_una_advertencia_por_cada_par(self):
        fuente = "".join(f"SI autos > {n}\n" + LUCES + "FIN\n" for n in (10, 20, 30))
        self.assertEqual([c for c, _, _ in diags(fuente)], ["TR-W304"] * 3)

    def test_s07_no_cuenta_condiciones_constantes_ni_con_error(self):
        fuente = ("SI autos > 1\n" + LUCES + "FIN\nSI autos >= 0\n" + LUCES + "FIN\n"
                  "SI x > 5\n" + LUCES + "FIN\n")
        self.assertEqual([c for c, _, _ in diags(fuente)], ["TR-W301", "TR-E301"])

    def test_advertencias_no_son_errores(self):
        r = compilar("SI autos > 40\nFIN\n")
        self.assertEqual((len(r.errores), len(r.advertencias)), (0, 1))


class Conjuntos(unittest.TestCase):
    def test_conjunto_de_cada_operador(self):
        casos = {(">", 40): "[41, ∞)", (">=", 40): "[40, ∞)", ("<", 40): "[0, 39]", ("<=", 40): "[0, 40]",
                 ("==", 40): "[40, 40]", ("!=", 40): "[0, 39] ∪ [41, ∞)", ("<", 0): "∅", ("!=", 0): "[1, ∞)"}
        for (op, n), esperado in casos.items():
            with self.subTest(op=op, n=n):
                self.assertEqual(str(Conjunto.de_condicion(op, n)), esperado)

    def test_cruce(self):
        c = Conjunto.de_condicion
        self.assertTrue(c(">", 40).se_cruza(c(">", 30)))
        self.assertFalse(c(">", 40).se_cruza(c("<=", 40)))
        self.assertTrue(c("!=", 5).se_cruza(c("==", 6)))
        self.assertFalse(c("!=", 5).se_cruza(c("==", 5)))
        self.assertTrue(c("<=", 10).se_cruza(c(">=", 10)))


if __name__ == "__main__":
    unittest.main()
