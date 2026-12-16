"""
TRAFFIC — interfaz de línea de comandos (Documentación técnica, sección 9.1).

    python -m traffic inspeccionar obra.trf --fase tokens [--recorrido]   # arreglo de tokens
    python -m traffic inspeccionar obra.trf --fase simbolos      # tabla de símbolos (lexemas)
    python -m traffic inspeccionar obra.trf --fase traza         # pila del analizador predictivo
    python -m traffic inspeccionar obra.trf --fase derivacion    # árbol de derivación [--formato dot]
    python -m traffic inspeccionar obra.trf --fase ast
    python -m traffic inspeccionar obra.trf --fase ast-anotado
    python -m traffic inspeccionar obra.trf --fase declaraciones # tabla de declaraciones (semántica)
    python -m traffic inspeccionar obra.trf --fase errores
    python -m traffic inspeccionar obra.trf --fase ast --formato json
    python -m traffic tabla-tokens [--formato markdown]   # tabla de tokens de referencia
    python -m traffic patrones [--formato markdown]       # símbolos de los patrones y alfabeto
    python -m traffic gramatica [--formato markdown]      # gramática, FIRST/FOLLOW y matriz predictiva
    python -m traffic automata [--formato dot]
    python -m traffic obra.trf                       # atajo: todas las fases implementadas

Códigos de salida: 0 correcto (puede haber advertencias); 1 errores de compilación;
2 error de uso o de archivos (TR-E001) o función todavía no implementada.
"""

import argparse
import json
import sys

from .ast_nodes import ast_dict, ast_texto
from .derivacion import arbol_dict, arbol_dot, arbol_texto
from .diagnostics import Diagnostico
from .gramatica import gramatica_texto, matriz_markdown, primeros_siguientes_markdown, producciones_markdown
from .lexer import ACEPTACION, ALFABETO, DELTA, NOMBRES_CLASE, TABLA_TOKENS, alfabeto_markdown, automata_dot, tabla_tokens_markdown
from .tokens import SIMBOLOS_PATRON, simbolos_patron_markdown
from .pipeline import compilar

COMANDOS = ("inspeccionar", "tabla-tokens", "patrones", "gramatica", "automata", "compilar", "simular")
FASES_LISTAS = ("tokens", "simbolos", "traza", "derivacion", "ast", "ast-anotado", "declaraciones", "errores")
FASES_TODO = ("tokens", "simbolos", "ast", "ast-anotado", "declaraciones")   # «todo»: sin traza ni derivación
FASES_PENDIENTES = {"ir": "H5", "ir-optimizada": "H5", "optimizacion": "H5", "codigo": "H5"}


# ---------------------------------------------------------------------------
# Presentación
# ---------------------------------------------------------------------------
def ver_lexema(t) -> str:
    if t.tipo == "SALTO":
        return "fin de línea"
    if t.tipo == "FIN_ARCHIVO":
        return "—"
    return t.lexema


def ver_recorrido(rec) -> str:
    """q0 → q2 → q2 → q3; las rachas largas se abrevian: q0 → q1 ×8."""
    if not rec:
        return "fin de la entrada"
    partes, i = [], 0
    while i < len(rec):
        j = i
        while j < len(rec) and rec[j] == rec[i]:
            j += 1
        racha = j - i
        if racha > 3:
            partes.append(f"q{rec[i]} ×{racha}")
        else:
            partes.extend(f"q{rec[i]}" for _ in range(racha))
        i = j
    return " → ".join(partes)


def ver_valor(t) -> str:
    """Atributo valor del token: el número de ENTERO y TIEMPO, el texto de CADENA, el
    operador de los OP_*; vacío en los demás."""
    if t.valor is None or t.tipo in ("ERROR", "SALTO", "FIN_ARCHIVO"):
        return ""
    return repr(t.valor) if t.tipo == "CADENA" else str(t.valor)


def ver_error(t) -> str:
    """Atributo error del token: código y categoría; vacío si el token es válido."""
    return f"{t.error.codigo} {t.error.categoria}" if t.error is not None else ""


def texto_tokens(tokens, archivo, recorrido=False) -> str:
    """Arreglo de tokens: lo que el analizador léxico entrega al sintáctico, en orden, con
    los atributos de cada token (tipo, código, lexema, línea, columna, valor y error)."""
    out = [f"Arreglo de tokens de {archivo} ({len(tokens)} tokens)", ""]
    ancho_error = max([len("Error")] + [len(ver_error(t)) for t in tokens])
    enc = (f"{'#':>3}  {'Tipo':<12} {'Código':<7} {'Lexema':<14} {'Línea':<6} {'Columna':<8} "
           f"{'Valor':<14} {'Error':<{ancho_error}}")
    if recorrido:
        enc += "  Recorrido del autómata"
    enc = enc.rstrip()
    out += [enc, "-" * len(enc)]
    for n, t in enumerate(tokens, 1):
        fila = (f"{n:>3}  {t.tipo:<12} {t.codigo:<7} {_corto(ver_lexema(t)):<14} {t.linea:<6} "
                f"{t.columna:<8} {_corto(ver_valor(t)):<14} {ver_error(t):<{ancho_error}}")
        if recorrido:
            fila += "  " + ver_recorrido(t.recorrido)
        out.append(fila.rstrip())
    out += ["", "Secuencia de tokens para el analizador sintáctico:"]
    linea = []
    for t in tokens:
        linea.append(t.tipo)
        if t.tipo in ("SALTO", "FIN_ARCHIVO"):
            out.append("  " + " ".join(linea))
            linea = []
    return "\n".join(out) + "\n"


def _corto(texto: str, ancho: int = 14) -> str:
    una = texto.replace("\r\n", "⏎").replace("\n", "⏎").replace("\r", "⏎")
    return una if len(una) <= ancho else una[:ancho - 1] + "…"


def texto_tabla_simbolos(tabla, archivo) -> str:
    return (f"Tabla de símbolos de {archivo} ({len(tabla)} lexemas, "
            f"{len(tabla.errores())} con error)\n\n" + tabla.texto())


def texto_diagnosticos(resultado, archivo, recorrido=False) -> str:
    diags = resultado.diagnosticos
    if not diags:
        return "Sin errores ni advertencias.\n"
    por_fase = {}
    for d in diags:
        por_fase[d.fase] = por_fase.get(d.fase, 0) + 1
    resumen = ", ".join(f"fase {f}: {n}" for f, n in por_fase.items())
    ne, na = len(resultado.errores), len(resultado.advertencias)
    out = [f"Diagnósticos: {ne} error{'es' if ne != 1 else ''} y "
           f"{na} advertencia{'s' if na != 1 else ''} ({resumen})"]
    for d in diags:
        out += ["", d.formatear(resultado.fuente, archivo)]
        if recorrido and d.recorrido:
            out.append(f" detectado en: {d.estado}  ({ver_recorrido(d.recorrido)})")
    if not resultado.semantica_ejecutada:
        out += ["", "El análisis semántico no se ejecutó: primero corrija los errores léxicos y sintácticos."]
    return "\n".join(out) + "\n"


def tabla_delta() -> str:
    out = ["δ      " + "".join(f"{c:>6}" for c in NOMBRES_CLASE)]
    for q, fila in enumerate(DELTA):
        nombre = ("→" if q == 0 else " ") + f"q{q}" + ("*" if q in ACEPTACION else "")
        out.append(f"{nombre:<7}" + "".join(f"{('q' + str(d)) if d is not None else '—':>6}" for d in fila))
    out += ["", "* estado de aceptación   — sin transición"]
    return "\n".join(out) + "\n"


def tabla_tokens_texto() -> str:
    """Tabla de tokens de referencia (estática): Prioridad | Token | Patrón | Acción."""
    filas = [("Prioridad", "Token", "Patrón (Expresión Regular)", "Acción")]
    filas += [(str(r.prioridad), r.token, r.patron, r.accion_texto) for r in TABLA_TOKENS]
    anchos = [max(len(f[i]) for f in filas) for i in range(3)]
    out = []
    for n, f in enumerate(filas):
        out.append("  ".join(f[i].ljust(anchos[i]) for i in range(3)) + "  " + f[3])
        if n == 0:
            out.append("-" * (sum(anchos) + 6 + max(len(x[3]) for x in filas)))
    return "\n".join(out) + "\n"


def _json_token(t):
    return t.como_dict()


def _json_diag(d):
    datos = {"codigo": d.codigo, "fase": d.fase, "mensaje": d.mensaje, "lexema": d.lexema,
             "linea": d.linea, "columna": d.columna, "sugerencia": d.sugerencia}
    if d.categoria:
        datos["categoria"] = d.categoria
    if d.correccion:
        datos["correccion"] = d.correccion
    return datos


def texto_traza(filas, archivo) -> str:
    """Traza del analizador predictivo: un renglón por acción."""
    ancho_pila = min(max([len("Pila")] + [len(f[1]) for f in filas]), 48)
    ancho_entrada = min(max([len("Entrada")] + [len(f[2]) for f in filas]), 44)
    out = [f"Traza del analizador sintáctico predictivo de {archivo} ({len(filas)} pasos)", "",
           f"{'Paso':>4}  {'Pila':<{ancho_pila}}  {'Entrada':<{ancho_entrada}}  Acción"]
    out.append("-" * (len(out[-1]) + 30))
    for n, pila, entrada, accion, _token in filas:
        if len(pila) > ancho_pila:
            pila = "…" + pila[-(ancho_pila - 1):]
        if len(entrada) > ancho_entrada:
            entrada = entrada[:ancho_entrada - 1] + "…"
        out.append(f"{n:>4}  {pila:<{ancho_pila}}  {entrada:<{ancho_entrada}}  {accion}")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Lectura del archivo (TR-E001)
# ---------------------------------------------------------------------------
def leer(ruta):
    """Devuelve (texto, None) o (None, diagnóstico TR-E001)."""
    def e001(mensaje, sugerencia):
        return None, Diagnostico("TR-E001", mensaje, "", 1, 1, sugerencia, "lectura", (), "lectura")

    if not ruta.lower().endswith(".trf"):
        return e001(f"{ruta}: la extensión debe ser .trf", "guarde el programa con extensión .trf")
    try:
        with open(ruta, encoding="utf-8", newline="") as f:
            return f.read(), None
    except UnicodeDecodeError:
        return e001(f"{ruta} no está en UTF-8", "guárdelo como UTF-8 e intente de nuevo")
    except OSError as e:
        return e001(f"no se pudo leer {ruta}: {e.strerror}", "revise la ruta del archivo")


def _reportar_e001(d) -> int:
    print(f"error {d.codigo} [fase {d.fase}]: {d.mensaje}\n sugerencia: {d.sugerencia}", file=sys.stderr)
    return 2


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------
def cmd_inspeccionar(args) -> int:
    if args.fase in FASES_PENDIENTES:
        print(f"traffic: la fase '{args.fase}' se implementa en el hito {FASES_PENDIENTES[args.fase]} "
              f"(ver docs/ESTADO_PROYECTO.md)", file=sys.stderr)
        return 2
    fuente, error = leer(args.archivo)
    if error:
        return _reportar_e001(error)
    if args.formato == "dot" and args.fase != "derivacion":
        print("traffic: --formato dot solo sirve con --fase derivacion", file=sys.stderr)
        return 2
    r = compilar(fuente)
    fases = FASES_TODO if args.fase == "todo" else (args.fase,)
    if args.formato == "dot":
        print(arbol_dot(r.derivacion), end="")
        return 1 if r.errores else 0

    if args.formato == "json":
        datos = {"archivo": args.archivo}
        if "tokens" in fases:
            datos["tokens"] = [_json_token(t) for t in r.tokens]
        if "simbolos" in fases:
            datos["tabla_simbolos"] = r.tabla_simbolos.como_lista()
        if "traza" in fases:
            datos["traza"] = [{"paso": n, "pila": p, "entrada": e, "accion": a} for n, p, e, a, _ in r.traza]
        if "derivacion" in fases:
            datos["derivacion"] = arbol_dict(r.derivacion)
        if "ast" in fases:
            datos["ast"] = ast_dict(r.ast)
        if "ast-anotado" in fases:
            datos["ast_anotado"] = ast_dict(r.ast, r.anotacion) if r.semantica_ejecutada else None
        if "declaraciones" in fases:
            datos["declaraciones"] = r.declaraciones.como_lista() if r.semantica_ejecutada else None
        datos["diagnosticos"] = [_json_diag(d) for d in r.diagnosticos]
        print(json.dumps(datos, ensure_ascii=False, indent=2))
    else:
        if "tokens" in fases:
            print(texto_tokens(r.tokens, args.archivo, args.recorrido))
        if "simbolos" in fases:
            print(texto_tabla_simbolos(r.tabla_simbolos, args.archivo))
        if "traza" in fases:
            print(texto_traza(r.traza, args.archivo))
        if "derivacion" in fases:
            print("Árbol de derivación (entre corchetes, la producción aplicada):\n")
            print(arbol_texto(r.derivacion))
        if "ast" in fases:
            print("Árbol de sintaxis abstracta:\n")
            print(ast_texto(r.ast))
        if "ast-anotado" in fases and r.semantica_ejecutada:
            print("Árbol de sintaxis abstracta anotado (análisis semántico):\n")
            print(ast_texto(r.ast, r.anotacion))
        if "declaraciones" in fases and r.semantica_ejecutada:
            print("Tabla de declaraciones (análisis semántico):\n")
            print(r.declaraciones.texto())
        print(texto_diagnosticos(r, args.archivo, args.recorrido), end="")
    return 1 if r.errores else 0


def cmd_tabla_tokens(args) -> int:
    print(tabla_tokens_markdown() if args.formato == "markdown" else tabla_tokens_texto(), end="")
    return 0


def patrones_texto() -> str:
    """Símbolos de los patrones y alfabeto del autómata, en texto plano."""
    out = ["Símbolos de los patrones (columna «Patrón (Expresión Regular)» de la tabla de tokens)", ""]
    ancho = max(len(x.simbolo) for x in SIMBOLOS_PATRON)
    ancho_ej = max(len(x.ejemplo) for x in SIMBOLOS_PATRON)
    out.append(f"{'Símbolo':<{ancho}}  {'Ejemplo en la tabla':<{ancho_ej}}  {'Token':<19}  Significado")
    out.append("-" * (ancho + ancho_ej + 40))
    for x in SIMBOLOS_PATRON:
        out.append(f"{x.simbolo:<{ancho}}  {x.ejemplo:<{ancho_ej}}  {x.token:<19}  {x.significado}")
    out += ["", "Alfabeto del autómata (19 clases de caracteres: las columnas de la tabla δ)", ""]
    ancho_c = max(len(c[1]) for c in ALFABETO)
    out.append(f"{'Clase':<6} {'Caracteres':<{ancho_c}}  Para qué sirve")
    out.append("-" * (ancho_c + 50))
    for nombre, caracteres, uso, _ in ALFABETO:
        out.append(f"{nombre:<6} {caracteres:<{ancho_c}}  {uso}")
    return "\n".join(out) + "\n"


def cmd_patrones(args) -> int:
    if args.formato == "markdown":
        print("## Símbolos de los patrones\n\n" + simbolos_patron_markdown()
              + "\n## Alfabeto del autómata\n\n" + alfabeto_markdown(), end="")
    else:
        print(patrones_texto(), end="")
    return 0


def cmd_gramatica(args) -> int:
    if args.formato == "markdown":
        print("## Producciones\n\n" + producciones_markdown() + "\n## FIRST y FOLLOW\n\n"
              + primeros_siguientes_markdown() + "\n## Matriz predictiva\n\n" + matriz_markdown(), end="")
    else:
        print(gramatica_texto(), end="")
    return 0


def cmd_automata(args) -> int:
    print(automata_dot() if args.formato == "dot" else tabla_delta(), end="")
    return 0


def cmd_pendiente(hito):
    def ejecutar(args) -> int:
        print(f"traffic: el comando '{args.comando}' se implementa en el hito {hito} "
              f"(ver docs/ESTADO_PROYECTO.md)", file=sys.stderr)
        return 2
    return ejecutar


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="traffic", description="Compilador de TRAFFIC")
    sub = p.add_subparsers(dest="comando", required=True)

    i = sub.add_parser("inspeccionar", help="muestra el resultado de una fase")
    i.add_argument("archivo", help="programa TRAFFIC (.trf)")
    i.add_argument("--fase", choices=FASES_LISTAS + tuple(FASES_PENDIENTES) + ("todo",), default="todo")
    i.add_argument("--formato", choices=("texto", "json", "dot"), default="texto",
                   help="dot: árbol de derivación para Graphviz (solo con --fase derivacion)")
    i.add_argument("--recorrido", action="store_true", help="muestra los estados que visitó el AFD")
    i.set_defaults(func=cmd_inspeccionar)

    t = sub.add_parser("tabla-tokens", help="imprime la tabla de tokens de referencia")
    t.add_argument("--formato", choices=("texto", "markdown"), default="texto")
    t.set_defaults(func=cmd_tabla_tokens)

    pt = sub.add_parser("patrones", help="imprime los símbolos de los patrones y el alfabeto del autómata")
    pt.add_argument("--formato", choices=("texto", "markdown"), default="texto")
    pt.set_defaults(func=cmd_patrones)

    g = sub.add_parser("gramatica", help="imprime la gramática, FIRST/FOLLOW y la matriz predictiva")
    g.add_argument("--formato", choices=("texto", "markdown"), default="texto")
    g.set_defaults(func=cmd_gramatica)

    a = sub.add_parser("automata", help="imprime el AFD del analizador léxico")
    a.add_argument("--formato", choices=("tabla", "dot"), default="tabla",
                   help="dot: para dibujarlo con Graphviz (dot -Tpng)")
    a.set_defaults(func=cmd_automata)

    c = sub.add_parser("compilar", help="[pendiente, H5] genera el programa destino")
    c.add_argument("archivo")
    c.add_argument("--salida", default="build/")
    c.add_argument("--destino", choices=("python", "c"), default="python")
    c.add_argument("--trazas", action="store_true")
    c.add_argument("--sin-optimizar", action="store_true")
    c.set_defaults(func=cmd_pendiente("H5"))

    s = sub.add_parser("simular", help="[pendiente, H6] ejecuta el programa sobre un escenario")
    s.add_argument("programa")
    s.add_argument("--escenario", required=True)
    s.add_argument("--salida")
    s.set_defaults(func=cmd_pendiente("H6"))
    return p


def main(argv=None) -> int:
    if argv is None:                                # uso real desde la terminal
        for flujo in (sys.stdout, sys.stderr):      # acentos, flechas y ∞ en la consola de Windows
            if hasattr(flujo, "reconfigure"):
                flujo.reconfigure(encoding="utf-8")
    argv = list(sys.argv[1:] if argv is None else argv)
    # Atajo: «traffic obra.trf» equivale a «traffic inspeccionar obra.trf»
    if argv and argv[0] not in COMANDOS and not argv[0].startswith("-"):
        argv.insert(0, "inspeccionar")
    args = construir_parser().parse_args(argv)
    return args.func(args)
