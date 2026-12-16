"""Pruebas de la línea de comandos: comandos de la sección 9.1 y códigos de salida."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

RAIZ = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, RAIZ)

from traffic.compiler import cli  # noqa: E402

OBRA = os.path.join(RAIZ, "ejemplos", "validos", "obra.trf")
REFERENCIA = os.path.join(RAIZ, "ejemplos", "validos", "referencia.trf")
ERROR = os.path.join(RAIZ, "ejemplos", "errores", "tc08_falta_unidad.trf")
ADVERTENCIA = os.path.join(RAIZ, "ejemplos", "errores", "w302_bloque_vacio.trf")
ERROR_LEXICO = os.path.join(RAIZ, "ejemplos", "errores", "tc02_caracter_ilegal.trf")


def correr(*args):
    salida, errores = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(errores):
        try:
            codigo = cli.main(list(args))
        except SystemExit as e:          # argparse sale con 2 en errores de uso
            codigo = e.code
    return codigo, salida.getvalue(), errores.getvalue()


class LineaDeComandos(unittest.TestCase):
    def test_codigos_de_salida(self):
        self.assertEqual(correr("inspeccionar", OBRA)[0], 0)
        self.assertEqual(correr("inspeccionar", ERROR)[0], 1)
        self.assertEqual(correr("inspeccionar", ADVERTENCIA)[0], 0)      # las advertencias no son errores
        self.assertEqual(correr("inspeccionar")[0], 2)

    def test_tr_e001_lectura(self):
        codigo, _, err = correr("inspeccionar", "no_existe.trf")
        self.assertEqual(codigo, 2)
        self.assertIn("TR-E001", err)
        with tempfile.TemporaryDirectory() as d:
            txt = os.path.join(d, "programa.txt")
            with open(txt, "w", encoding="utf-8") as f:
                f.write("VERDE 5s\n")
            codigo, _, err = correr("inspeccionar", txt)
            self.assertEqual(codigo, 2)
            self.assertIn("extensión debe ser .trf", err)
            latin = os.path.join(d, "latin.trf")
            with open(latin, "wb") as f:
                f.write("# señal\nVERDE 5s\n".encode("latin-1"))
            codigo, _, err = correr("inspeccionar", latin)
            self.assertEqual(codigo, 2)
            self.assertIn("UTF-8", err)

    def test_atajo_sin_subcomando(self):
        self.assertEqual(correr(OBRA), correr("inspeccionar", OBRA))

    def test_fase_tokens_arreglo_con_atributos(self):
        _, salida, _ = correr("inspeccionar", OBRA, "--fase", "tokens")
        self.assertIn("Arreglo de tokens de", salida)
        encabezado = next(l for l in salida.splitlines() if l.lstrip().startswith("#"))
        self.assertEqual(encabezado.split(), ["#", "Tipo", "Código", "Lexema", "Línea", "Columna", "Valor", "Error"])
        self.assertIn("TIEMPO", salida)
        self.assertNotIn("Recorrido", salida)
        _, salida, _ = correr("inspeccionar", OBRA, "--fase", "tokens", "--recorrido")
        self.assertIn("Recorrido del autómata", salida)

    def test_fase_simbolos_tabla_de_simbolos(self):
        _, salida, _ = correr("inspeccionar", OBRA, "--fase", "simbolos")
        self.assertIn("Tabla de símbolos de", salida)
        self.assertIn("(11 lexemas, 0 con error)", salida)
        self.assertIn("Tipo de Token", salida)
        self.assertIn("KEYWORD_SI", salida)
        _, salida, _ = correr("inspeccionar", OBRA, "--fase", "simbolos", "--formato", "json")
        self.assertEqual(json.loads(salida)["tabla_simbolos"][0],
                         {"numero": 1, "lexema": "SI", "tipo_token": "KEYWORD_SI", "linea": 1, "columna": 1})

    def test_tokens_json_con_codigo_y_error(self):
        _, salida, _ = correr("inspeccionar", ERROR_LEXICO, "--fase", "tokens", "--formato", "json")
        toks = json.loads(salida)["tokens"]
        self.assertEqual(toks[0]["codigo"], 256)
        (err,) = [t for t in toks if t["tipo"] == "ERROR"]
        self.assertEqual((err["codigo"], err["error"]["codigo"]), (300, "TR-E101"))

    def test_fase_ast_json(self):
        _, salida, _ = correr("inspeccionar", OBRA, "--fase", "ast", "--formato", "json")
        datos = json.loads(salida)
        self.assertEqual(datos["ast"]["sentencias"][0]["tipo"], "BLOQUE_SI")
        self.assertEqual(datos["diagnosticos"], [])


    def test_gramatica_first_follow_y_matriz(self):
        codigo, salida, _ = correr("gramatica")
        self.assertEqual(codigo, 0)
        self.assertIn(" 8  bloque_si → SI condicion salto luces FIN salto", salida)
        self.assertIn("FOLLOW = { FIN }", salida)
        self.assertIn("Conflictos LL(1): ninguno", salida)
        _, salida, _ = correr("gramatica", "--formato", "markdown")
        self.assertIn("## Matriz predictiva", salida)

    def test_fase_traza(self):
        _, salida, _ = correr("inspeccionar", OBRA, "--fase", "traza")
        self.assertIn("Traza del analizador sintáctico predictivo", salida)
        self.assertIn("aceptar", salida.splitlines()[-3])
        _, salida, _ = correr("inspeccionar", OBRA, "--fase", "traza", "--formato", "json")
        self.assertEqual(json.loads(salida)["traza"][-1]["accion"], "aceptar")

    def test_fase_derivacion(self):
        _, salida, _ = correr("inspeccionar", OBRA, "--fase", "derivacion")
        self.assertIn("programa  [1]", salida)
        self.assertIn("bloque_si  [8]", salida)
        _, salida, _ = correr("inspeccionar", OBRA, "--fase", "derivacion", "--formato", "dot")
        self.assertTrue(salida.startswith("digraph derivacion {"))
        codigo, _, error = correr("inspeccionar", OBRA, "--fase", "ast", "--formato", "dot")
        self.assertEqual(codigo, 2)
        self.assertIn("solo sirve con --fase derivacion", error)


    def test_fase_ast_anotado_y_declaraciones(self):
        _, salida, _ = correr("inspeccionar", REFERENCIA, "--fase", "ast-anotado")
        self.assertIn("autos ∈ [41, ∞)", salida)
        _, salida, _ = correr("inspeccionar", REFERENCIA, "--fase", "declaraciones")
        self.assertIn("Tabla de declaraciones", salida)
        self.assertIn("sensores", salida)
        self.assertIn("2:4, 7:4", salida)
        _, salida, _ = correr("inspeccionar", REFERENCIA, "--fase", "declaraciones", "--formato", "json")
        self.assertEqual(json.loads(salida)["declaraciones"][0]["identificador"], "autos")

    def test_fase_errores_json(self):
        _, salida, _ = correr("inspeccionar", ERROR, "--fase", "errores", "--formato", "json")
        (e,) = json.loads(salida)["diagnosticos"]
        self.assertEqual((e["codigo"], e["fase"]), ("TR-E201", "sintáctica"))

    def test_advertencia_se_muestra_como_advertencia(self):
        _, salida, _ = correr("inspeccionar", ADVERTENCIA, "--fase", "errores")
        self.assertIn("advertencia TR-W302 [fase semántica]", salida)

    def test_patrones(self):
        codigo, salida, _ = correr("patrones")
        self.assertEqual(codigo, 0)
        self.assertIn("(?!…)", salida)
        self.assertIn("Alfabeto del autómata", salida)
        self.assertRegex(salida, r"s\s+s\s+Separada de las demás minúsculas")
        _, salida, _ = correr("patrones", "--formato", "markdown")
        self.assertIn("## Símbolos de los patrones", salida)

    def test_tabla_tokens_y_automata(self):
        tabla = correr("tabla-tokens")[1]
        self.assertEqual(tabla.splitlines()[0].split("  ")[0], "Prioridad")
        for columna in ("Token", "Patrón (Expresión Regular)", "Acción"):
            self.assertIn(columna, tabla.splitlines()[0])
        self.assertRegex(tabla, r"1\s+KEYWORD_AMARILLO\s+AMARILLO\s+return KW_AMARILLO")
        self.assertNotIn("Estado", tabla)          # tabla de referencia: sin estados ni posiciones
        self.assertTrue(correr("automata", "--formato", "dot")[1].startswith("digraph"))
        self.assertIn("q12", correr("automata")[1])

    def test_funciones_pendientes_lo_dicen_claramente(self):
        for args, hito in ((("compilar", OBRA), "H5"), (("simular", "x.py", "--escenario", "e.csv"), "H6"),
                           (("inspeccionar", OBRA, "--fase", "ir"), "H5")):
            with self.subTest(args=args):
                codigo, _, err = correr(*args)
                self.assertEqual(codigo, 2)
                self.assertIn(hito, err)


if __name__ == "__main__":
    unittest.main()
