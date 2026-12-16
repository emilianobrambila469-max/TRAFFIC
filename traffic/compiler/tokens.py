"""
TRAFFIC — Tabla estática de tokens y estructura del token.

La tabla de tokens contiene las REGLAS que usa el analizador léxico. Es estática: se
define antes de analizar cualquier programa. Cada regla tiene:

    prioridad   menor número = mayor prioridad (palabras reservadas = 1, errores = 8)
    token       nombre de la clasificación (KEYWORD_SI, IDENTIFICADOR, OP_MAYOR_EQ…)
    patrón      expresión regular EQUIVALENTE al lenguaje que reconoce el AFD; es solo
                documentación: el reconocimiento lo hace el AFD de lexer.py
    acción      qué se hace: «return KW_SI» entrega al parser un token de tipo KW_SI
                (código 256); «descartar» no genera token; «return ERROR» entrega un
                token de error
    estados     estado(s) del AFD donde termina el reconocimiento de la regla (interno)

Cómo se resuelve un lexema: el AFD lee la coincidencia más larga (maximal munch) y se
detiene en un estado; las reglas de ese estado se prueban en orden de prioridad y gana la
primera que acepta el lexema. Así, «SI» termina en q1 igual que «autos», pero KW_SI
(prioridad 1) gana a ID (prioridad 2); y «SIautos» no se parte en SI + autos porque el AFD
ya leyó la palabra completa antes de clasificarla.

No confundir con la tabla de símbolos (tabla_simbolos.py): esta tabla tiene las reglas; la
tabla de símbolos guarda los lexemas que se encontraron al analizar un programa.
"""

from dataclasses import dataclass
from typing import Callable, Optional, Tuple

RETURN, DISCARD, ERROR = "RETURN", "DISCARD", "ERROR"

PALABRAS_RESERVADAS = {
    "SI": "KW_SI",
    "FIN": "KW_FIN",
    "VERDE": "KW_VERDE",
    "AMARILLO": "KW_AMARILLO",
    "ROJO": "KW_ROJO",
}
MAX_ID = 31

OPERADORES = {"==": "OP_IGUAL", "!=": "OP_DISTINTO", "<=": "OP_MENOR_EQ", ">=": "OP_MAYOR_EQ",
              "<": "OP_MENOR", ">": "OP_MAYOR"}
OPERADORES_RELACIONALES = frozenset(OPERADORES.values())

# Códigos numéricos únicos de los tipos que devuelve el analizador léxico (columna Acción)
CODIGOS = {
    "KW_SI": 256, "KW_FIN": 257, "KW_VERDE": 258, "KW_AMARILLO": 259, "KW_ROJO": 260,
    "ID": 261, "TIEMPO": 262, "ENTERO": 263, "CADENA": 264,
    "OP_IGUAL": 265, "OP_DISTINTO": 266, "OP_MENOR_EQ": 267, "OP_MAYOR_EQ": 268, "OP_MENOR": 269, "OP_MAYOR": 270,
    "SALTO": 271, "FIN_ARCHIVO": 272,
    "ERROR": 300,
}
TIPO_POR_CODIGO = {c: t for t, c in CODIGOS.items()}


def _es_id(lexema: str) -> bool:
    return lexema[0].islower() and all(c.islower() or c.isdigit() or c == "_" for c in lexema)


@dataclass(frozen=True)
class ReglaToken:
    prioridad: int
    token: str                  # columna Token: nombre de la clasificación (KEYWORD_SI, IDENTIFICADOR…)
    patron: str                 # columna Patrón: expresión regular equivalente al AFD (documentación)
    accion_texto: str           # columna Acción, tal como se muestra (return KW_SI…)
    accion: str                 # RETURN, DISCARD o ERROR
    retorno: Optional[str]      # tipo que se entrega al parser (KW_SI, ID…); None si se descarta
    estados: Tuple[int, ...]    # estado(s) del AFD donde termina la regla
    categoria: str = ""         # en las reglas de error: «Carácter ilegal»…
    codigo_error: Optional[str] = None          # TR-E1xx, solo en las reglas de error
    acepta: Optional[Callable[[str], bool]] = None   # para estados donde terminan varias reglas

    @property
    def codigo(self) -> Optional[int]:
        return CODIGOS.get(self.retorno) if self.retorno else None


def _igual(texto):
    return lambda lex: lex == texto


def _kw(palabra):
    return ReglaToken(1, f"KEYWORD_{palabra}", palabra, f"return {PALABRAS_RESERVADAS[palabra]}", RETURN,
                      PALABRAS_RESERVADAS[palabra], (1,), acepta=_igual(palabra))


def _op(prioridad, lexema, estado):
    tipo = OPERADORES[lexema]
    return ReglaToken(prioridad, tipo, lexema, f"return {tipo}", RETURN, tipo, (estado,), acepta=_igual(lexema))


# En los patrones de error:  Y = [^\s><=!#"\\/*]  (cualquier carácter que no separe lexemas)
#                            letra_no_ascii = ñ, á, é, ü…
TABLA_TOKENS = (
    # --- 1. Palabras reservadas: más prioridad que los identificadores ---------------------
    _kw("SI"), _kw("FIN"), _kw("VERDE"), _kw("AMARILLO"), _kw("ROJO"),
    # --- 2. Identificadores -------------------------------------------------------------------
    ReglaToken(2, "IDENTIFICADOR", "[a-z][a-z0-9_]*   (máximo 31 caracteres)", "return ID", RETURN, "ID", (1,),
               acepta=lambda lex: _es_id(lex) and len(lex) <= MAX_ID),
    # --- 3. Literales -------------------------------------------------------------------------
    ReglaToken(3, "TIEMPO", "[0-9]+s", "return TIEMPO, val=int(lexema sin la s)", RETURN, "TIEMPO", (3,)),
    ReglaToken(3, "ENTERO", "[0-9]+", "return ENTERO, val=int(lexema)", RETURN, "ENTERO", (2,)),
    ReglaToken(3, "CADENA", r'"([^"\\\n]|\\[nt"\\])*"', "return CADENA, val=texto con los escapes aplicados", RETURN,
               "CADENA", (16,)),
    # --- 4 y 5. Operadores: los de dos caracteres antes que los de uno ------------------------
    _op(4, "==", 9), _op(4, "!=", 9), _op(4, "<=", 9), _op(4, ">=", 9),
    _op(5, "<", 6), _op(5, ">", 5),
    # --- 6. Delimitadores ---------------------------------------------------------------------
    ReglaToken(6, "SALTO", r"(\r\n|\n|\r)+", "return SALTO (uno por grupo de líneas; ninguno al inicio)", RETURN,
               "SALTO", (12,)),
    ReglaToken(6, "FIN_ARCHIVO", "EOF (fin de la entrada)", "return FIN_ARCHIVO", RETURN, "FIN_ARCHIVO", ()),
    # --- 7. Se reconocen para descartarlos ----------------------------------------------------
    ReglaToken(7, "BLANCO", r"[ \t]+", "descartar", DISCARD, None, (11,)),
    ReglaToken(7, "COMENTARIO", r"#[^\n]*", "descartar", DISCARD, None, (10,)),
    ReglaToken(7, "COMENTARIO_BLOQUE", r"/\*([^*]|\*+[^*/])*\*+/", "descartar (puede ocupar varias líneas)", DISCARD,
               None, (20,)),
    # --- 8. Errores: la menor prioridad; solo se activan ante una secuencia inválida ---------
    ReglaToken(8, "ERROR", r"[.\\*] | /(?!\*) | carácter fuera del alfabeto",
               "return ERROR (TR-E101 carácter ilegal); descartar el carácter", ERROR, "ERROR", (0, 17),
               "Carácter ilegal", "TR-E101"),
    ReglaToken(8, "ERROR", "=(?!=) | !(?!=)", "return ERROR (TR-E101 operador incompleto); descartar el símbolo", ERROR,
               "ERROR", (7, 8), "Operador incompleto", "TR-E101"),
    ReglaToken(8, "ERROR", r"[0-9]+(s[\w.]+|[^\W0-9s][\w.]*|\.[\w.]*)",
               "return ERROR (TR-E102 número mal formado); toda la secuencia", ERROR, "ERROR", (4,),
               "Número mal formado", "TR-E102"),
    ReglaToken(8, "ERROR", "[A-Za-z][A-Za-z0-9_]*   que no sea palabra reservada ni identificador",
               "return ERROR (TR-E103 palabra no reconocida)", ERROR, "ERROR", (1,),
               "Palabra no reconocida", "TR-E103", acepta=lambda lex: not _es_id(lex)),
    ReglaToken(8, "ERROR", "[a-z][a-z0-9_]{31,}", "return ERROR (TR-E104 identificador demasiado largo)", ERROR,
               "ERROR", (1,), "Identificador demasiado largo", "TR-E104",
               acepta=lambda lex: _es_id(lex) and len(lex) > MAX_ID),
    ReglaToken(8, "ERROR", r'(_|letra_no_ascii)Y* | [A-Za-z][A-Za-z0-9_]*[^\sA-Za-z0-9_><=!#"\\/*]Y*',
               "return ERROR (TR-E105 identificador con caracteres inválidos); toda la secuencia", ERROR,
               "ERROR", (13,), "Identificador con caracteres inválidos", "TR-E105"),
    ReglaToken(8, "ERROR", r'"([^"\\\n]|\\.)*\\?$', "return ERROR (TR-E106 cadena no cerrada); seguir en la línea siguiente",
               ERROR, "ERROR", (14, 15), "Literal de cadena no cerrada", "TR-E106"),
    ReglaToken(8, "ERROR", r"/\*([^*]|\*+[^*/])*\**\Z", "return ERROR (TR-E107 comentario no cerrado); hasta el fin del archivo",
               ERROR, "ERROR", (18, 19), "Comentario de bloque no cerrado", "TR-E107"),
    ReglaToken(8, "ERROR", r'\\[^nt"\\\n]   (dentro de una cadena)',
               "return ERROR (TR-E108 escape inválido); seguir leyendo la cadena", ERROR, "ERROR", (),
               "Secuencia de escape inválida", "TR-E108"),
)

# Tipos que llegan al analizador sintáctico (las reglas DISCARD no generan tokens)
TIPOS_ENTREGADOS = frozenset(r.retorno for r in TABLA_TOKENS if r.retorno)

# Nombre de la columna Token para cada tipo entregado (es el «Tipo de Token» de la tabla de símbolos)
NOMBRE_TOKEN = {r.retorno: r.token for r in TABLA_TOKENS if r.accion == RETURN}
NOMBRE_TOKEN["ERROR"] = "ERROR"


def reglas_del_estado(estado: int):
    """Reglas que terminan en un estado del AFD, en orden de prioridad."""
    return sorted((r for r in TABLA_TOKENS if estado in r.estados), key=lambda r: r.prioridad)


# ---------------------------------------------------------------------------
# Estructura del token (arreglo final que recibe el analizador sintáctico)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Token:
    """Equivalente en Python del struct Token de la especificación:

        tipo     lo que devuelve la acción (KW_SI, ID, ENTERO…); `codigo` da su número (256…)
                 y `nombre` el nombre de la columna Token (KEYWORD_SI, IDENTIFICADOR…)
        lexema   texto original del programa
        linea    línea donde empieza
        columna  columna donde empieza
        valor    valor procesado: int (ENTERO, TIEMPO), str (operadores; CADENA con escapes
                 aplicados) o None
        error    solo en tokens ERROR: el diagnóstico (código, categoría, descripción, sugerencia)
        propuesta  solo en tokens ERROR: el token o los tokens que probablemente se quisieron
                 escribir, como pares (tipo, lexema): 'Verde' → (KW_VERDE, VERDE). El
                 analizador sintáctico la usa para recuperarse por frase (DI-24).
    """
    tipo: str
    lexema: str
    linea: int
    columna: int
    valor: object = None
    recorrido: Tuple[int, ...] = ()   # estados visitados por el AFD (para mostrarlos)
    error: object = None              # Diagnostico, solo si tipo == "ERROR"
    propuesta: Tuple[Tuple[str, str], ...] = ()   # solo en ERROR: lo que se quiso escribir

    @property
    def codigo(self) -> int:
        return CODIGOS[self.tipo]

    @property
    def es_error(self) -> bool:
        return self.tipo == "ERROR"

    @property
    def nombre(self) -> str:
        """Nombre de la clasificación en la tabla de tokens (KEYWORD_SI, IDENTIFICADOR…)."""
        return NOMBRE_TOKEN[self.tipo]

    def __iter__(self):              # permite: tipo, lexema, lin, col, val = token
        return iter((self.tipo, self.lexema, self.linea, self.columna, self.valor))

    def __repr__(self):
        return f"({self.tipo}, {self.lexema!r}, {self.linea}, {self.columna}, {self.valor!r})"

    def como_dict(self) -> dict:
        d = {"tipo": self.tipo, "codigo": self.codigo, "lexema": self.lexema,
             "linea": self.linea, "columna": self.columna, "valor": self.valor}
        if self.error is not None:
            d["error"] = {"codigo": self.error.codigo, "categoria": self.error.categoria,
                          "descripcion": self.error.mensaje, "sugerencia": self.error.sugerencia}
        return d


# ---------------------------------------------------------------------------
# Símbolos de los patrones: qué significa cada símbolo de la columna «Patrón»
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class SimboloPatron:
    simbolo: str          # cómo aparece en el patrón
    significado: str
    ejemplo: str          # un patrón de la tabla donde aparece
    token: str            # el token de ese patrón


SIMBOLOS_PATRON: Tuple[SimboloPatron, ...] = (
    SimboloPatron("SI, ==, …", "Texto literal: el lexema se escribe exactamente así", "SI", "KEYWORD_SI"),
    SimboloPatron("[a-z]", "Un carácter del rango: una letra minúscula", "[a-z][a-z0-9_]*", "IDENTIFICADOR"),
    SimboloPatron("[0-9]", "Un dígito", "[0-9]+", "ENTERO"),
    SimboloPatron("[A-Za-z]", "Una letra, mayúscula o minúscula", "[A-Za-z][A-Za-z0-9_]*", "ERROR"),
    SimboloPatron("[ \\t]", "Un carácter de la lista: espacio o tabulador", "[ \\t]+", "BLANCO"),
    SimboloPatron("[^…]", "Un carácter que NO esté en la lista", "#[^\\n]*", "COMENTARIO"),
    SimboloPatron("*", "Lo anterior, cero o más veces", "[a-z][a-z0-9_]*", "IDENTIFICADOR"),
    SimboloPatron("+", "Lo anterior, una o más veces", "[0-9]+s", "TIEMPO"),
    SimboloPatron("?", "Lo anterior es opcional (cero o una vez)", '"([^"\\\\\\n]|\\\\.)*\\\\?$', "ERROR"),
    SimboloPatron("{31,}", "Lo anterior, 31 veces o más", "[a-z][a-z0-9_]{31,}", "ERROR"),
    SimboloPatron("|", "Una opción u otra", "(\\r\\n|\\n|\\r)+", "SALTO"),
    SimboloPatron("( )", "Agrupa una parte del patrón (para repetirla o dar opciones)", "(\\r\\n|\\n|\\r)+", "SALTO"),
    SimboloPatron(".", "Cualquier carácter, salvo el salto de línea", '"([^"\\\\\\n]|\\\\.)*\\\\?$', "ERROR"),
    SimboloPatron("\\n", "Salto de línea (LF)", "(\\r\\n|\\n|\\r)+", "SALTO"),
    SimboloPatron("\\r", "Retorno de carro (CR; Windows termina las líneas con \\r\\n)", "(\\r\\n|\\n|\\r)+", "SALTO"),
    SimboloPatron("\\t", "Tabulador", "[ \\t]+", "BLANCO"),
    SimboloPatron('\\\\, \\*, \\.', "El carácter mismo, aunque sea un símbolo especial: \\\\ es la diagonal invertida, "
                  "\\* el asterisco, \\. el punto", "/\\*([^*]|\\*+[^*/])*\\*+/", "COMENTARIO_BLOQUE"),
    SimboloPatron("\\w", "Letra, dígito o guion bajo", "[0-9]+(s[\\w.]+|…)", "ERROR"),
    SimboloPatron("\\W", "Lo contrario de \\w: cualquier carácter que no sea letra, dígito ni _", "[^\\W0-9s]", "ERROR"),
    SimboloPatron("\\s", "Espacio en blanco: espacio, tabulador o salto", "[^\\sA-Za-z0-9_…]", "ERROR"),
    SimboloPatron("(?!…)", "«Sin … después»: lo anterior no debe ir seguido de eso", "=(?!=)", "ERROR"),
    SimboloPatron("$", "Fin de la línea", '"([^"\\\\\\n]|\\\\.)*\\\\?$', "ERROR"),
    SimboloPatron("\\Z", "Fin del archivo", "/\\*([^*]|\\*+[^*/])*\\**\\Z", "ERROR"),
    SimboloPatron("EOF", "Fin de la entrada (no es un carácter)", "EOF (fin de la entrada)", "FIN_ARCHIVO"),
    SimboloPatron("Y", "Cualquier carácter que no separe lexemas (no es espacio, salto ni operador)",
                  "(_|letra_no_ascii)Y*", "ERROR"),
    SimboloPatron("letra_no_ascii", "Una letra que no está en el alfabeto inglés: ñ, á, é, í, ó, ú, ü…",
                  "(_|letra_no_ascii)Y*", "ERROR"),
)


def simbolos_patron_markdown() -> str:
    filas = ["| Símbolo | Significado | Ejemplo en la tabla | Token |", "|---|---|---|---|"]
    for x in SIMBOLOS_PATRON:
        significado, ejemplo = x.significado.replace("|", "\\|"), x.ejemplo.replace("|", "\\|")
        filas.append(f"| `{x.simbolo}` | {significado} | `{ejemplo}` | {x.token} |")
    return "\n".join(filas) + "\n"


def tabla_tokens_markdown() -> str:
    """Tabla de tokens de referencia: prioridad, token, patrón (expresión regular) y acción."""
    filas = ["| Prioridad | Token | Patrón (Expresión Regular) | Acción |",
             "|---|---|---|---|"]
    for r in TABLA_TOKENS:
        patron = r.patron.replace("|", "\\|")
        filas.append(f"| {r.prioridad} | {r.token} | `{patron}` | {r.accion_texto} |")
    return "\n".join(filas) + "\n"
