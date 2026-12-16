"""
Pruebas del analizador léxico de TRAFFIC.
Cada caso sale de una tabla del Avance 2; el número de sección va en el nombre de la prueba.

Ejecutar desde la carpeta del proyecto:
    python -m pytest tests
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from traffic.compiler.lexer import (ACEPTACION, DELTA, ESTADOS_ERROR, PALABRAS_RESERVADAS, TABLA_TOKENS,  # noqa: E402
                                    TIPOS_ENTREGADOS, Lexer, analizar, tabla_tokens_markdown)

EJEMPLO = "SI autos > 40\n    VERDE 60s\n    AMARILLO 5s\n    ROJO 30s\nFIN\n"


def tipos(fuente):
    tokens, _ = analizar(fuente)
    return [t.tipo for t in tokens]


def unico_error(caso, fuente):
    _, errores = analizar(fuente)
    caso.assertEqual(len(errores), 1, errores)
    return errores[0]


# Tabla δ del Avance 2 (sección 4.5): 13 estados × 13 clases
_ = None
DELTA_AVANCE_2 = [
    [1, 1, 1, 2, _, 5, 6, 7, 8, 10, 11, 12, _],
    [1, 1, 1, 1, 1, _, _, _, _, _, _, _, _],
    [4, 4, 3, 2, 4, _, _, _, _, _, _, _, _],
    [4, 4, 4, 4, 4, _, _, _, _, _, _, _, _],
    [4, 4, 4, 4, 4, _, _, _, _, _, _, _, _],
    [_, _, _, _, _, _, _, 9, _, _, _, _, _],
    [_, _, _, _, _, _, _, 9, _, _, _, _, _],
    [_, _, _, _, _, _, _, 9, _, _, _, _, _],
    [_, _, _, _, _, _, _, 9, _, _, _, _, _],
    [_, _, _, _, _, _, _, _, _, _, _, _, _],
    [10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, _, 10],
    [_, _, _, _, _, _, _, _, _, _, 11, _, _],
    [_, _, _, _, _, _, _, _, _, _, _, 12, _],
]


class TablaDeTransiciones(unittest.TestCase):
    def test_dimensiones_y_determinismo(self):
        self.assertEqual(len(DELTA), 21)                       # q0..q20
        for fila in DELTA:
            self.assertEqual(len(fila), 19)                    # 19 clases
            for destino in fila:                               # a lo más un destino por celda
                self.assertTrue(destino is None or 0 <= destino <= 20)

    def test_estados_de_aceptacion_y_de_error(self):
        self.assertEqual(ACEPTACION, {1, 2, 3, 5, 6, 9, 10, 11, 12, 16, 20})
        self.assertEqual(ESTADOS_ERROR, {4, 7, 8, 13, 14, 15, 17, 18, 19})
        self.assertEqual(ACEPTACION | ESTADOS_ERROR | {0}, set(range(21)))

    def test_conserva_la_tabla_del_avance_2(self):
        """Las filas q0–q12 y las 13 columnas originales no cambian, salvo dos celdas que
        ahora llevan a q13 para no fragmentar identificadores inválidos."""
        cambios = {(0, 4): 13, (1, 12): 13}       # δ(q0, _) y δ(q1, otro)
        for q in range(13):
            for c in range(13):
                with self.subTest(q=q, c=c):
                    self.assertEqual(DELTA[q][c], cambios.get((q, c), DELTA_AVANCE_2[q][c]))


class ProgramaDeEjemplo(unittest.TestCase):
    """Sección 5: el programa del primer avance produce exactamente estos 17 tokens."""

    ESPERADO = [
        ("KW_SI", "SI", 1, 1, None),
        ("ID", "autos", 1, 4, None),
        ("OP_MAYOR", ">", 1, 10, ">"),
        ("ENTERO", "40", 1, 12, 40),
        ("SALTO", "\n", 1, 14, None),
        ("KW_VERDE", "VERDE", 2, 5, None),
        ("TIEMPO", "60s", 2, 11, 60),
        ("SALTO", "\n", 2, 14, None),
        ("KW_AMARILLO", "AMARILLO", 3, 5, None),
        ("TIEMPO", "5s", 3, 14, 5),
        ("SALTO", "\n", 3, 16, None),
        ("KW_ROJO", "ROJO", 4, 5, None),
        ("TIEMPO", "30s", 4, 10, 30),
        ("SALTO", "\n", 4, 13, None),
        ("KW_FIN", "FIN", 5, 1, None),
        ("SALTO", "\n", 5, 4, None),
        ("FIN_ARCHIVO", "", 6, 1, None),
    ]

    def test_5_diecisiete_tokens(self):
        tokens, errores = analizar(EJEMPLO)
        self.assertEqual(errores, [])
        self.assertEqual([tuple(t) for t in tokens], self.ESPERADO)

    def test_5_recorridos(self):
        tokens, _ = analizar(EJEMPLO)
        self.assertEqual(tokens[0].recorrido, (0, 1, 1))           # SI
        self.assertEqual(tokens[3].recorrido, (0, 2, 2))           # 40
        self.assertEqual(tokens[6].recorrido, (0, 2, 2, 3))        # 60s
        self.assertEqual(tokens[9].recorrido, (0, 2, 3))           # 5s
        self.assertEqual(tokens[4].recorrido, (0, 12))             # salto

    def test_2_token_tiempo_completo(self):
        tokens, _ = analizar(EJEMPLO)
        self.assertEqual(tuple(tokens[6]), ("TIEMPO", "60s", 2, 11, 60))

    def test_4_4_crlf_da_las_mismas_posiciones(self):
        t_lf, _ = analizar(EJEMPLO)
        t_crlf, _ = analizar(EJEMPLO.replace("\n", "\r\n"))
        t_cr, _ = analizar(EJEMPLO.replace("\n", "\r"))
        pos = lambda ts: [(t.tipo, t.linea, t.columna) for t in ts]
        self.assertEqual(pos(t_lf), pos(t_crlf))
        self.assertEqual(pos(t_lf), pos(t_cr))

    def test_tc15_bom_y_crlf(self):
        """TC-15: mismo programa con BOM y finales \\r\\n → mismos tokens y posiciones."""
        t_lf, e_lf = analizar(EJEMPLO)
        t_win, e_win = analizar("\ufeff" + EJEMPLO.replace("\n", "\r\n"))
        self.assertEqual(e_win, [])
        self.assertEqual([(t.tipo, t.valor, t.linea, t.columna) for t in t_lf],
                         [(t.tipo, t.valor, t.linea, t.columna) for t in t_win])


class TablaDeTokensSincronizada(unittest.TestCase):
    """Doc. técnica §11.2: la tabla de la especificación se genera desde el código."""

    def test_docs_tabla_tokens_coincide_con_el_codigo(self):
        ruta = os.path.join(os.path.dirname(__file__), "..", "docs", "tabla_tokens.md")
        with open(ruta, encoding="utf-8") as f:
            self.assertEqual(f.read(), tabla_tokens_markdown(),
                             "docs/tabla_tokens.md está desactualizada: python -m traffic tabla-tokens --formato markdown > docs/tabla_tokens.md")

    def test_reservadas_de_la_tabla_son_las_del_analizador(self):
        de_la_tabla = {r.patron for r in TABLA_TOKENS if r.token.startswith("KEYWORD_")}
        self.assertEqual(de_la_tabla, set(PALABRAS_RESERVADAS))
        for r in TABLA_TOKENS:
            if r.token.startswith("KEYWORD_"):          # KEYWORD_SI → return KW_SI
                self.assertEqual((r.retorno, r.accion_texto),
                                 (PALABRAS_RESERVADAS[r.patron], f"return {PALABRAS_RESERVADAS[r.patron]}"))

    def test_todo_token_producido_esta_en_la_tabla(self):
        fuente = 'SI autos >= 40 # c\n VERDE 60s /* b */\nAMARILLO 5s\nROJO 3s\nFIN\n"x" @ 3.1\n'
        tokens, _ = analizar(fuente)
        self.assertTrue({t.tipo for t in tokens} <= TIPOS_ENTREGADOS)


class SiguienteToken(unittest.TestCase):
    """Sección 7.1: el analizador léxico entrega un token por llamada."""

    def test_un_token_por_llamada(self):
        lx = Lexer(EJEMPLO)
        self.assertEqual(tuple(lx.siguiente_token()), ("KW_SI", "SI", 1, 1, None))
        self.assertEqual(lx.i, 2)                               # solo leyó «SI»
        self.assertEqual(tuple(lx.siguiente_token()), ("ID", "autos", 1, 4, None))

    def test_misma_secuencia_que_analizar(self):
        lx = Lexer(EJEMPLO)
        tokens = []
        while not tokens or tokens[-1].tipo != "FIN_ARCHIVO":
            tokens.append(lx.siguiente_token())
        self.assertEqual(tokens, analizar(EJEMPLO)[0])

    def test_fin_archivo_se_repite(self):
        lx = Lexer("")
        self.assertEqual(lx.siguiente_token().tipo, "FIN_ARCHIVO")
        self.assertEqual(lx.siguiente_token().tipo, "FIN_ARCHIVO")
        self.assertEqual(len(lx.tokens), 1)

    def test_errores_en_el_camino_no_detienen_la_entrega(self):
        lx = Lexer("@ # comentario\n\n autos")
        self.assertEqual(lx.siguiente_token().tipo, "ERROR")       # el error también es un token
        self.assertEqual(lx.siguiente_token().tipo, "SALTO")       # la línea del error ya tenía un token
        self.assertEqual(lx.siguiente_token().tipo, "ID")          # descartó el comentario y la línea vacía
        self.assertEqual([e.codigo for e in lx.errores], ["TR-E101"])


class Desambiguacion(unittest.TestCase):
    """Sección 3.3."""

    def test_coincidencia_mas_larga_tiempo(self):
        self.assertEqual(tipos("60s"), ["TIEMPO", "FIN_ARCHIVO"])

    def test_coincidencia_mas_larga_operadores(self):
        for op, tipo in ((">=", "OP_MAYOR_EQ"), ("<=", "OP_MENOR_EQ"), ("==", "OP_IGUAL"), ("!=", "OP_DISTINTO")):
            tokens, errores = analizar(op)
            self.assertEqual(errores, [])
            self.assertEqual((tokens[0].tipo, tokens[0].valor), (tipo, op))
            self.assertEqual(len(tokens), 2)

    def test_operadores_simples(self):
        for op, tipo in ((">", "OP_MAYOR"), ("<", "OP_MENOR")):
            tokens, _ = analizar(op + " ")
            self.assertEqual((tokens[0].tipo, tokens[0].valor), (tipo, op))

    def test_s_separada_es_identificador(self):
        tokens, _ = analizar("60 s")
        self.assertEqual([(t.tipo, t.lexema) for t in tokens[:2]], [("ENTERO", "60"), ("ID", "s")])

    def test_distingue_mayusculas(self):
        self.assertEqual(tipos("si"), ["ID", "FIN_ARCHIVO"])
        self.assertEqual(tipos("SI"), ["KW_SI", "FIN_ARCHIVO"])

    def test_todas_las_reservadas(self):
        self.assertEqual(tipos("SI FIN VERDE AMARILLO ROJO"),
                         ["KW_SI", "KW_FIN", "KW_VERDE", "KW_AMARILLO", "KW_ROJO", "FIN_ARCHIVO"])

    def test_identificadores_validos(self):
        for lexema in ("autos", "autos_carril_2", "x1", "s", "a_"):
            tokens, errores = analizar(lexema)
            self.assertEqual(errores, [], lexema)
            self.assertEqual((tokens[0].tipo, tokens[0].lexema), ("ID", lexema))


class SaltosBlancosComentarios(unittest.TestCase):
    """Sección 4.4: reglas de la acción de SALTO."""

    def test_varias_lineas_dan_un_solo_salto(self):
        fuente = "SI\n\n   \n# comentario\n\t\nFIN"
        self.assertEqual(tipos(fuente), ["KW_SI", "SALTO", "KW_FIN", "FIN_ARCHIVO"])

    def test_sin_salto_al_inicio(self):
        self.assertEqual(tipos("\n\n# encabezado\n\nFIN\n"), ["KW_FIN", "SALTO", "FIN_ARCHIVO"])

    def test_comentario_y_blancos_se_descartan(self):
        self.assertEqual(tipos("SI autos > 40   # hora pico"),
                         ["KW_SI", "ID", "OP_MAYOR", "ENTERO", "FIN_ARCHIVO"])

    def test_comentario_admite_cualquier_caracter(self):
        _, errores = analizar("# año, señal @ ; á é\nFIN")
        self.assertEqual(errores, [])

    def test_archivo_vacio(self):
        tokens, errores = analizar("")
        self.assertEqual(errores, [])
        self.assertEqual([tuple(t) for t in tokens], [("FIN_ARCHIVO", "", 1, 1, None)])


class ErroresLexicos(unittest.TestCase):
    """Sección 6: código, posición y sugerencia de cada error."""

    def test_e101_caracter_ilegal(self):
        tokens, errores = analizar("SI autos > 4@0")
        self.assertEqual(len(errores), 1)
        e = errores[0]
        self.assertEqual((e.codigo, e.lexema, e.linea, e.columna), ("TR-E101", "@", 1, 13))
        # modo pánico: sigue analizando después del error
        self.assertEqual([(t.tipo, t.valor) for t in tokens if t.tipo == "ENTERO"],
                         [("ENTERO", 4), ("ENTERO", 0)])

    def test_e101_asignacion(self):
        e = unico_error(self, "SI autos = 40")
        self.assertEqual((e.codigo, e.linea, e.columna, e.estado), ("TR-E101", 1, 10, "q7"))
        self.assertIn("para comparar use ==", e.sugerencia)

    def test_e101_exclamacion_aislada(self):
        e = unico_error(self, "autos ! 3")
        self.assertEqual((e.codigo, e.estado), ("TR-E101", "q8"))

    def test_e105_letras_no_ascii(self):
        e = unico_error(self, "ñ")                       # antes TR-E101; ahora identificador inválido
        self.assertEqual(e.codigo, "TR-E105")

    def test_e105_guion_bajo_al_inicio_no_fragmenta(self):
        tokens, errores = analizar("_x")                 # antes TR-E101 + ID «x»; ahora un solo error
        self.assertEqual([(e.codigo, e.lexema) for e in errores], [("TR-E105", "_x")])
        self.assertEqual([t.tipo for t in tokens], ["ERROR", "FIN_ARCHIVO"])

    def test_e102_duracion_completa(self):
        e = unico_error(self, "VERDE 60seg")
        self.assertEqual((e.codigo, e.lexema, e.linea, e.columna, e.estado),
                         ("TR-E102", "60seg", 1, 7, "q4"))
        self.assertEqual(e.recorrido, (0, 2, 2, 3, 4, 4))           # tabla de 4.2

    def test_e102_otros_numeros_mal_formados(self):
        for lexema in ("60x", "60S", "6_0", "60ss", "60s5"):
            e = unico_error(self, lexema)
            self.assertEqual((e.codigo, e.lexema), ("TR-E102", lexema))

    def test_e103_quiso_decir(self):
        e = unico_error(self, "Si autos > 40")
        self.assertEqual((e.codigo, e.linea, e.columna), ("TR-E103", 1, 1))
        self.assertEqual(e.sugerencia, "¿quiso decir SI?")

    def test_e103_no_se_parte(self):
        tokens, errores = analizar("SIautos")
        self.assertEqual([(e.codigo, e.lexema) for e in errores], [("TR-E103", "SIautos")])
        self.assertEqual(tipos("SIautos"), ["ERROR", "FIN_ARCHIVO"])

    def test_e103_palabra_desconocida(self):
        for lexema in ("AZUL", "Rojo", "aUTOS"):
            self.assertEqual(unico_error(self, lexema).codigo, "TR-E103")

    def test_e104_limite_de_31(self):
        self.assertEqual(tipos("a" * 31), ["ID", "FIN_ARCHIVO"])
        e = unico_error(self, "a" * 32)
        self.assertEqual((e.codigo, e.columna), ("TR-E104", 1))

    def test_reporta_todos_los_errores_en_una_pasada(self):
        fuente = "Si autos = 40\n    VERDE 60seg\n    ROJO 3@0s\n"
        _, errores = analizar(fuente)
        self.assertEqual([(e.codigo, e.linea, e.columna) for e in errores],
                         [("TR-E103", 1, 1), ("TR-E101", 1, 10), ("TR-E102", 2, 11), ("TR-E101", 3, 11)])

    def test_formato_del_mensaje(self):
        fuente = "SI autos > 40\n    VERDE 60seg\n"
        _, errores = analizar(fuente)
        texto = errores[0].formatear(fuente, "obra.trf")
        self.assertEqual(texto,
                         "Error léxico [línea 2, columna 11]: Duración mal formada '60seg'\n"
                         " -->     VERDE 60seg\n"
                         "               ^~~~~\n"
                         "     TR-E102 · sugerencia: una duración es un entero seguido de s, por ejemplo 60s")


if __name__ == "__main__":
    unittest.main()
