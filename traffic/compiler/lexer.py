"""
TRAFFIC — Fase 1: analizador léxico (hito H2, ampliado)
Lenguajes y Autómatas I

El reconocimiento lo hace un autómata finito determinista implementado como TABLA DE
TRANSICIONES (DELTA): el autómata lee clases de caracteres, avanza mientras exista
transición (coincidencia más larga) y, al detenerse, consulta la tabla estática de tokens
(tokens.py) para saber qué regla corresponde al estado final y qué acción ejecutar:
RETURN (entregar token), DISCARD (descartar) o ERROR (entregar un token ERROR).
Nunca retrocede: cada carácter se lee una sola vez.

El AFD es la unión de los AFD de cada regla de la tabla: todos parten de q0 y el estado
donde se detiene indica qué regla reconoció el lexema. Los estados de error (q4, q7, q8,
q13, q14, q15, q17, q18, q19) son la parte complementaria que reconoce secuencias
inválidas concretas. Un AFD pequeño adicional valida las secuencias de escape de las
cadenas (AFD_ESCAPE).

Recuperación (modo pánico): cada error produce un token ERROR, se registra y el análisis
sigue. El analizador sintáctico pide los tokens uno por uno con `siguiente_token()`
(Documentación técnica, sección 7.1).
"""

import unicodedata
from typing import List, Optional, Tuple

from .diagnostics import BOM, Diagnostico
from .tabla_simbolos import TablaSimbolos
from .tokens import MAX_ID, PALABRAS_RESERVADAS, RETURN, Token, reglas_del_estado
# Se reexportan para el código que ya importaba estos nombres desde lexer
from .tokens import CODIGOS, OPERADORES_RELACIONALES, TABLA_TOKENS, TIPOS_ENTREGADOS, tabla_tokens_markdown

__all__ = ["Lexer", "Token", "analizar", "DELTA", "ACEPTACION", "ESTADOS_ERROR", "NOMBRES_CLASE",
           "NOMBRES_ESTADO", "AFD_ESCAPE", "escape_valido", "automata_dot", "clase", "CODIGOS",
           "TABLA_TOKENS", "TIPOS_ENTREGADOS", "PALABRAS_RESERVADAS", "MAX_ID", "tabla_tokens_markdown",
           "OPERADORES_RELACIONALES"]

# ---------------------------------------------------------------------------
# 1. Alfabeto: 19 clases de caracteres
#    (las 13 del Avance 2 más: letra no ASCII, punto, comilla, \, / y *)
# ---------------------------------------------------------------------------
(MAY, MIN, S, DIG, GUION, MAYOR, MENOR, IGUAL, EXCLAMA, NUMERAL, ESPACIO, SALTO_C, OTRO,
 LETRA_NA, PUNTO, COMILLA, BARRA_INV, BARRA, ASTERISCO) = range(19)

NOMBRES_CLASE = ["may", "min", "s", "díg", "_", ">", "<", "=", "!", "#", "esp", "salto", "otro",
                 "ñá", ".", '"', "\\", "/", "*"]


def clase(c: str) -> int:
    """Clase de carácter de c. Las letras no ASCII (ñ, á, ü…) tienen clase propia, «ñá»."""
    if "A" <= c <= "Z":
        return MAY
    if c == "s":
        return S
    if "a" <= c <= "z":
        return MIN
    if "0" <= c <= "9":
        return DIG
    simbolo = _SIMBOLOS.get(c)
    if simbolo is not None:
        return simbolo
    if c.isalpha():
        return LETRA_NA
    return OTRO


# El alfabeto del autómata: qué caracteres hay en cada clase y para qué se separó. Los
# `ejemplos` se usan en las pruebas para comprobar que clase() los pone en esa clase.
ALFABETO = (
    # (clase, caracteres, para qué sirve, ejemplos)
    ("may", "A … Z", "Palabras reservadas (SI, FIN, VERDE…)", "ASZ"),
    ("min", "a … z, menos la s", "Identificadores (autos)", "abrz"),
    ("s", "s", "Separada de las demás minúsculas porque es la unidad de las duraciones: 60s", "s"),
    ("díg", "0 … 9", "Números y duraciones", "059"),
    ("_", "_", "Dentro de un identificador (mi_sensor); al inicio es un error", "_"),
    (">", ">", "Operadores > y >=", ">"),
    ("<", "<", "Operadores < y <=", "<"),
    ("=", "=", "Operadores ==, >=, <= y !=", "="),
    ("!", "!", "Operador !=", "!"),
    ("#", "#", "Comentario de una línea", "#"),
    ("esp", "espacio, tabulador", "Separa lexemas; se descarta", " \t"),
    ("salto", "\\n (LF), \\r (CR)", "Fin de línea: fin de instrucción (token SALTO)", "\n\r"),
    ("otro", "cualquier otro carácter: @ $ % & ( ) + - , ; : ? …", "No pertenece al lenguaje: carácter ilegal (TR-E101)",
     "@$%(+;"),
    ("ñá", "ñ, á, é, í, ó, ú, ü… (letras no ASCII)", "No se permiten en identificadores: error TR-E105", "ñáéü"),
    (".", ".", "Solo aparece en errores (3.14: número mal formado)", "."),
    ('"', '"', "Inicio y fin de una cadena", '"'),
    ("\\", "\\", "Secuencias de escape dentro de una cadena (\\n, \\t, \\\", \\\\)", "\\"),
    ("/", "/", "Inicio y fin de un comentario de bloque /* */", "/"),
    ("*", "*", "Dentro de /* */", "*"),
)


def alfabeto_markdown() -> str:
    filas = ["| Clase | Caracteres | Para qué sirve |", "|---|---|---|"]
    for nombre, caracteres, uso, _ in ALFABETO:
        filas.append(f"| `{nombre}` | {caracteres.replace('|', '¦')} | {uso} |")
    return "\n".join(filas) + "\n"

_SIMBOLOS = {"_": GUION, ">": MAYOR, "<": MENOR, "=": IGUAL, "!": EXCLAMA, "#": NUMERAL,
             " ": ESPACIO, "\t": ESPACIO, "\n": SALTO_C, "\r": SALTO_C, ".": PUNTO,
             '"': COMILLA, "\\": BARRA_INV, "/": BARRA, "*": ASTERISCO}

# ---------------------------------------------------------------------------
# 2. Función de transición δ. None = «—», sin transición.
#    Las filas q0 a q12 y las columnas may…otro son las del Avance 2, salvo dos celdas
#    que ahora llevan a q13 para no fragmentar identificadores: δ(q0, _) y δ(q1, otro).
# ---------------------------------------------------------------------------
_ = None
DELTA: List[List[Optional[int]]] = [
    # may min  s  díg  _   >   <   =   !   #  esp salto otro ñá   .   "   \   /   *
    [1,   1,   1,  2, 13,  5,  6,  7,  8, 10, 11, 12,  _,  13,  _, 14,  _, 17,  _],   # q0  inicio
    [1,   1,   1,  1,  1,  _,  _,  _,  _,  _,  _,  _,  13, 13, 13,  _,  _,  _,  _],   # q1  palabra
    [4,   4,   3,  2,  4,  _,  _,  _,  _,  _,  _,  _,  _,   4,  4,  _,  _,  _,  _],   # q2  entero
    [4,   4,   4,  4,  4,  _,  _,  _,  _,  _,  _,  _,  _,   4,  4,  _,  _,  _,  _],   # q3  tiempo
    [4,   4,   4,  4,  4,  _,  _,  _,  _,  _,  _,  _,  _,   4,  4,  _,  _,  _,  _],   # q4  número mal formado
    [_,   _,   _,  _,  _,  _,  _,  9,  _,  _,  _,  _,  _,   _,  _,  _,  _,  _,  _],   # q5  >
    [_,   _,   _,  _,  _,  _,  _,  9,  _,  _,  _,  _,  _,   _,  _,  _,  _,  _,  _],   # q6  <
    [_,   _,   _,  _,  _,  _,  _,  9,  _,  _,  _,  _,  _,   _,  _,  _,  _,  _,  _],   # q7  =
    [_,   _,   _,  _,  _,  _,  _,  9,  _,  _,  _,  _,  _,   _,  _,  _,  _,  _,  _],   # q8  !
    [_,   _,   _,  _,  _,  _,  _,  _,  _,  _,  _,  _,  _,   _,  _,  _,  _,  _,  _],   # q9  operador doble
    [10, 10,  10, 10, 10, 10, 10, 10, 10, 10, 10,  _,  10, 10, 10, 10, 10, 10, 10],   # q10 comentario #
    [_,   _,   _,  _,  _,  _,  _,  _,  _,  _, 11,  _,  _,   _,  _,  _,  _,  _,  _],   # q11 blanco
    [_,   _,   _,  _,  _,  _,  _,  _,  _,  _,  _, 12,  _,   _,  _,  _,  _,  _,  _],   # q12 salto
    [13, 13,  13, 13, 13,  _,  _,  _,  _,  _,  _,  _,  13, 13, 13,  _,  _,  _,  _],   # q13 identificador inválido
    [14, 14,  14, 14, 14, 14, 14, 14, 14, 14, 14,  _,  14, 14, 14, 16, 15, 14, 14],   # q14 dentro de una cadena
    [14, 14,  14, 14, 14, 14, 14, 14, 14, 14, 14,  _,  14, 14, 14, 14, 14, 14, 14],   # q15 escape (tras \)
    [_,   _,   _,  _,  _,  _,  _,  _,  _,  _,  _,  _,  _,   _,  _,  _,  _,  _,  _],   # q16 cadena cerrada
    [_,   _,   _,  _,  _,  _,  _,  _,  _,  _,  _,  _,  _,   _,  _,  _,  _,  _, 18],   # q17 /
    [18, 18,  18, 18, 18, 18, 18, 18, 18, 18, 18, 18,  18, 18, 18, 18, 18, 18, 19],   # q18 dentro de /* */
    [18, 18,  18, 18, 18, 18, 18, 18, 18, 18, 18, 18,  18, 18, 18, 18, 18, 20, 19],   # q19 * dentro de /* */
    [_,   _,   _,  _,  _,  _,  _,  _,  _,  _,  _,  _,  _,   _,  _,  _,  _,  _,  _],   # q20 comentario cerrado
]

Q0 = 0
ACEPTACION = frozenset({1, 2, 3, 5, 6, 9, 10, 11, 12, 16, 20})   # F: terminan en RETURN o DISCARD
ESTADOS_ERROR = frozenset({4, 7, 8, 13, 14, 15, 17, 18, 19})     # terminan en una regla ERROR

NOMBRES_ESTADO = {
    0: "inicio", 1: "palabra", 2: "entero", 3: "tiempo", 4: "número mal formado",
    5: ">", 6: "<", 7: "=", 8: "!", 9: "operador doble",
    10: "comentario", 11: "blanco", 12: "salto", 13: "id inválido",
    14: "cadena", 15: "escape", 16: "cadena cerrada", 17: "/",
    18: "comentario de bloque", 19: "* en comentario", 20: "comentario cerrado",
}

# ---------------------------------------------------------------------------
# 3. AFD de escapes: valida cada «\x» dentro de una cadena.
#    e0 --\--> e1 --[n t " \]--> e2 (válido);  e1 --otro--> e3 (inválido)
# ---------------------------------------------------------------------------
ESCAPES_VALIDOS = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}
AFD_ESCAPE = {("e0", "\\"): "e1", **{("e1", c): "e2" for c in ESCAPES_VALIDOS}}
ACEPTA_ESCAPE = frozenset({"e2"})


def escape_valido(secuencia: str) -> bool:
    """Recorre el AFD de escapes con una secuencia de dos caracteres, p. ej. «\\n»."""
    estado = "e0"
    for c in secuencia:
        estado = AFD_ESCAPE.get((estado, c), "e3")
    return estado in ACEPTA_ESCAPE


ErrorLexico = Diagnostico            # nombre usado en el Avance 3; es la misma clase


# ---------------------------------------------------------------------------
# 4. Analizador
# ---------------------------------------------------------------------------
class Lexer:
    def __init__(self, fuente: str):
        self.fuente = fuente
        # TC-15: el BOM de UTF-8 no es parte del programa; se salta sin contar columna.
        self.i = 1 if fuente.startswith(BOM) else 0
        self.linea = 1
        self.columna = 1
        self.tokens: List[Token] = []          # arreglo final, en orden de aparición (incluye ERROR)
        self.errores: List[Diagnostico] = []   # un diagnóstico por cada token ERROR
        self.tabla_simbolos = TablaSimbolos()      # tabla dinámica de lexemas
        self.comentarios: List[Tuple[int, int, str]] = []   # (línea, columna, texto) descartados
        self._pendientes: List[Token] = []     # tokens listos para entregar (una cadena puede dar varios)

    # --- movimiento por la entrada --------------------------------------
    def _avanzar(self) -> None:
        """Consume un carácter y actualiza línea y columna. \\r\\n cuenta como un solo fin de línea."""
        c = self.fuente[self.i]
        if c == "\r":
            self.linea += 1
            self.columna = 1
        elif c == "\n":
            if not (self.i > 0 and self.fuente[self.i - 1] == "\r"):   # \r\n ya contó la línea
                self.linea += 1
            self.columna = 1
        else:
            self.columna += 1
        self.i += 1

    # --- ciclo principal ---------------------------------------------------
    def siguiente_token(self) -> Token:
        """Entrega el siguiente token del programa, válido o ERROR. Cada token entregado se
        agrega al arreglo `tokens` y, si es un lexema, a la tabla de símbolos. Al final de la
        entrada entrega FIN_ARCHIVO; si se vuelve a llamar, lo entrega de nuevo."""
        while True:
            if self._pendientes:
                token = self._pendientes.pop(0)
                self.tokens.append(token)
                self.tabla_simbolos.anotar(token)
                return token
            if self.tokens and self.tokens[-1].tipo == "FIN_ARCHIVO":
                return self.tokens[-1]
            if self.i >= len(self.fuente):
                self._pendientes.append(Token("FIN_ARCHIVO", "", self.linea, self.columna, None, ()))
                continue
            self._pendientes.extend(self._reconocer())

    def _reconocer(self) -> List[Token]:
        """Lee un lexema con el AFD (coincidencia más larga, sin retroceso) y ejecuta la
        acción de la regla que le corresponde. Devuelve los tokens que produce (0, 1 o más)."""
        n = len(self.fuente)
        inicio, lin, col = self.i, self.linea, self.columna
        estado = Q0
        recorrido = [Q0]
        while self.i < n:
            siguiente = DELTA[estado][clase(self.fuente[self.i])]
            if siguiente is None:
                break
            estado = siguiente
            recorrido.append(estado)
            self._avanzar()

        if self.i == inicio:
            # q0 sin transición: carácter ilegal. Modo pánico: se reporta, se descarta y se sigue.
            c = self.fuente[self.i]
            self._avanzar()
            return [self._token_error("TR-E101", "Carácter ilegal", f"Carácter ilegal {_mostrar(c)}", c, lin, col,
                                      _sugerencia_caracter(c), "q0 sin transición", (Q0,))]

        lexema = self.fuente[inicio:self.i]
        return self._accion(estado, lexema, lin, col, tuple(recorrido))

    def analizar(self) -> Tuple[List[Token], List[Diagnostico]]:
        """Analiza toda la entrada de una vez (llama a siguiente_token hasta FIN_ARCHIVO)."""
        while self.siguiente_token().tipo != "FIN_ARCHIVO":
            pass
        return self.tokens, self.errores

    # --- acciones al detenerse -------------------------------------------
    def _accion(self, estado: int, lexema: str, lin: int, col: int, rec: Tuple[int, ...]) -> List[Token]:
        """Acción de la regla de la tabla que corresponde al estado donde se detuvo el AFD."""
        if estado == 1:
            return [self._clasificar_palabra(lexema, lin, col, rec)]
        if estado == 2:
            return [Token("ENTERO", lexema, lin, col, int(lexema), rec)]
        if estado == 3:
            return [Token("TIEMPO", lexema, lin, col, int(lexema[:-1]), rec)]
        if estado in (5, 6, 9):
            regla = next(r for r in reglas_del_estado(estado) if r.acepta(lexema))   # OP_MAYOR_EQ…
            return [Token(regla.retorno, lexema, lin, col, lexema, rec)]
        if estado == 16:
            valor, errores = self._procesar_cadena(lexema, lin, col, cerrada=True)
            return [Token("CADENA", lexema, lin, col, valor, rec)] + errores
        if estado in (10, 20):                                     # DISCARD: comentarios
            self.comentarios.append((lin, col, lexema))
            return []
        if estado == 11:                                           # DISCARD: blanco
            return []
        if estado == 12:
            # Un solo SALTO por grupo de líneas y ninguno antes del primer token.
            if self.tokens and self.tokens[-1].tipo != "SALTO":
                return [Token("SALTO", lexema, lin, col, None, rec)]
            return []
        # --- reglas ERROR ---
        if estado == 4:
            if "." in lexema:
                msg, sug = f"Número mal formado '{lexema}'", "TRAFFIC solo admite números enteros (sin punto decimal)"
            elif "s" in lexema or "S" in lexema:
                msg, sug = f"Duración mal formada '{lexema}'", "una duración es un entero seguido de s, por ejemplo 60s"
            else:
                msg, sug = f"Número mal formado '{lexema}'", "una duración es un entero seguido de s, por ejemplo 60s"
            return [self._token_error("TR-E102", "Número mal formado", msg, lexema, lin, col, sug, "q4", rec,
                                      propuesta_numero(lexema))]
        if estado == 7:
            return [self._token_error("TR-E101", "Operador incompleto", "Operador incompleto '='", lexema, lin, col,
                                      "TRAFFIC no tiene asignación; para comparar use ==", "q7", rec,
                                      (("OP_IGUAL", "=="),))]
        if estado == 8:
            return [self._token_error("TR-E101", "Operador incompleto", "Operador incompleto '!'", lexema, lin, col,
                                      "para «distinto de» use !=", "q8", rec, (("OP_DISTINTO", "!="),))]
        if estado == 13:
            return [self._token_error("TR-E105", "Identificador con caracteres inválidos",
                                      f"Identificador con caracteres inválidos '{lexema}'", lexema, lin, col,
                                      _sugerencia_identificador(lexema), "q13", rec, propuesta_identificador(lexema))]
        if estado in (14, 15):
            # Cadena sin cerrar: el error va de la comilla al fin de la línea; el salto no se
            # consume, así que el análisis sigue en la línea siguiente.
            error = self._token_error("TR-E106", "Literal de cadena no cerrada", "Literal de cadena no cerrada",
                                      lexema, lin, col, 'cierre la cadena con " antes del fin de la línea',
                                      f"q{estado}", rec)
            _valor, escapes = self._procesar_cadena(lexema, lin, col, cerrada=False)
            return [error] + escapes
        if estado == 17:
            return [self._token_error("TR-E101", "Carácter ilegal", "Carácter ilegal '/'", lexema, lin, col,
                                      "los comentarios de bloque empiezan con /* y los de línea con #", "q17", rec)]
        if estado in (18, 19):
            # Comentario sin cerrar: la recuperación termina al llegar al fin del archivo.
            return [self._token_error("TR-E107", "Comentario de bloque no cerrado", "Comentario de bloque no cerrado",
                                      lexema, lin, col, "cierre el comentario con */", f"q{estado}", rec)]
        raise RuntimeError(f"estado sin acción: q{estado}")   # pragma: no cover

    def _clasificar_palabra(self, lexema: str, lin: int, col: int, rec: Tuple[int, ...]) -> Token:
        """Varias reglas terminan en q1: se prueban en orden de prioridad (tabla estática).
        KEYWORD_* (1) → IDENTIFICADOR (2) → errores TR-E103 y TR-E104 (8)."""
        for regla in reglas_del_estado(1):
            if not regla.acepta(lexema):
                continue
            if regla.accion == RETURN:
                return Token(regla.retorno, lexema, lin, col, None, rec)
            if regla.codigo_error == "TR-E104":
                return self._token_error("TR-E104", regla.categoria,
                                         f"Identificador demasiado largo ({len(lexema)} caracteres)", lexema, lin, col,
                                         f"use un nombre más corto (máximo {MAX_ID} caracteres)", "q1 (clasificación)", rec,
                                         (("ID", lexema),))
            return self._token_error("TR-E103", regla.categoria, f"Palabra no reconocida '{lexema}'", lexema, lin, col,
                                     self._sugerir_palabra(lexema), "q1 (clasificación)", rec, propuesta_palabra(lexema))
        raise RuntimeError(f"ninguna regla acepta {lexema!r}")   # pragma: no cover

    def _procesar_cadena(self, lexema: str, lin: int, col: int, cerrada: bool) -> Tuple[str, List[Token]]:
        """Recorre el contenido de una cadena: aplica los escapes válidos y produce un token
        ERROR por cada escape inválido, sin perder el resto de la cadena. `cerrada` viene del
        estado del AFD: q16 (cerrada) o q14/q15 (sin cerrar)."""
        contenido = lexema[1:-1] if cerrada else lexema[1:]
        valor, errores, k = [], [], 0
        while k < len(contenido):
            c = contenido[k]
            if c != "\\":
                valor.append(c)
                k += 1
                continue
            if k + 1 >= len(contenido):            # «\» al final de una cadena sin cerrar
                break
            secuencia = contenido[k:k + 2]
            if escape_valido(secuencia):
                valor.append(ESCAPES_VALIDOS[secuencia[1]])
            else:
                valor.append(secuencia)            # se conserva tal cual
                errores.append(self._token_error(
                    "TR-E108", "Secuencia de escape inválida", f"Secuencia de escape inválida '{secuencia}'",
                    secuencia, lin, col + 1 + k, 'escapes válidos: \\n, \\t, \\" y \\\\', "AFD de escapes", ()))
            k += 2
        return "".join(valor), errores

    @staticmethod
    def _sugerir_palabra(lexema: str) -> str:
        parecida = palabra_reservada_parecida(lexema)
        if parecida:
            return f"¿quiso decir {parecida}?"
        for kw in PALABRAS_RESERVADAS:
            resto = lexema[len(kw):]
            if lexema.startswith(kw) and resto and resto[0].islower():
                return f"¿falta un espacio? quizá quiso escribir '{kw} {resto}'"
        return ("las palabras reservadas van en mayúsculas (SI, FIN, VERDE, AMARILLO, ROJO) "
                "y los identificadores empiezan con minúscula")

    # --- errores ------------------------------------------------------------
    def _token_error(self, codigo, categoria, mensaje, lexema, lin, col, sugerencia, estado, rec,
                     propuesta=()) -> Token:
        """Registra el diagnóstico y devuelve el token ERROR que lo representa en el flujo.
        `propuesta` es lo que probablemente se quiso escribir (para el analizador sintáctico)."""
        d = Diagnostico(codigo, mensaje, lexema, lin, col, sugerencia, estado, rec, "léxica", categoria)
        self.errores.append(d)
        return Token("ERROR", lexema, lin, col, None, rec, d, tuple(propuesta))


# ---------------------------------------------------------------------------
# Propuestas: qué se quiso escribir (las usa el analizador sintáctico, DI-24)
# ---------------------------------------------------------------------------
def distancia(a: str, b: str) -> int:
    """Distancia de edición de Damerau-Levenshtein: cuántas letras hay que cambiar, agregar,
    quitar o intercambiar (dos vecinas) para pasar de a a b."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            costo = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + costo)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[len(a)][len(b)]


def palabra_reservada_parecida(lexema: str) -> Optional[str]:
    """La palabra reservada que probablemente se quiso escribir, o None si no hay una clara.

    'Verde', 'verde' → VERDE (solo cambian mayúsculas); 'VERDDE', 'VEDRE' → VERDE (una letra
    de diferencia; dos en AMARILLO). SI solo se acepta con distinto uso de mayúsculas, porque
    con dos letras casi cualquier palabra queda a distancia 1. Si dos palabras quedan igual de
    cerca, no se propone ninguna."""
    u = lexema.upper()
    if u in PALABRAS_RESERVADAS:
        return u
    cercanas = []
    for kw in PALABRAS_RESERVADAS:
        if kw == "SI":
            continue
        limite = 1 if len(kw) <= 5 else 2
        dist = distancia(u, kw)
        if dist <= limite:
            cercanas.append((dist, kw))
    cercanas.sort()
    if cercanas and (len(cercanas) == 1 or cercanas[0][0] < cercanas[1][0]):
        return cercanas[0][1]
    return None


def propuesta_palabra(lexema: str) -> Tuple[Tuple[str, str], ...]:
    """Propuesta para una palabra no reconocida (TR-E103)."""
    kw = palabra_reservada_parecida(lexema)
    if kw:
        return ((PALABRAS_RESERVADAS[kw], kw),)
    # Palabra reservada pegada a lo que sigue: 'SIautos' → SI autos, 'VERDE60s' → VERDE 60s
    for kw in PALABRAS_RESERVADAS:
        resto = lexema[len(kw):]
        if lexema.startswith(kw) and resto:
            lx = Lexer(resto)
            tokens = [t for t in lx.analizar()[0] if t.tipo != "FIN_ARCHIVO"]
            if len(tokens) == 1 and tokens[0].tipo in ("ID", "ENTERO", "TIEMPO") and tokens[0].lexema == resto:
                return ((PALABRAS_RESERVADAS[kw], kw), (tokens[0].tipo, resto))
    return ()


def propuesta_identificador(lexema: str) -> Tuple[Tuple[str, str], ...]:
    """Propuesta para un identificador con caracteres inválidos (TR-E105): sin acentos ni ñ
    y con _ en lugar de los demás caracteres ('mi-variable' → mi_variable, 'año' → ano)."""
    sin_acentos = "".join(c for c in unicodedata.normalize("NFKD", lexema) if not unicodedata.combining(c))
    propuesto = "".join(c if (c.isascii() and (c.isalnum() or c == "_")) else "_" for c in sin_acentos).lstrip("_")
    if propuesto and propuesto[0].islower() and len(propuesto) <= MAX_ID and \
            all(c.islower() or c.isdigit() or c == "_" for c in propuesto):
        return (("ID", propuesto),)
    return ()


def propuesta_numero(lexema: str) -> Tuple[Tuple[str, str], ...]:
    """Propuesta para un número mal formado (TR-E102): '60seg', '60S' → 60s. Un número con
    punto ('3.14') no tiene una corrección clara."""
    digitos = len(lexema) - len(lexema.lstrip("0123456789"))
    if 0 < digitos < len(lexema) and lexema[digitos] in "sS" and lexema[digitos:].isalpha():
        return (("TIEMPO", lexema[:digitos] + "s"),)
    return ()


def _mostrar(c: str) -> str:
    return f"'{c}'" if c.isprintable() else repr(c)


def _sugerencia_caracter(c: str) -> str:
    if c == ".":
        return "TRAFFIC solo admite números enteros (sin punto decimal)"
    if c == "\\":
        return 'la barra invertida solo se usa dentro de una cadena, por ejemplo "a\\tb"'
    if c == "*":
        return "los comentarios de bloque se escriben /* … */"
    return ("use solo letras sin acento, dígitos, operadores relacionales, # o /* */ para comentarios "
            'y comillas para cadenas')


def _sugerencia_identificador(lexema: str) -> str:
    if any(clase(c) == LETRA_NA for c in lexema):
        return "cambie las letras con acento o ñ por letras sin acento (por ejemplo, á → a)"
    propuesto = "".join(c if (c.isascii() and (c.isalnum() or c == "_")) else "_" for c in lexema).lstrip("_")
    if propuesto and propuesto[0].islower() and len(propuesto) <= MAX_ID and \
            all(c.islower() or c.isdigit() or c == "_" for c in propuesto):
        return f"un identificador solo lleva letras sin acento, dígitos y _; por ejemplo '{propuesto}'"
    return "un identificador empieza con minúscula y solo lleva letras sin acento, dígitos y _"


def analizar(fuente: str) -> Tuple[List[Token], List[Diagnostico]]:
    """Atajo: devuelve (tokens, errores) de un texto fuente TRAFFIC."""
    return Lexer(fuente).analizar()


# ---------------------------------------------------------------------------
# 5. Exportación del AFD a DOT (Graphviz)
# ---------------------------------------------------------------------------
_PALABRA = ["may", "min", "s", "díg", "_"]


def _etiqueta_clases(clases: List[str]) -> str:
    if len(clases) > 9:
        faltan = [c for c in NOMBRES_CLASE if c not in clases]
        return "cualquiera salvo " + ", ".join(faltan) if faltan else "cualquiera"
    if clases[:5] == _PALABRA:
        clases = ["may, min, s,\\ndíg, _"] + clases[5:]
    return ", ".join(clases)


def automata_dot() -> str:
    """El AFD en lenguaje DOT de Graphviz (`dot -Tpng automata.dot -o automata.png`)."""
    lineas = [
        "digraph AFD_TRAFFIC {",
        "  rankdir=LR;",
        "  nodesep=0.35; ranksep=0.9;",
        '  node [shape=circle, fontname="Helvetica", fontsize=11, width=0.95, fixedsize=true];',
        '  edge [fontname="Helvetica", fontsize=10];',
        '  inicio [shape=point, width=0.08];',
        "  inicio -> q0;",
    ]
    for q in range(len(DELTA)):
        forma = "doublecircle" if q in ACEPTACION else "circle"
        extra = ', color="#b91c1c", fontcolor="#b91c1c"' if q in ESTADOS_ERROR else ""
        nombre = (NOMBRES_ESTADO[q].replace("número mal formado", "mal\\nformado")
                  .replace("operador doble", "op. doble").replace("comentario de bloque", "/* … */")
                  .replace("comentario cerrado", "*/ cerrado").replace("cadena cerrada", "cadena\\ncerrada")
                  .replace("* en comentario", "* en\\ncoment.").replace("id inválido", "id\\ninválido"))
        lineas.append(f'  q{q} [shape={forma}, label="q{q}\\n{nombre}"{extra}];')
    for q, fila in enumerate(DELTA):
        por_destino = {}
        for c, d in enumerate(fila):
            if d is not None:
                por_destino.setdefault(d, []).append(NOMBRES_CLASE[c])
        for d, clases in por_destino.items():
            etiqueta = _etiqueta_clases(clases).replace("\\", "\\\\").replace("\\\\n", "\\n").replace('"', '\\"')
            lineas.append(f'  q{q} -> q{d} [label="{etiqueta}"];')
    lineas.append("}")
    return "\n".join(lineas) + "\n"
