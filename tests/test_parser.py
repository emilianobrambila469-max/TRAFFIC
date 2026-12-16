"""
Pruebas del analizador sintáctico (hito H3).
Casos TC-06 a TC-08 de la Documentación técnica (§11.1) y errores TR-E201 a TR-E204 (§6.6).
Estas pruebas revisan solo los diagnósticos de las fases 1 y 2.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from traffic.compiler.ast_nodes import BloqueSi, Entero, Identificador, Luz, ast_texto  # noqa: E402
from traffic.compiler.lexer import Lexer  # noqa: E402
from traffic.compiler.parser import Parser  # noqa: E402
from traffic.compiler.pipeline import compilar  # noqa: E402

EJEMPLO = "SI autos > 40\n    VERDE 60s\n    AMARILLO 5s\n    ROJO 30s\nFIN\n"


def diags_1_2(fuente):
    return [d for d in compilar(fuente).diagnosticos if d.fase in ("léxica", "sintáctica")]


def codigos(fuente):
    return [(e.codigo, e.linea, e.columna) for e in diags_1_2(fuente)]


class TokensBajoDemanda(unittest.TestCase):
    """Sección 7.1 y Anexo C (Tema 4, p. 4): el parser pide cada token cuando lo necesita."""

    def test_el_parser_no_lee_todo_el_archivo_de_golpe(self):
        lx = Lexer(EJEMPLO + "SI autos < 5\n    ROJO 9s\nFIN\n")
        p = Parser(lx)
        self.assertEqual(len(lx.tokens), 1)              # solo el token de anticipación
        while not (p.traza and p.traza[-1].accion == "emparejar FIN"):
            p.paso()                                     # analiza hasta el FIN del primer bloque
        self.assertEqual(lx.tokens[-1].linea, 5)         # el léxico va apenas en ese FIN
        self.assertLess(len(lx.tokens), 20)
        p.programa()
        self.assertEqual(lx.tokens[-1].tipo, "FIN_ARCHIVO")

    def test_tambien_acepta_una_lista_de_tokens(self):
        from traffic.compiler.lexer import analizar
        tokens, _ = analizar(EJEMPLO)
        self.assertEqual(ast_texto(Parser(tokens).programa()), ast_texto(compilar(EJEMPLO).ast))


class ArbolDelPrograma(unittest.TestCase):
    def test_programa_del_avance(self):
        r = compilar(EJEMPLO)
        self.assertEqual(r.diagnosticos, [])
        (bloque,) = r.ast.sentencias
        self.assertIsInstance(bloque, BloqueSi)
        self.assertEqual((bloque.linea, bloque.columna, bloque.cerrado), (1, 1, True))
        c = bloque.condicion
        self.assertEqual(c.operador, ">")
        self.assertEqual((type(c.izquierdo), c.izquierdo.nombre), (Identificador, "autos"))
        self.assertEqual((type(c.derecho), c.derecho.valor), (Entero, 40))
        self.assertEqual([(l.color, l.segundos, l.linea) for l in bloque.luces],
                         [("VERDE", 60, 2), ("AMARILLO", 5, 3), ("ROJO", 30, 4)])

    def test_arbol_en_texto(self):
        self.assertEqual(ast_texto(compilar(EJEMPLO).ast),
                         "PROGRAMA\n"
                         "└── BLOQUE_SI (línea 1)\n"
                         "    ├── CONDICION >\n"
                         "    │   ├── IDENTIFICADOR(autos)\n"
                         "    │   └── ENTERO(40)\n"
                         "    ├── LUZ VERDE 60s (línea 2)\n"
                         "    ├── LUZ AMARILLO 5s (línea 3)\n"
                         "    └── LUZ ROJO 30s (línea 4)\n")

    def test_luces_fuera_de_bloque(self):
        r = compilar("VERDE 10s\nSI autos < 5\nROJO 9s\nFIN\nAMARILLO 3s\n")
        self.assertEqual(r.diagnosticos, [])
        self.assertEqual([type(s) for s in r.ast.sentencias], [Luz, BloqueSi, Luz])

    def test_ultima_linea_sin_salto(self):
        self.assertEqual(codigos("SI autos > 4\nVERDE 1s\nFIN"), [])
        self.assertEqual(codigos("VERDE 1s"), [])

    def test_todos_los_operadores_y_operandos(self):
        for op in (">", "<", ">=", "<=", "==", "!="):
            for izq, der in (("autos", "40"), ("40", "autos"), ("a1", "b2"), ("3", "4")):
                with self.subTest(op=op, izq=izq, der=der):
                    self.assertEqual(codigos(f"SI {izq} {op} {der}\nFIN\n"), [])

    def test_bloque_vacio_y_programa_vacio(self):
        self.assertEqual(codigos("SI autos > 1\nFIN\n"), [])
        r = compilar("# solo comentarios\n\n")
        self.assertEqual((r.diagnosticos, r.ast.sentencias), ([], []))

    def test_comentarios_y_lineas_vacias_entre_sentencias(self):
        fuente = "# regla\n\nSI autos > 40   # demanda\n\n    VERDE 60s\n\n# fin\nFIN\n\n"
        self.assertEqual(codigos(fuente), [])


class ErroresSintacticos(unittest.TestCase):
    def test_tc06_si_sin_fin(self):
        self.assertEqual(codigos("SI autos > 40\n    VERDE 60s\n"), [("TR-E202", 1, 1)])
        self.assertFalse(compilar("SI autos > 40\n").ast.sentencias[0].cerrado)

    def test_tc07_fin_sin_si(self):
        self.assertEqual(codigos("VERDE 10s\nFIN\n"), [("TR-E203", 2, 1)])

    def test_tc08_falta_la_unidad(self):
        (e,) = diags_1_2("VERDE 60\n")
        self.assertEqual((e.codigo, e.fase, e.linea, e.columna), ("TR-E201", "sintáctica", 1, 7))
        self.assertIn("se esperaba una duración", e.mensaje)
        self.assertIn("60s", e.sugerencia)

    def test_e201_dos_instrucciones_en_una_linea(self):
        self.assertEqual(codigos("VERDE 60s ROJO 30s\n"), [("TR-E201", 1, 11)])

    def test_luz_valida_se_conserva_aunque_sobre_algo_en_la_linea(self):
        r = compilar("AMARILLO 5s ROJO 30s\nVERDE 1s\n")
        self.assertEqual([c for c, _, _ in codigos("AMARILLO 5s ROJO 30s\nVERDE 1s\n")], ["TR-E201"])
        self.assertEqual([(l.color, l.segundos) for l in r.ast.sentencias], [("AMARILLO", 5), ("VERDE", 1)])

    def test_e201_condicion_incompleta(self):
        self.assertEqual(codigos("SI autos 40\nFIN\n"), [("TR-E201", 1, 10)])
        self.assertEqual(codigos("SI > 40\nFIN\n"), [("TR-E201", 1, 4)])
        self.assertEqual(codigos("SI autos >\nFIN\n"), [("TR-E201", 1, 11)])

    def test_e201_duracion_en_la_condicion(self):
        (e,) = diags_1_2("SI autos > 30s\nFIN\n")
        self.assertEqual((e.codigo, e.columna), ("TR-E201", 12))

    def test_e201_linea_que_no_empieza_bien(self):
        self.assertEqual(codigos("autos > 40\n"), [("TR-E201", 1, 1)])
        self.assertEqual(codigos("SI autos > 1\n  40\nFIN\n"), [("TR-E201", 2, 3)])

    def test_e204_si_anidado(self):
        fuente = "SI autos > 40\n  SI autos > 80\n    ROJO 5s\n  FIN\n  VERDE 60s\nFIN\n"
        self.assertEqual(codigos(fuente), [("TR-E204", 2, 3)])
        (bloque,) = compilar(fuente).ast.sentencias      # el FIN interno no cierra el externo
        self.assertEqual([l.color for l in bloque.luces], ["VERDE"])

    def test_modo_panico_reporta_varios_errores(self):
        fuente = "VERDE 60\nROJO 5s AMARILLO 2s\nSI autos 3\nFIN\nFIN\n"
        self.assertEqual([c for c, _, _ in codigos(fuente)], ["TR-E201", "TR-E201", "TR-E201", "TR-E203"])

    def test_el_analisis_continua_despues_de_un_error(self):
        r = compilar("VERDE 60\nROJO 5s\n")
        self.assertEqual(len(r.diagnosticos), 1)
        self.assertEqual([(l.color, l.segundos) for l in r.ast.sentencias], [("ROJO", 5)])


class SinErroresEnCascada(unittest.TestCase):
    """Un token ERROR que el parser corrige con la propuesta del léxico da un error sintáctico
    en el mismo lugar (DI-24), pero nunca errores de bloque falsos."""

    def test_error_lexico_sin_propuesta_no_genera_error_sintactico(self):
        self.assertEqual(codigos("SI autos > 40\n    VERDE 1@5s\nFIN\n"), [("TR-E101", 2, 12)])

    def test_duracion_mal_escrita_se_corrige(self):
        self.assertEqual(codigos("SI autos > 40\n    VERDE 60seg\nFIN\n"), [("TR-E102", 2, 11), ("TR-E201", 2, 11)])

    def test_si_mal_escrito_no_genera_fin_sin_si(self):
        self.assertEqual(codigos("Si autos > 40\n    VERDE 60s\nFIN\n"), [("TR-E103", 1, 1), ("TR-E201", 1, 1)])

    def test_fin_mal_escrito_no_genera_si_sin_fin(self):
        self.assertEqual(codigos("SI autos > 40\n    VERDE 60s\nFin\n"), [("TR-E103", 3, 1), ("TR-E201", 3, 1)])

    def test_otra_palabra_mal_escrita_no_oculta_un_fin_sin_si(self):
        fuente = "SI autos > 1\n    Amarillo 5s\nFIN\nROJO 3s\nFIN\n"
        self.assertEqual(codigos(fuente), [("TR-E103", 2, 5), ("TR-E201", 2, 5), ("TR-E203", 5, 1)])

    def test_otra_palabra_mal_escrita_no_oculta_un_si_sin_fin(self):
        fuente = "SI autos > 1\n    AZUL 5s\n"
        self.assertEqual(codigos(fuente), [("TR-E202", 1, 1), ("TR-E103", 2, 5)])

    def test_errores_ordenados_por_posicion(self):
        pos = [(l, c) for _, l, c in codigos("VERDE 6\nROJO 4@\nFIN\n")]
        self.assertEqual(pos, sorted(pos))


# ---------------------------------------------------------------------------
# Analizador predictivo por tabla: traza, árbol de derivación y manejo de errores
# ---------------------------------------------------------------------------
import glob  # noqa: E402
import random  # noqa: E402

from traffic.compiler.derivacion import arbol_texto  # noqa: E402
from traffic.compiler.diagnostics import CATALOGO_SINTACTICO  # noqa: E402
from traffic.compiler.parser import SaltoVirtual, acepta, construir_ast  # noqa: E402

RAIZ = os.path.join(os.path.dirname(__file__), "..")
VALIDOS = sorted(glob.glob(os.path.join(RAIZ, "ejemplos", "validos", "*.trf")))


def analizar_con_parser(fuente):
    lx = Lexer(fuente)
    p = Parser(lx)
    ast = p.programa()
    return lx, p, ast


class TrazaDelAnalizadorPredictivo(unittest.TestCase):
    def test_traza_de_un_programa_minimo(self):
        _, p, _ = analizar_con_parser("VERDE 30s\n")
        self.assertEqual([(" ".join(f[1].split()), f[2], f[3]) for f in p.traza_filas()], [
            ("$ programa", "VERDE tiempo salto $", "M[programa, VERDE] = 1:  programa → saltos sentencias"),
            ("$ sentencias saltos", "VERDE tiempo salto $", "M[saltos, VERDE] = 3:  saltos → ε"),
            ("$ sentencias", "VERDE tiempo salto $", "M[sentencias, VERDE] = 4:  sentencias → sentencia sentencias"),
            ("$ sentencias sentencia", "VERDE tiempo salto $", "M[sentencia, VERDE] = 7:  sentencia → luz"),
            ("$ sentencias luz", "VERDE tiempo salto $", "M[luz, VERDE] = 11:  luz → color tiempo salto"),
            ("$ sentencias salto tiempo color", "VERDE tiempo salto $", "M[color, VERDE] = 12:  color → VERDE"),
            ("$ sentencias salto tiempo VERDE", "VERDE tiempo salto $", "emparejar VERDE"),
            ("$ sentencias salto tiempo", "tiempo salto $", "emparejar tiempo"),
            ("$ sentencias salto", "salto $", "emparejar salto"),
            ("$ sentencias", "$", "M[sentencias, $] = 5:  sentencias → ε"),
            ("$", "$", "aceptar"),
        ])

    def test_los_ejemplos_validos_se_aceptan_sin_recuperaciones(self):
        for ruta in VALIDOS:
            with self.subTest(ejemplo=os.path.basename(ruta)):
                _, p, _ = analizar_con_parser(open(ruta, encoding="utf-8").read())
                self.assertEqual(p.traza[-1].accion, "aceptar")
                self.assertFalse([x for x in p.traza if x.accion.startswith("error")])
                self.assertEqual(p.errores, [])

    def test_la_traza_es_una_derivacion_por_la_izquierda(self):
        """El orden de las expansiones de la traza es el recorrido en preorden del árbol."""
        for ruta in VALIDOS:
            with self.subTest(ejemplo=os.path.basename(ruta)):
                _, p, _ = analizar_con_parser(open(ruta, encoding="utf-8").read())
                de_la_traza = [int(x.accion.split("= ")[1].split(":")[0]) for x in p.traza if x.accion.startswith("M[")]
                preorden = []

                def rec(n):
                    if n.produccion is not None:
                        preorden.append(n.produccion.numero)
                    for h in n.hijos:
                        rec(h)
                rec(p.arbol)
                self.assertEqual(de_la_traza, preorden)


class ArbolDeDerivacion(unittest.TestCase):
    def test_las_hojas_son_los_tokens_del_programa(self):
        for ruta in VALIDOS:
            with self.subTest(ejemplo=os.path.basename(ruta)):
                lx, p, _ = analizar_con_parser(open(ruta, encoding="utf-8").read())
                esperado = [t for t in p.recibidos if t.tipo != "FIN_ARCHIVO"]
                self.assertEqual(p.arbol.frontera(), esperado)
                self.assertTrue(p.arbol.completo)

    def test_el_ast_se_obtiene_del_arbol(self):
        lx, p, ast = analizar_con_parser(EJEMPLO)
        self.assertEqual(ast_texto(construir_ast(p.arbol)), ast_texto(ast))
        self.assertEqual(ast_texto(ast), ast_texto(compilar(EJEMPLO).ast))

    def test_arbol_en_texto(self):
        _, p, _ = analizar_con_parser("SI autos > 4\nFIN\n")
        self.assertEqual(arbol_texto(p.arbol), (
            "programa  [1]\n"
            "├── saltos  [3]\n"
            "│   └── ε\n"
            "└── sentencias  [4]\n"
            "    ├── sentencia  [6]\n"
            "    │   └── bloque_si  [8]\n"
            "    │       ├── SI  (1:1)\n"
            "    │       ├── condicion  [15]\n"
            "    │       │   ├── operando  [22]\n"
            "    │       │   │   └── id 'autos'  (1:4)\n"
            "    │       │   ├── op_rel  [21]\n"
            "    │       │   │   └── >  (1:10)\n"
            "    │       │   └── operando  [23]\n"
            "    │       │       └── entero '4'  (1:12)\n"
            "    │       ├── salto  (1:13)\n"
            "    │       ├── luces  [10]\n"
            "    │       │   └── ε\n"
            "    │       ├── FIN  (2:1)\n"
            "    │       └── salto  (2:4)\n"
            "    └── sentencias  [5]\n"
            "        └── ε\n"))

    def test_salto_virtual_al_final(self):
        """DI-20: si la última línea no termina en salto, el parser agrega uno virtual; no
        aparece en el arreglo de tokens del léxico."""
        lx, p, _ = analizar_con_parser("VERDE 5s")
        self.assertIsInstance(p.recibidos[-2], SaltoVirtual)
        self.assertNotIn("SALTO", [t.tipo for t in lx.tokens])
        self.assertIn("salto  (virtual, fin del archivo)", arbol_texto(p.arbol))

    def test_si_sin_fin_al_final_un_solo_error(self):
        """El SI de la última línea sin salto ya no produce además «se esperaba fin de línea»."""
        self.assertEqual(codigos("SI autos > 40"), [("TR-E202", 1, 1)])

    def test_arbol_parcial_con_errores(self):
        _, p, ast = analizar_con_parser("SI autos > 1\n VERDE 5s\n SI autos < 3\n ROJO 2s\n FIN\n")
        estados = {(n.simbolo, n.estado) for n in _nodos(p.arbol) if n.estado}
        self.assertIn(("luces", "error"), estados)               # producción de error 24
        self.assertIn(("KW_FIN", "falta"), estados)              # el bloque de afuera quedó sin FIN
        (bloque,) = ast.sentencias
        self.assertEqual(([l.color for l in bloque.luces], bloque.cerrado), (["VERDE"], False))


def _nodos(n):
    yield n
    for h in n.hijos:
        yield from _nodos(h)


class ManejoDeErroresSintacticos(unittest.TestCase):
    """Detectar, informar (línea, columna, qué se esperaba), recuperarse y no generar
    errores espurios."""

    def test_formato_del_mensaje(self):
        fuente = "SI autos 40\nFIN\n"
        (d,) = compilar(fuente).diagnosticos
        self.assertEqual(d.formatear(fuente, "obra.trf"), (
            "error: obra.trf:1:10: se esperaba un operador relacional (>, <, >=, <=, ==, !=); se encontró '40' [TR-E201]\n"
            "    SI autos 40\n"
            "             ^~\n"
            "    ¿Quiso decir: SI autos > 40 ?"))

    def test_correccion_en_varias_lineas(self):
        fuente = "VERDE 5s ROJO 3s\n"
        (d,) = compilar(fuente).diagnosticos
        self.assertTrue(d.formatear(fuente, "p.trf").endswith("    ¿Quiso decir?\n        VERDE 5s\n        ROJO 3s"))

    def test_sin_correccion_se_da_la_sugerencia(self):
        fuente = "FIN\n"
        (d,) = compilar(fuente).diagnosticos
        self.assertEqual(d.correccion, "")
        self.assertTrue(d.formatear(fuente, "p.trf").endswith("    sugerencia: " + d.sugerencia))

    def test_catalogo_cada_ejemplo_produce_su_error(self):
        for e in CATALOGO_SINTACTICO:
            with self.subTest(categoria=e.categoria):
                (d,) = compilar(e.ejemplo + "\n").de_fase("sintáctica")
                self.assertEqual((d.codigo, d.categoria), (e.codigo, e.categoria))
                if e.codigo == "TR-E201":
                    self.assertEqual("\n".join(l.strip() for l in d.correccion.split("\n")), e.sugerencia)
                    self.assertTrue(d.estado.startswith(e.detecta.split("[")[0]) or "recuperación por frase" in d.estado)

    def test_correcciones(self):
        casos = {
            "SI autos > 40\n    VERDE 60\nFIN\n": "    VERDE 60s",
            "SI autos > 40s\nFIN\n": "SI autos > 40",
            "verde 5s\n": "VERDE 5s",
            "autos > 4\n": "SI autos > 4",
            "SI autos >\nFIN\n": "SI autos > <n>",
            "VERDE\n": "VERDE <n>s",
            "VERDE 5s 3s\n": "VERDE 5s",
            "SI autos > 4 x\nFIN\n": "SI autos > 4",
        }
        for fuente, esperado in casos.items():
            with self.subTest(fuente=fuente):
                (d,) = compilar(fuente).diagnosticos
                self.assertEqual(d.correccion, esperado)

    def test_cada_correccion_arregla_su_linea(self):
        """Recuperación por frase: la línea corregida ya no tiene errores (se comprueba
        recompilando el programa con la línea reemplazada)."""
        rnd = random.Random(5)
        lineas = ["SI autos > 40", "VERDE 60s", "AMARILLO 5s", "ROJO 30s", "FIN"]
        extra = ["SI", "FIN", "VERDE", "autos", "40", "5s", ">", "==", "x", "verde"]
        probadas = 0
        for _ in range(400):
            prog = []
            for _ in range(rnd.randint(1, 6)):
                l = rnd.choice(lineas).split()
                i = rnd.randrange(len(l) + 1)
                accion = rnd.choice(("borrar", "insertar", "cambiar"))
                if accion == "borrar" and len(l) > 1:
                    del l[min(i, len(l) - 1)]
                elif accion == "insertar":
                    l.insert(i, rnd.choice(extra))
                else:
                    l[min(i, len(l) - 1)] = rnd.choice(extra)
                prog.append(" ".join(l))
            fuente = "\n".join(prog) + "\n"
            for d in compilar(fuente).diagnosticos:
                if d.correccion and "\n" not in d.correccion:
                    nuevas = fuente.split("\n")
                    nuevas[d.linea - 1] = d.correccion.replace("<n>", "10")     # <n>: un número cualquiera
                    otra = compilar("\n".join(nuevas))
                    with self.subTest(fuente=fuente, linea=d.linea):
                        self.assertFalse([x for x in otra.diagnosticos
                                          if x.linea == d.linea and x.fase == "sintáctica" and x.codigo == "TR-E201"])
                    probadas += 1
        self.assertGreater(probadas, 100)

    def test_un_error_por_linea(self):
        self.assertEqual(codigos("SI 40 40 40 40\nFIN\n"), [("TR-E201", 1, 7)])

    def test_tokens_error_no_se_reportan_otra_vez(self):
        _, p, _ = analizar_con_parser("VERDE @ 5s\nROJO 3s\n")
        self.assertEqual(p.errores, [])
        self.assertEqual([t.lexema for t in p.errores_lexicos_vistos], ["@"])
        self.assertIn("error léxico ya reportado", " ".join(x.accion for x in p.traza))

    def test_acepta_comprueba_prefijos_con_la_matriz(self):
        inicio = ("$", "programa")
        self.assertTrue(acepta(inicio, ["KW_SI", "ID", "OP_MAYOR", "ENTERO", "SALTO"]))
        self.assertFalse(acepta(inicio, ["KW_SI", "ID", "ENTERO"]))
        self.assertFalse(acepta(inicio, ["KW_FIN"]))
        self.assertFalse(acepta(inicio, ["KW_SI", "ID", "OP_MAYOR", "ENTERO", "SALTO", "KW_SI"]))  # error 24*


class PalabrasMalEscritas(unittest.TestCase):
    """DI-24: un token ERROR con propuesta del léxico se corrige en el sintáctico
    (recuperación por frase), que lo reporta y sigue analizando la línea completa."""

    def test_propuestas_del_lexico(self):
        from traffic.compiler.lexer import propuesta_identificador, propuesta_numero, propuesta_palabra
        self.assertEqual(propuesta_palabra("Verde"), (("KW_VERDE", "VERDE"),))
        self.assertEqual(propuesta_palabra("VERDDE"), (("KW_VERDE", "VERDE"),))      # una letra de más
        self.assertEqual(propuesta_palabra("VEDRE"), (("KW_VERDE", "VERDE"),))       # dos letras cambiadas de lugar
        self.assertEqual(propuesta_palabra("AMARIYO"), (("KW_AMARILLO", "AMARILLO"),))
        self.assertEqual(propuesta_palabra("SIautos"), (("KW_SI", "SI"), ("ID", "autos")))
        self.assertEqual(propuesta_palabra("VERDE60s"), (("KW_VERDE", "VERDE"), ("TIEMPO", "60s")))
        self.assertEqual(propuesta_palabra("Hola"), ())
        self.assertEqual(propuesta_palabra("SE"), ())                                 # SI solo por mayúsculas
        self.assertEqual(propuesta_numero("60seg"), (("TIEMPO", "60s"),))
        self.assertEqual(propuesta_numero("3.14"), ())
        self.assertEqual(propuesta_identificador("mi-var"), (("ID", "mi_var"),))
        self.assertEqual(propuesta_identificador("año"), (("ID", "ano"),))

    def test_se_reporta_y_se_sigue_analizando_la_linea(self):
        """Antes la línea se descartaba y no se veía que a VERDE 60 le falta la s."""
        r = compilar("VERDDE 60\n")
        self.assertEqual([(d.fase, d.codigo, d.columna) for d in r.diagnosticos],
                         [("léxica", "TR-E103", 1), ("sintáctica", "TR-E201", 1), ("sintáctica", "TR-E201", 8)])
        self.assertEqual(r.diagnosticos[1].categoria, "Palabra reservada mal escrita")
        self.assertEqual(r.diagnosticos[1].correccion, "VERDE 60s")             # la línea completa arreglada
        self.assertIn("que no es una palabra reservada", r.diagnosticos[1].mensaje)

    def test_si_mal_escrito_conserva_el_bloque_y_encuentra_mas_errores(self):
        r = compilar("Si autos 40\n    VERDE 5s\nFIN\n")
        self.assertEqual([(d.codigo, d.columna) for d in r.de_fase("sintáctica")], [("TR-E201", 1), ("TR-E201", 10)])
        (bloque,) = r.ast.sentencias
        self.assertEqual((type(bloque).__name__, [l.color for l in bloque.luces], bloque.cerrado),
                         ("BloqueSi", ["VERDE"], True))

    def test_fin_mal_escrito_cierra_el_bloque(self):
        r = compilar("SI autos > 40\n    VERDE 5s\nFiN\nROJO 3s\n")
        bloque, luz = r.ast.sentencias
        self.assertEqual(([l.color for l in bloque.luces], bloque.cerrado, luz.color), (["VERDE"], True, "ROJO"))

    def test_palabra_pegada_se_separa(self):
        r = compilar("SIautos > 4\nFIN\n")
        self.assertEqual(r.de_fase("sintáctica")[0].correccion, "SI autos > 4")
        self.assertEqual(r.ast.sentencias[0].condicion.izquierdo.nombre, "autos")

    def test_operador_mal_escrito(self):
        (d,) = compilar("SI autos = 40\nFIN\n").de_fase("sintáctica")
        self.assertEqual((d.categoria, d.correccion), ("Operador mal escrito", "SI autos == 40"))

    def test_sin_propuesta_que_encaje_no_se_reporta_otra_vez(self):
        self.assertEqual(codigos("SI autos => 40\nFIN\n"), [("TR-E101", 1, 10)])   # == seguido de > no encaja
        self.assertEqual(codigos("Hola 5s\n"), [("TR-E103", 1, 1)])                  # nada parecido

    def test_identificador_largo_se_analiza_sin_otro_error(self):
        """El texto no cambia: el token sí es un identificador y el problema es solo léxico."""
        nombre = "a" * 40
        self.assertEqual(codigos(f"SI {nombre} 40\nFIN\n"), [("TR-E104", 1, 4), ("TR-E201", 1, 45)])

    def test_los_corregidos_no_estan_en_el_arreglo_del_lexico(self):
        lx, p, _ = analizar_con_parser("Verde 60s\n")
        self.assertEqual([t.tipo for t in lx.tokens], ["ERROR", "TIEMPO", "SALTO", "FIN_ARCHIVO"])
        self.assertEqual(p.traza[0].accion,
                         "error TR-E201 (léxico TR-E103 'Verde'): recuperación por frase, se analiza como VERDE")
        self.assertIn("⚠ corregido de 'Verde'", arbol_texto(p.arbol))


if __name__ == "__main__":
    unittest.main()
