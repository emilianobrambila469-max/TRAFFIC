"""
Pruebas de la especificación de mejora del analizador léxico.

Cubre lo que pide su sección 8: todos los tokens válidos, palabras reservadas frente a
identificadores parecidos, operadores de uno y dos caracteres, espacios y comentarios,
los seis tipos de error léxico (A a F), varios errores en un archivo, código válido
después de un error, y la integración con el analizador sintáctico.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from traffic.compiler.lexer import (AFD_ESCAPE, ALFABETO, NOMBRES_CLASE, Lexer, analizar, clase,  # noqa: E402
                                    escape_valido)
from traffic.compiler.pipeline import compilar  # noqa: E402
from traffic.compiler.tokens import (CODIGOS, DISCARD, ERROR, RETURN, SIMBOLOS_PATRON, TABLA_TOKENS,  # noqa: E402
                                     reglas_del_estado)


def tokens(fuente):
    return [(t.tipo, t.lexema) for t in analizar(fuente)[0] if t.tipo not in ("SALTO", "FIN_ARCHIVO")]


def errores(fuente):
    return [(e.codigo, e.lexema, e.linea, e.columna) for e in analizar(fuente)[1]]


class TablaEstatica(unittest.TestCase):
    """§1: prioridad, token, patrón y acción; prioridades explícitas."""

    def test_columnas_y_acciones(self):
        for r in TABLA_TOKENS:
            with self.subTest(token=r.token, patron=r.patron):
                self.assertIn(r.accion, (RETURN, DISCARD, ERROR))
                self.assertTrue(r.patron)
                self.assertIsInstance(r.prioridad, int)
                if r.retorno is None:
                    self.assertEqual(r.accion_texto.split()[0], "descartar")
                else:                                   # «return KW_SI», «return ENTERO, val=…»
                    self.assertTrue(r.accion_texto.startswith(f"return {r.retorno}"))
                if r.accion == ERROR:
                    self.assertEqual(r.token, "ERROR")
                    self.assertTrue(r.codigo_error.startswith("TR-E1"))

    def test_orden_de_prioridades(self):
        """Reservadas < identificadores < literales < operadores dobles < simples <
        delimitadores < descartables < errores (menor número = mayor prioridad)."""
        p = {}
        for r in TABLA_TOKENS:
            p.setdefault(r.token, set()).add(r.prioridad)
        grupos = [["KEYWORD_SI", "KEYWORD_FIN", "KEYWORD_VERDE", "KEYWORD_AMARILLO", "KEYWORD_ROJO"],
                  ["IDENTIFICADOR"], ["TIEMPO", "ENTERO", "CADENA"],
                  ["OP_IGUAL", "OP_DISTINTO", "OP_MENOR_EQ", "OP_MAYOR_EQ"], ["OP_MENOR", "OP_MAYOR"],
                  ["SALTO", "FIN_ARCHIVO"], ["BLANCO", "COMENTARIO", "COMENTARIO_BLOQUE"], ["ERROR"]]
        valores = []
        for grupo in grupos:
            del_grupo = set().union(*(p[t] for t in grupo))
            self.assertEqual(len(del_grupo), 1, grupo)           # misma prioridad dentro del grupo
            valores.append(del_grupo.pop())
        self.assertEqual(valores, sorted(valores))
        self.assertEqual(len(set(valores)), len(valores))
        self.assertEqual(sum(len(g) for g in grupos), len(p))     # ningún token fuera de los grupos
        maximo_valido = max(r.prioridad for r in TABLA_TOKENS if r.accion != ERROR)
        self.assertTrue(all(r.prioridad > maximo_valido for r in TABLA_TOKENS if r.accion == ERROR))

    def test_codigos_numericos_unicos(self):
        self.assertEqual(len(set(CODIGOS.values())), len(CODIGOS))
        for r in TABLA_TOKENS:
            with self.subTest(token=r.token):
                self.assertEqual(r.codigo is None, r.accion == DISCARD)

    def test_las_reglas_de_q1_se_prueban_por_prioridad(self):
        reglas = reglas_del_estado(1)
        self.assertEqual([r.prioridad for r in reglas], sorted(r.prioridad for r in reglas))
        self.assertEqual([r.token for r in reglas[:6]],
                         ["KEYWORD_SI", "KEYWORD_FIN", "KEYWORD_VERDE", "KEYWORD_AMARILLO", "KEYWORD_ROJO",
                          "IDENTIFICADOR"])
        self.assertEqual([r.retorno for r in reglas[:6]], ["KW_SI", "KW_FIN", "KW_VERDE", "KW_AMARILLO",
                                                           "KW_ROJO", "ID"])

    def test_todos_los_tokens_validos(self):
        fuente = 'SI FIN VERDE AMARILLO ROJO autos 60s 40 "hola" >= <= == != > <\n'
        self.assertEqual([t.tipo for t in analizar(fuente)[0]],
                         ["KW_SI", "KW_FIN", "KW_VERDE", "KW_AMARILLO", "KW_ROJO", "ID", "TIEMPO", "ENTERO",
                          "CADENA", "OP_MAYOR_EQ", "OP_MENOR_EQ", "OP_IGUAL", "OP_DISTINTO", "OP_MAYOR",
                          "OP_MENOR", "SALTO",
                          "FIN_ARCHIVO"])
        self.assertEqual(errores(fuente), [])


class PatronesDeLaTablaDeTokens(unittest.TestCase):
    """La columna Patrón (Expresión Regular) describe lo mismo que reconoce el AFD: cada
    muestra que coincide completa con el patrón de una regla válida produce exactamente un
    token de esa regla, y al revés."""

    MUESTRAS = ["SI", "FIN", "VERDE", "AMARILLO", "ROJO", "Si", "si", "autos", "x", "a_1", "s", "fin",
                "a" * 31, "a" * 32, "60s", "0s", "0", "40", "007", "60seg", "3.14", '"hola"', '""',
                '"a\\n b"', '"\\""', '"\\q"', '"sin cierre', "==", "!=", "<=", ">=", "<", ">", "=", "!",
                "=>", " ", "\t ", "# nota", "/* a */", "/**/", "/* * / */", "/* x", "@", "_x", "mi-var"]

    def _reglas_regex(self):
        for r in TABLA_TOKENS:
            if r.token in ("SALTO", "FIN_ARCHIVO", "ERROR"):
                continue                    # SALTO cuenta grupos; FIN_ARCHIVO no es texto; ERROR es complemento
            yield r, re.compile(r.patron.split("   ")[0])

    def _unico_token(self, muestra):
        """Nombre de la regla que reconoce toda la muestra, o None si no es un solo lexema."""
        lx = Lexer(muestra)
        lx.analizar()
        utiles = [t for t in lx.tokens if t.tipo != "FIN_ARCHIVO"]
        if not utiles:                      # se descartó todo: blanco o comentario
            return "descartado"
        if len(utiles) == 1 and utiles[0].lexema == muestra and not utiles[0].es_error:
            return utiles[0].nombre
        return None

    def test_patron_y_automata_coinciden(self):
        reglas = list(self._reglas_regex())
        for muestra in self.MUESTRAS:
            with self.subTest(muestra=muestra):
                por_patron = [r for r, rx in reglas if rx.fullmatch(muestra)
                              and (r.token != "IDENTIFICADOR" or len(muestra) <= 31)]
                resultado = self._unico_token(muestra)
                if por_patron:
                    ganadora = min(por_patron, key=lambda r: r.prioridad)
                    esperado = "descartado" if ganadora.retorno is None else ganadora.token
                    self.assertEqual(resultado, esperado)
                else:
                    self.assertIn(resultado, (None,))


class ReservadasEIdentificadores(unittest.TestCase):
    """§1: una palabra reservada no se reconoce como parte de un identificador más largo."""

    def test_clasificacion(self):
        casos = {"SI": "KW_SI", "FIN": "KW_FIN", "VERDE": "KW_VERDE", "si": "ID", "sistema": "ID",
                 "fin": "ID", "final": "ID", "rojo": "ID", "verde_claro": "ID", "s": "ID"}
        for lexema, tipo in casos.items():
            with self.subTest(lexema=lexema):
                self.assertEqual(tokens(lexema), [(tipo, lexema)])

    def test_no_se_parte_en_reservada_mas_resto(self):
        for lexema in ("SIautos", "FINAL", "VERDEclaro", "ROJO2"):
            with self.subTest(lexema=lexema):
                self.assertEqual(tokens(lexema), [("ERROR", lexema)])
                self.assertEqual(errores(lexema)[0][0], "TR-E103")


class MaximaCoincidencia(unittest.TestCase):
    """§1: el lexema válido más largo; prioridad solo ante empates de longitud."""

    def test_operadores(self):
        self.assertEqual(tokens(">="), [("OP_MAYOR_EQ", ">=")])
        self.assertEqual(tokens("> ="), [("OP_MAYOR", ">"), ("ERROR", "=")])
        self.assertEqual(tokens("=="), [("OP_IGUAL", "==")])
        self.assertEqual(tokens("="), [("ERROR", "=")])
        self.assertEqual(tokens("!="), [("OP_DISTINTO", "!=")])
        self.assertEqual(tokens("!"), [("ERROR", "!")])
        self.assertEqual(tokens("<=<"), [("OP_MENOR_EQ", "<="), ("OP_MENOR", "<")])

    def test_literales(self):
        self.assertEqual(tokens("60s"), [("TIEMPO", "60s")])
        self.assertEqual(tokens("60 s"), [("ENTERO", "60"), ("ID", "s")])
        self.assertEqual(tokens("3.14.15"), [("ERROR", "3.14.15")])

    def test_comentarios(self):
        self.assertEqual(tokens("/**/ x"), [("ID", "x")])
        self.assertEqual(tokens("/***/ x"), [("ID", "x")])
        self.assertEqual(tokens("/ x"), [("ERROR", "/"), ("ID", "x")])


class EspaciosYComentarios(unittest.TestCase):
    def test_no_generan_tokens_ni_entradas(self):
        lx = Lexer("VERDE   5s\t# luz\n/* varias\nlíneas */\nROJO 3s")
        lx.analizar()
        self.assertEqual([t.tipo for t in lx.tokens],
                         ["KW_VERDE", "TIEMPO", "SALTO", "KW_ROJO", "TIEMPO", "FIN_ARCHIVO"])
        self.assertEqual([e.lexema for e in lx.tabla_simbolos], ["VERDE", "5s", "ROJO", "3s"])
        self.assertEqual([(c[0], c[1]) for c in lx.comentarios], [(1, 12), (2, 1)])

    def test_posiciones_despues_de_un_comentario_de_varias_lineas(self):
        toks = analizar("/* a\nbb\nccc */ VERDE 5s")[0]
        self.assertEqual((toks[0].tipo, toks[0].linea, toks[0].columna), ("KW_VERDE", 3, 8))

    def test_comentario_de_varias_lineas_no_genera_salto(self):
        self.assertEqual([t.tipo for t in analizar("VERDE 5s /* a\nb */ ROJO 3s")[0]],
                         ["KW_VERDE", "TIEMPO", "KW_ROJO", "TIEMPO", "FIN_ARCHIVO"])

    def test_dentro_de_una_cadena_no_hay_comentarios(self):
        self.assertEqual(tokens('"# no es comentario /* tampoco */"'),
                         [("CADENA", '"# no es comentario /* tampoco */"')])


class Cadenas(unittest.TestCase):
    def test_valor_procesado_con_escapes(self):
        (t, _) = analizar('"a\\tb\\nc \\"x\\" \\\\"')[0]
        self.assertEqual((t.tipo, t.valor), ("CADENA", 'a\tb\nc "x" \\'))
        self.assertEqual(t.lexema, '"a\\tb\\nc \\"x\\" \\\\"')            # el lexema conserva el texto

    def test_letras_con_acento_permitidas_dentro(self):
        (t, _) = analizar('"año"')[0]
        self.assertEqual((t.tipo, t.valor), ("CADENA", "año"))

    def test_afd_de_escapes(self):
        for s in ("\\n", "\\t", '\\"', "\\\\"):
            self.assertTrue(escape_valido(s), s)
        for s in ("\\q", "\\a", "\\0", "x"):
            self.assertFalse(escape_valido(s), s)
        self.assertEqual(AFD_ESCAPE[("e0", "\\")], "e1")


class SeisErroresLexicos(unittest.TestCase):
    """§3: cada tipo de error, su posición y su recuperación."""

    def test_a_caracter_ilegal_se_reporta_y_se_descarta(self):
        self.assertEqual(errores("SI autos > 4@0"), [("TR-E101", "@", 1, 13)])
        self.assertEqual(tokens("SI autos > 4@0")[-3:], [("ENTERO", "4"), ("ERROR", "@"), ("ENTERO", "0")])
        for c in ("$", "\\", "*", "/", ".", "%", ";"):
            with self.subTest(c=c):
                self.assertEqual(errores(f"x {c} y"), [("TR-E101", c, 1, 3)])

    def test_b_cadena_no_cerrada_recupera_en_la_linea_siguiente(self):
        fuente = 'VERDE 5s\n"Hola mundo\nROJO 3s\n'
        self.assertEqual(errores(fuente), [("TR-E106", '"Hola mundo', 2, 1)])
        toks = analizar(fuente)[0]
        self.assertEqual([(t.tipo, t.linea) for t in toks][3:7],
                         [("ERROR", 2), ("SALTO", 2), ("KW_ROJO", 3), ("TIEMPO", 3)])

    def test_c_numero_mal_formado_es_un_solo_error(self):
        for lexema in ("3.14.2", "3.14", "60seg", "60x", "60s5", "6_0", "5ñ"):
            with self.subTest(lexema=lexema):
                self.assertEqual(tokens(lexema), [("ERROR", lexema)])
                self.assertEqual(errores(lexema)[0][0], "TR-E102")

    def test_d_identificador_invalido_no_se_fragmenta(self):
        for lexema in ("mi-variable", "año", "_x", "autos$", "autos.total", "x@y", "ñandú"):
            with self.subTest(lexema=lexema):
                self.assertEqual(tokens(lexema), [("ERROR", lexema)])
                self.assertEqual(errores(lexema), [("TR-E105", lexema, 1, 1)])

    def test_e_comentario_no_cerrado_hasta_el_fin_del_archivo(self):
        fuente = "VERDE 5s\n/* inicio sin cierre\nROJO 3s\n"
        self.assertEqual(errores(fuente), [("TR-E107", "/* inicio sin cierre\nROJO 3s\n", 2, 1)])
        self.assertEqual([t.tipo for t in analizar(fuente)[0]],
                         ["KW_VERDE", "TIEMPO", "SALTO", "ERROR", "FIN_ARCHIVO"])

    def test_f_escape_invalido_no_pierde_el_resto_de_la_cadena(self):
        toks, errs = analizar('"a \\q b \\z c" VERDE 5s')
        self.assertEqual([(e.codigo, e.lexema, e.columna) for e in errs],
                         [("TR-E108", "\\q", 4), ("TR-E108", "\\z", 9)])
        self.assertEqual([t.tipo for t in toks], ["CADENA", "ERROR", "ERROR", "KW_VERDE", "TIEMPO", "FIN_ARCHIVO"])
        self.assertEqual(toks[0].valor, "a \\q b \\z c")

    def test_categorias(self):
        casos = {"@": "Carácter ilegal", "=": "Operador incompleto", "3.1": "Número mal formado",
                 "Si": "Palabra no reconocida", "a-b": "Identificador con caracteres inválidos",
                 '"x': "Literal de cadena no cerrada", "/* x": "Comentario de bloque no cerrado",
                 '"\\q"': "Secuencia de escape inválida", "a" * 32: "Identificador demasiado largo"}
        for fuente, categoria in casos.items():
            with self.subTest(fuente=fuente):
                (e,) = analizar(fuente)[1]
                self.assertEqual(e.categoria, categoria)


class TokenErrorYTablaDeSimbolos(unittest.TestCase):
    """§2, §3 y §5: los errores están en el arreglo de tokens y en la tabla de símbolos."""

    FUENTE = 'SI autos > 4@0\n"sin cierre\nSI mi-variable > 3.14.2\n/* fin'

    def test_un_token_error_por_diagnostico(self):
        lx = Lexer(self.FUENTE)
        lx.analizar()
        errores_flujo = [t for t in lx.tokens if t.es_error]
        self.assertEqual(len(errores_flujo), len(lx.errores))
        for t, d in zip(errores_flujo, lx.errores):
            self.assertIs(t.error, d)
            self.assertEqual((t.lexema, t.linea, t.columna, t.codigo), (d.lexema, d.linea, d.columna, 300))

    def test_tabla_de_simbolos_en_orden_y_sin_saltos(self):
        lx = Lexer(self.FUENTE)
        lx.analizar()
        lexemas = [t for t in lx.tokens if t.tipo not in ("SALTO", "FIN_ARCHIVO")]
        self.assertEqual([(e.numero, e.lexema, e.tipo_token, e.linea, e.columna) for e in lx.tabla_simbolos],
                         [(i, t.lexema, t.nombre, t.linea, t.columna) for i, t in enumerate(lexemas, 1)])
        self.assertEqual([e.lexema for e in lx.tabla_simbolos.errores()],
                         ["@", '"sin cierre', "mi-variable", "3.14.2", "/* fin"])

    def test_tipo_de_token_es_el_nombre_de_la_tabla_de_tokens(self):
        """Tabla de símbolos: # | Lexema | Tipo de Token | Línea | Columna, con los nombres
        de la columna Token (KEYWORD_SI, IDENTIFICADOR, OP_MAYOR…)."""
        lx = Lexer("SI autos > 40\n  VERDE 60s\nFIN\n")
        lx.analizar()
        self.assertEqual([(e.numero, e.lexema, e.tipo_token, e.linea, e.columna) for e in lx.tabla_simbolos], [
            (1, "SI", "KEYWORD_SI", 1, 1), (2, "autos", "IDENTIFICADOR", 1, 4), (3, ">", "OP_MAYOR", 1, 10),
            (4, "40", "ENTERO", 1, 12), (5, "VERDE", "KEYWORD_VERDE", 2, 3), (6, "60s", "TIEMPO", 2, 9),
            (7, "FIN", "KEYWORD_FIN", 3, 1)])
        nombres = {r.token for r in TABLA_TOKENS}
        self.assertTrue({e.tipo_token for e in lx.tabla_simbolos} <= nombres)
        self.assertEqual(lx.tabla_simbolos.texto().splitlines()[0].split("  ")[:2], ["#", "Lexema"])
        self.assertIn("Tipo de Token", lx.tabla_simbolos.texto().splitlines()[0])

    def test_arreglo_conserva_el_orden_de_aparicion(self):
        toks = analizar(self.FUENTE)[0]
        posiciones = [(t.linea, t.columna) for t in toks]
        self.assertEqual(posiciones, sorted(posiciones))

    def test_estructura_del_token(self):
        t42 = analizar("SI autos > 42")[0][3]
        self.assertEqual(t42.como_dict(), {"tipo": "ENTERO", "codigo": 263, "lexema": "42",
                                           "linea": 1, "columna": 12, "valor": 42})
        terr = analizar("@")[0][0]
        self.assertEqual(terr.como_dict()["error"]["categoria"], "Carácter ilegal")

    def test_sin_errores_duplicados(self):
        diags = analizar(self.FUENTE)[1]
        claves = [(d.codigo, d.linea, d.columna) for d in diags]
        self.assertEqual(len(claves), len(set(claves)))


class VariosErroresYCodigoValido(unittest.TestCase):
    FUENTE = ("# Los seis tipos de error léxico en un solo archivo\n"
              "SI autos > 4@0\n    VERDE 60s\n    AMARILLO 5s\n    ROJO 30s\nFIN\n"
              '"aviso sin cerrar\n'
              "SI 3.14.15 < autos\n    VERDE 20s\nFIN\n"
              "SI mi-variable > 10\nFIN\n"
              '"texto \\q con escape inválido"\n'
              "VERDE 15s\n"
              "/* comentario sin cerrar\nROJO 99s\n")

    def test_una_sola_pasada(self):
        self.assertEqual([(c, l, k) for c, _, l, k in errores(self.FUENTE)],
                         [("TR-E101", 2, 13), ("TR-E106", 7, 1), ("TR-E102", 8, 4), ("TR-E105", 11, 4),
                          ("TR-E108", 13, 8), ("TR-E107", 15, 1)])

    def test_errores_sintacticos_solo_donde_se_corrigio_un_token_error(self):
        """El único error sintáctico es el del identificador que se pudo corregir
        (mi-variable → mi_variable), en el mismo lugar que su error léxico (DI-24)."""
        r = compilar(self.FUENTE)
        sintacticos = [(d.codigo, d.linea, d.columna, d.correccion) for d in r.de_fase("sintáctica")]
        self.assertEqual(sintacticos, [("TR-E201", 11, 4, "SI mi_variable > 10")])

    def test_el_codigo_valido_se_sigue_analizando(self):
        r = compilar(self.FUENTE)
        resumen = [(type(s).__name__, s.linea) for s in r.ast.sentencias]
        self.assertEqual(resumen, [("BloqueSi", 2), ("BloqueSi", 8), ("BloqueSi", 11), ("Luz", 14)])
        self.assertEqual([l.color for l in r.ast.sentencias[0].luces], ["VERDE", "AMARILLO", "ROJO"])


class MensajesDeError(unittest.TestCase):
    """§4: tipo, línea, columna, descripción, línea original e indicador de inicio y extensión."""

    def mensaje(self, fuente):
        (d,) = analizar(fuente)[1]
        return d.formatear(fuente).split("\n")

    def test_caracter_ilegal(self):
        m = self.mensaje("SI autos > 5$3")
        self.assertEqual(m[:3], ["Error léxico [línea 1, columna 13]: Carácter ilegal '$'",
                                 " --> SI autos > 5$3",
                                 "                 ^"])

    def test_cadena_no_cerrada(self):
        m = self.mensaje('VERDE 5s\n    "Hola mundo')
        self.assertEqual(m[:3], ["Error léxico [línea 2, columna 5]: Literal de cadena no cerrada",
                                 ' -->     "Hola mundo',
                                 "         ^~~~~~~~~~~"])

    def test_numero_mal_formado(self):
        m = self.mensaje("SI autos > 3.14.15")
        self.assertEqual(m[:3], ["Error léxico [línea 1, columna 12]: Número mal formado '3.14.15'",
                                 " --> SI autos > 3.14.15",
                                 "                ^~~~~~~"])

    def test_la_marca_empieza_en_la_columna_y_mide_el_lexema(self):
        for fuente in ("@", "  mi-variable", "\tSI autos > 60seg", '"abc', "x /* uno\ndos"):
            (d,) = analizar(fuente)[1]
            linea_marca = d.formatear(fuente).split("\n")[2]
            with self.subTest(fuente=fuente):
                self.assertEqual(linea_marca.index("^") - 5, d.columna - 1)
                self.assertEqual(len(linea_marca.strip()), len(d.lexema.split("\n")[0]))

    def test_errores_sintacticos_usan_su_propio_formato(self):
        fuente = "VERDE 60\n"
        (d,) = compilar(fuente).diagnosticos
        self.assertTrue(d.formatear(fuente, "obra.trf").startswith("error: obra.trf:1:7: "))


class IntegracionConElParser(unittest.TestCase):
    """§6: el parser reconoce los tokens ERROR, no los duplica y se recupera."""

    def test_no_duplica_el_error_lexico(self):
        r = compilar("SI autos > 4@0\n    VERDE 60s\nFIN\n")
        self.assertEqual([d.codigo for d in r.diagnosticos], ["TR-E101"])

    def test_linea_que_empieza_con_error_se_descarta_y_se_sigue(self):
        r = compilar("@ VERDE 5s\nROJO 3s\n")
        self.assertEqual([d.codigo for d in r.diagnosticos], ["TR-E101"])
        self.assertEqual([(s.color, s.linea) for s in r.ast.sentencias], [("ROJO", 2)])

    def test_no_inventa_una_condicion_con_tokens_que_sobrevivieron(self):
        """Antes, «SI autos => 25» perdía el «=» y el parser veía «SI autos > 25»."""
        r = compilar("SI autos => 25\n    VERDE 5s\nFIN\n")
        self.assertIsNone(r.ast.sentencias[0].condicion)
        self.assertEqual([d.codigo for d in r.diagnosticos], ["TR-E101"])

    def test_si_descartado_no_genera_fin_sin_si(self):
        self.assertEqual([d.codigo for d in compilar("= SI autos > 3\n    VERDE 5s\nFIN\n").diagnosticos], ["TR-E101"])

    def test_si_corregido_lo_cierra_el_primer_fin(self):
        r = compilar("Si autos > 3\nFIN\nFIN\nFIN\n")
        self.assertEqual([(d.codigo, d.linea) for d in r.diagnosticos],
                         [("TR-E103", 1), ("TR-E201", 1), ("TR-E203", 3), ("TR-E203", 4)])

    def test_fin_descartado_no_genera_si_anidado(self):
        fuente = "SI autos > 3\n    VERDE 5s\n@ FIN\nSI autos < 2\n    ROJO 5s\nFIN\n"
        self.assertEqual([d.codigo for d in compilar(fuente).diagnosticos], ["TR-E101"])

    def test_cadena_fuera_de_lugar_es_error_sintactico(self):
        (d,) = compilar('VERDE 5s\n"hola"\n').diagnosticos
        self.assertEqual((d.codigo, d.linea, d.columna), ("TR-E201", 2, 1))
        self.assertIn("ninguna instrucción", d.sugerencia)

    def test_el_parser_registra_los_errores_lexicos_que_vio(self):
        from traffic.compiler.parser import Parser
        lx = Lexer("@ VERDE 5s\nROJO 3s\n")
        p = Parser(lx)
        p.programa()
        self.assertEqual([t.lexema for t in p.errores_lexicos_vistos], ["@"])
        self.assertEqual(p.errores, [])


if __name__ == "__main__":
    unittest.main()


class SimbolosDeLosPatrones(unittest.TestCase):
    """La tabla «Símbolos de los patrones» explica todos los símbolos que se usan en la
    columna Patrón, y el alfabeto coincide con las clases del autómata."""

    PROSA = ("carácter fuera del alfabeto", "EOF (fin de la entrada)", "letra_no_ascii",
             "(máximo 31 caracteres)", "que no sea palabra reservada ni identificador", "(dentro de una cadena)")

    @staticmethod
    def simbolos_usados(patron):
        """Recorre un patrón y devuelve el renglón de la tabla que explica cada símbolo especial."""
        usados, i = set(), 0
        while i < len(patron):
            c = patron[i]
            if c == "\\":
                siguiente = patron[i + 1]
                usados.add("\\" + siguiente if siguiente in "nrtwWsZ" else "\\\\, \\*, \\.")
                i += 2
                continue
            if c == "[":
                usados.add("[^…]" if patron[i + 1] == "^" else "[a-z]")
                i += 1
                while patron[i] != "]" or patron[i - 1] == "[":
                    i += 2 if patron[i] == "\\" else 1
                i += 1
                continue
            if patron.startswith("(?!", i):
                usados.add("(?!…)")
                i += 3
                continue
            if c == "{":
                usados.add("{31,}")
                i = patron.index("}", i) + 1
                continue
            if c in "()":
                usados.add("( )")
            elif c in "*+?|.$":
                usados.add(c)
            elif c == "Y":
                usados.add("Y")
            i += 1
        return usados

    def test_todo_simbolo_usado_esta_explicado(self):
        explicados = {x.simbolo for x in SIMBOLOS_PATRON}
        for r in TABLA_TOKENS:
            patron = r.patron
            for prosa in self.PROSA:
                patron = patron.replace(prosa, "")
            if "letra_no_ascii" in r.patron:
                self.assertIn("letra_no_ascii", explicados)
            with self.subTest(token=r.token, patron=r.patron):
                self.assertLessEqual(self.simbolos_usados(patron), explicados)

    def test_cada_simbolo_explicado_se_usa_y_su_ejemplo_esta_en_la_tabla(self):
        for x in SIMBOLOS_PATRON:
            with self.subTest(simbolo=x.simbolo):
                patrones = [r.patron for r in TABLA_TOKENS if r.token == x.token]
                self.assertTrue(patrones, x.token)
                for parte in x.ejemplo.split("…"):
                    self.assertTrue(any(parte in p for p in patrones), (parte, patrones))

    def test_alfabeto_igual_a_las_clases_del_automata(self):
        self.assertEqual([a[0] for a in ALFABETO], NOMBRES_CLASE)
        for nombre, _caracteres, _uso, ejemplos in ALFABETO:
            for c in ejemplos:
                with self.subTest(clase=nombre, caracter=c):
                    self.assertEqual(NOMBRES_CLASE[clase(c)], nombre)
