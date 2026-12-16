"""
Estructura del proyecto y coherencia entre documentación y código.

- La estructura de carpetas y módulos es la de la Documentación técnica, sección 5.3.
- La especificación (docs/especificacion_v1.md) contiene las tablas que genera el código.
- Seguridad (§11.2): ningún módulo usa eval ni exec.
- Los módulos de fases pendientes lo declaran y no hacen nada a medias.
"""

import glob
import importlib
import os
import re
import sys
import unittest

RAIZ = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, RAIZ)

from traffic.compiler.cli import tabla_delta  # noqa: E402
from traffic.compiler.diagnostics import CATALOGO  # noqa: E402
from traffic.compiler.lexer import tabla_tokens_markdown  # noqa: E402
from traffic.compiler.pipeline import compilar  # noqa: E402

ESTRUCTURA = [
    "traffic/__init__.py", "traffic/__main__.py", "traffic/gui.py", "traffic/arbol_layout.py",
    "traffic/compiler/__init__.py", "traffic/compiler/lexer.py", "traffic/compiler/parser.py",
    "traffic/compiler/ast_nodes.py", "traffic/compiler/declaraciones.py", "traffic/compiler/semantic.py",
    "traffic/compiler/ir.py", "traffic/compiler/optimizer.py", "traffic/compiler/generator_python.py",
    "traffic/compiler/generator_c.py", "traffic/compiler/diagnostics.py", "traffic/compiler/pipeline.py",
    "traffic/compiler/cli.py", "traffic/compiler/tokens.py", "traffic/compiler/tabla_simbolos.py",
    "traffic/compiler/gramatica.py", "traffic/compiler/derivacion.py",
    "traffic/runtime/__init__.py", "traffic/runtime/simulador.py", "traffic/runtime/escenarios.py",
    "traffic/runtime/reporte.py",
    "ejemplos/validos", "ejemplos/errores", "ejemplos/esperados.json",
    "escenarios/dia_obra.csv", "escenarios/evento.csv",
    "tests",
    "docs/especificacion_v1.md", "docs/DECISIONES.md", "docs/ESTADO_PROYECTO.md", "docs/referencias",
    "docs/tabla_tokens.md", "docs/automata.dot", "docs/automata.png", "docs/LEXER.md",
    "docs/PARSER.md", "docs/gramatica.md", "docs/derivacion_ejemplo.png",
    "pyproject.toml", "README.md", "TRAFFIC.pyw",
]
PENDIENTES = {
    "traffic.compiler.ir": "H5", "traffic.compiler.optimizer": "H5",
    "traffic.compiler.generator_python": "H5", "traffic.compiler.generator_c": "H7",
    "traffic.runtime.simulador": "H6", "traffic.runtime.escenarios": "H6", "traffic.runtime.reporte": "H6",
}


def leer(ruta):
    with open(os.path.join(RAIZ, ruta), encoding="utf-8") as f:
        return f.read()


class Estructura(unittest.TestCase):
    def test_estructura_de_la_seccion_5_3(self):
        faltan = [r for r in ESTRUCTURA if not os.path.exists(os.path.join(RAIZ, r))]
        self.assertEqual(faltan, [])

    def test_modulos_pendientes_lo_declaran(self):
        for modulo, hito in PENDIENTES.items():
            with self.subTest(modulo=modulo):
                m = importlib.import_module(modulo)
                self.assertEqual(m.HITO, hito)
                self.assertIn("PENDIENTE", m.__doc__)

    def test_sin_eval_ni_exec(self):
        for ruta in glob.glob(os.path.join(RAIZ, "traffic", "**", "*.py"), recursive=True):
            with self.subTest(archivo=os.path.relpath(ruta, RAIZ)):
                with open(ruta, encoding="utf-8") as f:
                    self.assertIsNone(re.search(r"\b(eval|exec)\s*\(", f.read()))

    def test_escenarios_con_formato_ciclo_autos(self):
        for ruta in glob.glob(os.path.join(RAIZ, "escenarios", "*.csv")):
            with self.subTest(archivo=os.path.basename(ruta)):
                lineas = leer(ruta).splitlines()
                self.assertEqual(lineas[0], "ciclo,autos")
                for n, linea in enumerate(lineas[1:], 1):
                    ciclo, autos = linea.split(",")
                    self.assertEqual(int(ciclo), n)
                    self.assertGreaterEqual(int(autos), 0)

    def test_dia_obra_es_el_ejemplo_de_la_seccion_6_8(self):
        self.assertEqual(leer("escenarios/dia_obra.csv"), "ciclo,autos\n1,45\n2,30\n3,52\n")


class EspecificacionCoincideConElCodigo(unittest.TestCase):
    """Anexo E: «La tabla de tokens, el AFD y la EBNF del documento coinciden con el código»."""

    def setUp(self):
        self.espec = leer("docs/especificacion_v1.md")

    def test_tabla_de_tokens(self):
        self.assertIn(tabla_tokens_markdown(), self.espec)

    def test_tabla_de_transiciones(self):
        self.assertIn(tabla_delta(), self.espec)

    def test_catalogo_de_diagnosticos(self):
        for codigo, (fase, descripcion) in CATALOGO.items():
            with self.subTest(codigo=codigo):
                self.assertIn(f"| {codigo} | {fase} | {descripcion} |", self.espec)

    def test_simbolos_de_los_patrones_y_alfabeto(self):
        from traffic.compiler.lexer import alfabeto_markdown
        from traffic.compiler.tokens import simbolos_patron_markdown
        for doc in (self.espec, leer("docs/LEXER.md")):
            self.assertIn(simbolos_patron_markdown(), doc)
            self.assertIn(alfabeto_markdown(), doc)

    def test_gramatica_igual_a_la_del_parser(self):
        """La especificación y la guía del parser tienen la gramática, FIRST/FOLLOW y la
        matriz que usa el código (se generan de gramatica.py)."""
        from traffic.compiler.gramatica import matriz_markdown, primeros_siguientes_markdown, producciones_markdown
        guia = leer("docs/PARSER.md")
        for nombre, tabla in (("producciones", producciones_markdown()), ("first_follow", primeros_siguientes_markdown()),
                              ("matriz", matriz_markdown())):
            with self.subTest(tabla=nombre):
                self.assertIn(tabla, self.espec)
                self.assertIn(tabla, guia)
                self.assertIn(tabla, leer("docs/gramatica.md"))

    def test_guia_del_lexer_coincide_con_el_codigo(self):
        guia = leer("docs/LEXER.md")
        self.assertIn(tabla_tokens_markdown(), guia)
        self.assertIn(tabla_delta(), guia)

    def test_formato_del_mensaje(self):
        fuente = "SI autos > 40\n    VERDE 60seg\nFIN\n"
        (d,) = compilar(fuente).de_fase("léxica")
        self.assertIn(d.formatear(fuente, "obra.trf"), self.espec)


if __name__ == "__main__":
    unittest.main()
