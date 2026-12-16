"""
TRAFFIC — Gramática LL(1), conjuntos FIRST y FOLLOW y matriz predictiva (hito H3).

La gramática de la Documentación técnica (sección 6.6) está escrita en EBNF. Para el
analizador predictivo por tabla se reescribe en BNF, con producciones numeradas y sin
repeticiones `{ }` ni opciones `[ ]`: cada repetición se vuelve una lista con recursión
por la derecha (`sentencias`, `luces`) y cada opción una producción ε (`saltos`).

El lenguaje aceptado es el mismo. La única diferencia es el fin de la última línea: en la
EBNF, `fin_de_linea` podía faltar antes del fin de archivo; aquí toda instrucción termina
con SALTO, y el analizador agrega un SALTO virtual antes del fin de archivo cuando la
última línea no lo tiene (DI-20). Así no hace falta una producción ε que, al calcular la
matriz, permitiría dos instrucciones en la misma línea.

Todo lo demás se calcula con los algoritmos del curso:

    primeros(α)   FIRST de una cadena de símbolos
    PRIMEROS      FIRST de cada no terminal       (punto fijo)
    SIGUIENTES    FOLLOW de cada no terminal      (punto fijo)
    MATRIZ        M[A, a] = número de producción  (construcción de la tabla LL(1))

Si la gramática no fuera LL(1), dos producciones caerían en la misma celda; `CONFLICTOS`
las registra y una prueba verifica que esté vacío.
"""

from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Tuple

EPSILON = "ε"
FIN = "$"                       # fin de la entrada: el token FIN_ARCHIVO
INICIAL = "programa"


@dataclass(frozen=True)
class Produccion:
    numero: int
    izquierda: str
    derecha: Tuple[str, ...]          # vacía = ε
    error: Optional[str] = None       # código del error si es una producción de error

    def texto(self) -> str:
        """Producción con los terminales escritos como símbolos (SI, id, salto…)."""
        derecha = " ".join(SIMBOLO.get(s, s) for s in self.derecha)
        return f"{self.izquierda} → {derecha or EPSILON}"


_P = Produccion
PRODUCCIONES: Tuple[Produccion, ...] = (
    _P(1, "programa", ("saltos", "sentencias")),
    _P(2, "saltos", ("SALTO",)),
    _P(3, "saltos", ()),
    _P(4, "sentencias", ("sentencia", "sentencias")),
    _P(5, "sentencias", ()),
    _P(6, "sentencia", ("bloque_si",)),
    _P(7, "sentencia", ("luz",)),
    _P(8, "bloque_si", ("KW_SI", "condicion", "SALTO", "luces", "KW_FIN", "SALTO")),
    _P(9, "luces", ("luz", "luces")),
    _P(10, "luces", ()),
    _P(11, "luz", ("color", "TIEMPO", "SALTO")),
    _P(12, "color", ("KW_VERDE",)),
    _P(13, "color", ("KW_AMARILLO",)),
    _P(14, "color", ("KW_ROJO",)),
    _P(15, "condicion", ("operando", "op_rel", "operando")),
    _P(16, "op_rel", ("OP_IGUAL",)),
    _P(17, "op_rel", ("OP_DISTINTO",)),
    _P(18, "op_rel", ("OP_MENOR_EQ",)),
    _P(19, "op_rel", ("OP_MAYOR_EQ",)),
    _P(20, "op_rel", ("OP_MENOR",)),
    _P(21, "op_rel", ("OP_MAYOR",)),
    _P(22, "operando", ("ID",)),
    _P(23, "operando", ("ENTERO",)),
)

# Producción de error (estrategia 3 del manejo de errores): no es parte del lenguaje, no
# entra en FIRST/FOLLOW y solo ocupa una celda vacía de la matriz. Un SI dentro de un
# bloque se analiza completo, para que su FIN no cierre el bloque de afuera, y se reporta
# TR-E204; el árbol sintáctico lo descarta.
PRODUCCION_ERROR_SI_ANIDADO = _P(24, "luces", ("bloque_si", "luces"), error="TR-E204")

NO_TERMINALES: Tuple[str, ...] = tuple(dict.fromkeys(p.izquierda for p in PRODUCCIONES))
TERMINALES: Tuple[str, ...] = (
    "KW_SI", "KW_FIN", "KW_VERDE", "KW_AMARILLO", "KW_ROJO", "ID", "ENTERO", "TIEMPO",
    "OP_IGUAL", "OP_DISTINTO", "OP_MENOR_EQ", "OP_MAYOR_EQ", "OP_MENOR", "OP_MAYOR", "SALTO", FIN,
)

# Cómo se escribe cada terminal en el encabezado de la matriz (el símbolo, no el nombre)
SIMBOLO: Dict[str, str] = {
    "KW_SI": "SI", "KW_FIN": "FIN", "KW_VERDE": "VERDE", "KW_AMARILLO": "AMARILLO", "KW_ROJO": "ROJO",
    "ID": "id", "ENTERO": "entero", "TIEMPO": "tiempo", "OP_IGUAL": "==", "OP_DISTINTO": "!=",
    "OP_MENOR_EQ": "<=", "OP_MAYOR_EQ": ">=", "OP_MENOR": "<", "OP_MAYOR": ">", "SALTO": "salto", FIN: "$",
}


def es_terminal(simbolo: str) -> bool:
    return simbolo in TERMINALES


def terminal_de(tipo_token: str) -> str:
    """Columna de la matriz que corresponde a un tipo de token (FIN_ARCHIVO es $)."""
    return FIN if tipo_token == "FIN_ARCHIVO" else tipo_token


# ---------------------------------------------------------------------------
# FIRST y FOLLOW
# ---------------------------------------------------------------------------
def _calcular_primeros() -> Dict[str, FrozenSet[str]]:
    """FIRST de cada no terminal por punto fijo: se repite hasta que ningún conjunto crece.

    Para A → X1 X2 … Xn se agrega FIRST(X1) − {ε}; si X1 puede derivar ε, también
    FIRST(X2) − {ε}, y así sucesivamente; si todos derivan ε, se agrega ε."""
    primeros = {a: set() for a in NO_TERMINALES}
    cambio = True
    while cambio:
        cambio = False
        for p in PRODUCCIONES:
            antes = len(primeros[p.izquierda])
            primeros[p.izquierda] |= _primeros_de(p.derecha, primeros)
            cambio |= len(primeros[p.izquierda]) != antes
    return {a: frozenset(s) for a, s in primeros.items()}


def _primeros_de(simbolos, primeros) -> set:
    resultado = set()
    for x in simbolos:
        if es_terminal(x):
            resultado.add(x)
            return resultado
        resultado |= primeros[x] - {EPSILON}
        if EPSILON not in primeros[x]:
            return resultado
    resultado.add(EPSILON)            # todos los símbolos derivan ε (o la cadena es vacía)
    return resultado


PRIMEROS: Dict[str, FrozenSet[str]] = _calcular_primeros()


def primeros(simbolos) -> FrozenSet[str]:
    """FIRST de una cadena de símbolos (terminales y no terminales)."""
    return frozenset(_primeros_de(tuple(simbolos), PRIMEROS))


def _calcular_siguientes() -> Dict[str, FrozenSet[str]]:
    """FOLLOW de cada no terminal por punto fijo.

    1. $ ∈ FOLLOW(símbolo inicial).
    2. Si A → α B β: FIRST(β) − {ε} ⊆ FOLLOW(B).
    3. Si A → α B β y β deriva ε (o β es vacía): FOLLOW(A) ⊆ FOLLOW(B)."""
    siguientes = {a: set() for a in NO_TERMINALES}
    siguientes[INICIAL].add(FIN)
    cambio = True
    while cambio:
        cambio = False
        for p in PRODUCCIONES:
            for i, b in enumerate(p.derecha):
                if es_terminal(b):
                    continue
                antes = len(siguientes[b])
                resto = primeros(p.derecha[i + 1:])
                siguientes[b] |= resto - {EPSILON}
                if EPSILON in resto:
                    siguientes[b] |= siguientes[p.izquierda]
                cambio |= len(siguientes[b]) != antes
    return {a: frozenset(s) for a, s in siguientes.items()}


SIGUIENTES: Dict[str, FrozenSet[str]] = _calcular_siguientes()


# ---------------------------------------------------------------------------
# Matriz predictiva M[A, a]
# ---------------------------------------------------------------------------
def _construir_matriz():
    """Para cada producción A → α:
         - M[A, a] = A → α para cada terminal a de FIRST(α);
         - si ε ∈ FIRST(α), M[A, b] = A → α para cada b de FOLLOW(A).
    Una celda con dos producciones es un conflicto: la gramática no sería LL(1)."""
    matriz: Dict[Tuple[str, str], Produccion] = {}
    conflictos: List[Tuple[str, str, int, int]] = []
    for p in PRODUCCIONES:
        f = primeros(p.derecha)
        destino = (f - {EPSILON}) | (SIGUIENTES[p.izquierda] if EPSILON in f else frozenset())
        for a in sorted(destino, key=TERMINALES.index):
            if (p.izquierda, a) in matriz:
                conflictos.append((p.izquierda, a, matriz[p.izquierda, a].numero, p.numero))
            else:
                matriz[p.izquierda, a] = p
    return matriz, conflictos


MATRIZ, CONFLICTOS = _construir_matriz()

# Celdas vacías con un error específico (las demás vacías son TR-E201). La celda del SI
# anidado tiene la producción de error; las otras dos detienen la regla y se recuperan.
ERRORES_DE_CELDA: Dict[Tuple[str, str], str] = {
    ("programa", "KW_FIN"): "TR-E203",
    ("saltos", "KW_FIN"): "TR-E203",
    ("sentencias", "KW_FIN"): "TR-E203",
    ("luces", "KW_SI"): "TR-E204",
    ("luces", FIN): "TR-E202",
}
PRODUCCIONES_DE_ERROR: Dict[Tuple[str, str], Produccion] = {("luces", "KW_SI"): PRODUCCION_ERROR_SI_ANIDADO}

TODAS_LAS_PRODUCCIONES: Tuple[Produccion, ...] = PRODUCCIONES + (PRODUCCION_ERROR_SI_ANIDADO,)


def celda(no_terminal: str, terminal: str) -> Optional[Produccion]:
    """Producción de M[A, a], o la producción de error de esa celda, o None (error)."""
    return MATRIZ.get((no_terminal, terminal)) or PRODUCCIONES_DE_ERROR.get((no_terminal, terminal))


def esperados(no_terminal: str) -> List[str]:
    """Terminales con producción en la fila de A: lo que el analizador puede aceptar ahí."""
    return [a for a in TERMINALES if (no_terminal, a) in MATRIZ]


# ---------------------------------------------------------------------------
# Presentación (CLI, ventana y documentación)
# ---------------------------------------------------------------------------
def conjunto_texto(s) -> str:
    orden = list(TERMINALES) + [EPSILON]
    return "{ " + ", ".join(SIMBOLO.get(x, x) for x in sorted(s, key=orden.index)) + " }"


def texto_celda(no_terminal: str, terminal: str) -> str:
    """Contenido de una celda: número de producción, código de error o vacío."""
    p = MATRIZ.get((no_terminal, terminal))
    if p is not None:
        return str(p.numero)
    if (no_terminal, terminal) in PRODUCCIONES_DE_ERROR:
        return f"{PRODUCCIONES_DE_ERROR[no_terminal, terminal].numero}*"
    codigo = ERRORES_DE_CELDA.get((no_terminal, terminal))
    return codigo[3:] if codigo else ""


def producciones_markdown() -> str:
    filas = ["| # | Producción |", "|---|---|"]
    for p in TODAS_LAS_PRODUCCIONES:
        extra = f" *(producción de error, {p.error})*" if p.error else ""
        filas.append(f"| {p.numero} | `{p.texto()}`{extra} |")
    return "\n".join(filas) + "\n"


def primeros_siguientes_markdown() -> str:
    filas = ["| No terminal | FIRST | FOLLOW |", "|---|---|---|"]
    for a in NO_TERMINALES:
        filas.append(f"| `{a}` | `{conjunto_texto(PRIMEROS[a])}` | `{conjunto_texto(SIGUIENTES[a])}` |")
    return "\n".join(filas) + "\n"


def matriz_markdown() -> str:
    filas = ["| M | " + " | ".join(f"`{SIMBOLO[t]}`" for t in TERMINALES) + " |",
             "|---|" + "---|" * len(TERMINALES)]
    for a in NO_TERMINALES:
        filas.append(f"| `{a}` | " + " | ".join(texto_celda(a, t) for t in TERMINALES) + " |")
    return "\n".join(filas) + "\n"


def gramatica_texto() -> str:
    """Gramática, FIRST/FOLLOW y matriz en texto plano (comando `traffic gramatica`)."""
    out = ["Gramática BNF (LL(1))", ""]
    for p in TODAS_LAS_PRODUCCIONES:
        extra = f"   * producción de error ({p.error})" if p.error else ""
        out.append(f"{p.numero:>3}  {p.texto()}{extra}")
    ancho = max(len(a) for a in NO_TERMINALES)
    out += ["", "Conjuntos FIRST y FOLLOW", ""]
    for a in NO_TERMINALES:
        out.append(f"  {a:<{ancho}}  FIRST = {conjunto_texto(PRIMEROS[a])}")
        out.append(f"  {'':<{ancho}}  FOLLOW = {conjunto_texto(SIGUIENTES[a])}")
    out += ["", "Matriz predictiva M[A, a] (número de producción; 24* producción de error;",
            "E202, E203 = error específico; vacío = TR-E201)", ""]
    anchos = [max(len(SIMBOLO[t]), 4) for t in TERMINALES]
    out.append(f"{'':<{ancho}} | " + " ".join(f"{SIMBOLO[t]:^{w}}" for t, w in zip(TERMINALES, anchos)))
    out.append("-" * (ancho + 3 + sum(anchos) + len(anchos) - 1))
    for a in NO_TERMINALES:
        out.append(f"{a:<{ancho}} | " + " ".join(f"{texto_celda(a, t):^{w}}" for t, w in zip(TERMINALES, anchos)))
    out += ["", "Conflictos LL(1): " + ("ninguno" if not CONFLICTOS else str(CONFLICTOS))]
    return "\n".join(out) + "\n"
