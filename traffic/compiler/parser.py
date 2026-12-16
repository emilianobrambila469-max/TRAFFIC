"""
TRAFFIC — Fase 2: analizador sintáctico (hito H3)

Analizador **descendente predictivo no recursivo** (LL(1) dirigido por tabla). En lugar de
un método por regla, usa una pila y la matriz predictiva M que se calcula a partir de los
conjuntos FIRST y FOLLOW de la gramática (gramatica.py). Los tokens se piden al analizador
léxico uno por uno con `siguiente_token()` (sección 7.1; Tema 4, p. 4).

Funcionamiento (un paso por acción; la lista de pasos es la «traza»):

    pila = [$, programa]          a = primer token
    repetir:
        X = cima de la pila
        si X es $ y a es $        → aceptar
        si X es un terminal:
            si X = a              → emparejar: sacar X y pedir el siguiente token
            si no                 → error
        si X es un no terminal:
            si M[X, a] = X → Y1…Yn → sacar X y meter Yn … Y1 (Y1 queda en la cima)
            si no                 → error

Cada producción aplicada agrega hijos al árbol de derivación (derivacion.py); al terminar,
del árbol se obtiene el AST (ast_nodes.py).

Gramática (BNF, producciones numeradas; ver gramatica.py):

    1  programa   → saltos sentencias
    2  saltos     → SALTO
    3  saltos     → ε
    4  sentencias → sentencia sentencias
    5  sentencias → ε
    6  sentencia  → bloque_si
    7  sentencia  → luz
    8  bloque_si  → KW_SI condicion SALTO luces KW_FIN SALTO
    9  luces      → luz luces
   10  luces      → ε
   11  luz        → color TIEMPO SALTO
12-14  color      → KW_VERDE | KW_AMARILLO | KW_ROJO
   15  condicion  → operando op_rel operando
16-21  op_rel     → OP_IGUAL | OP_DISTINTO | OP_MENOR_EQ | OP_MAYOR_EQ | OP_MENOR | OP_MAYOR
22-23  operando   → ID | ENTERO
   24  luces      → bloque_si luces        (producción de error: SI anidado, TR-E204)

Errores sintácticos:
    TR-E201  token esperado o inesperado (celda vacía de la matriz o terminal distinto)
    TR-E202  bloque SI sin FIN           (M[luces, $])
    TR-E203  FIN sin SI                  (M[sentencias, FIN])
    TR-E204  SI anidado                  (M[luces, SI]: producción de error 24)

Manejo de errores (DI-22): cada error se reporta con línea, columna, lo que se esperaba y,
cuando existe, una corrección de un solo token comprobada con la misma matriz
(«¿Quiso decir…?», recuperación por frase). Para continuar se usa el modo pánico con el
fin de línea (SALTO) como símbolo de sincronización: se descarta el resto de la línea y,
si la instrucción ya había empezado, se saca de la pila todo hasta el SALTO que la cierra.
Así se reporta un solo error por línea y no hay errores en cascada.

Tokens ERROR del analizador léxico (DI-24): ninguna celda los acepta. Si el léxico propone
qué se quiso escribir ('Verde' → VERDE, '=' → ==) y la matriz acepta esa propuesta en ese
punto, el parser reporta un error sintáctico («se encontró 'Verde', que no es una palabra
reservada») con su corrección, y continúa como si dijera VERDE (recuperación por frase): así
se revisa el resto de la línea y no se rompe la estructura de los bloques. Si no hay una
propuesta que encaje, no reporta nada nuevo (el léxico ya lo hizo) y descarta la línea.
"""

from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Tuple, Union

from .ast_nodes import BloqueSi, Condicion, Entero, Identificador, Luz, Programa
from .derivacion import NodoDerivacion
from .diagnostics import Diagnostico
from .gramatica import (FIN, INICIAL, PRODUCCIONES_DE_ERROR, SIMBOLO, MATRIZ, esperados, es_terminal,
                        terminal_de)
from .lexer import Lexer, Token
from .tokens import OPERADORES, PALABRAS_RESERVADAS

COLORES = {"KW_VERDE": "VERDE", "KW_AMARILLO": "AMARILLO", "KW_ROJO": "ROJO"}
NIVEL_PROGRAMA = ("programa", "saltos", "sentencias")     # filas que empiezan una instrucción
OPERADOR_DE = {tipo: op for op, tipo in OPERADORES.items()}


@dataclass(frozen=True)
class SaltoVirtual(Token):
    """SALTO que el parser agrega antes del fin de archivo si la última línea no termina
    en salto (DI-20). No está en el arreglo de tokens del léxico."""


@dataclass(frozen=True)
class TokenCorregido(Token):
    """Token que el parser pone en lugar de un token ERROR al recuperarse por frase
    ('Verde' → KW_VERDE). Tampoco está en el arreglo de tokens del léxico."""
    original: object = None          # el token ERROR
    indice_original: int = -1        # su posición en Parser.recibidos
    ancho: int = 0                   # cuánto ocupa en el texto original


def ancho(t: Token) -> int:
    return t.ancho if isinstance(t, TokenCorregido) else len(t.lexema)


QUE_NO_ES = {"ID": ("un identificador válido", "Identificador inválido"),
             "TIEMPO": ("una duración válida", "Duración mal escrita")}


def _que_no_es(tipo: str):
    if tipo.startswith("KW_"):
        return ("una palabra reservada", "Palabra reservada mal escrita")
    if tipo.startswith("OP_"):
        return ("un operador", "Operador mal escrito")
    return QUE_NO_ES[tipo]


@dataclass
class Paso:
    """Un renglón de la traza: la pila antes de la acción, el token actual y la acción."""
    numero: int
    pila: Tuple[str, ...]             # del fondo ($) a la cima
    entrada: int                      # índice del token actual en Parser.recibidos
    accion: str


@dataclass(eq=False)
class _Entrada:
    simbolo: str
    nodo: Optional[NodoDerivacion]


def describir(t: Token) -> str:
    """Cómo se nombra un token en un mensaje de error."""
    if isinstance(t, SaltoVirtual) or t.tipo == "FIN_ARCHIVO":
        return "fin del archivo"
    if t.tipo == "SALTO":
        return "fin de línea"
    return f"'{t.lexema}'"


def simbolo_token(t: Token) -> str:
    """Cómo se escribe un token en la traza (el símbolo terminal de la matriz)."""
    return SIMBOLO.get(terminal_de(t.tipo), t.tipo)


class Parser:
    def __init__(self, fuente_de_tokens: Union[Lexer, Iterable[Token]]):
        """Recibe el analizador léxico (lo normal) o una lista de tokens (útil en pruebas)."""
        if hasattr(fuente_de_tokens, "siguiente_token"):
            self._pedir: Callable[[], Token] = fuente_de_tokens.siguiente_token
        else:
            iterador = iter(fuente_de_tokens)
            self._pedir = lambda: next(iterador)
        self.errores: List[Diagnostico] = []
        self.errores_lexicos_vistos: List[Token] = []   # tokens ERROR que interrumpieron una regla
        self.lineas_descartadas: List[int] = []        # líneas cuya instrucción empezaba con un token ERROR
        self.recibidos: List[Token] = []               # tokens en el orden en que llegaron (+ SALTO virtual)
        self.descartados: List[Token] = []             # tokens que se saltaron al recuperarse
        self.corregidos: List[Token] = []              # tokens ERROR reemplazados por su propuesta
        self.por_correccion: List[Diagnostico] = []    # los errores sintácticos de esos reemplazos
        self.traza: List[Paso] = []
        self.arbol = NodoDerivacion(INICIAL)
        self.pila: List[_Entrada] = [_Entrada(FIN, None), _Entrada(INICIAL, self.arbol)]
        self.terminado = False
        self._pos = 0                                  # índice del token actual en `recibidos`
        self._traer()
        self.actual: Token = self.recibidos[0]         # un token de anticipación (LL(1))
        self._nueva_linea = True
        self._linea_empezada = False                   # ¿ya se emparejó algún token de esta línea?
        self._inicio_linea = 0                         # índice en `recibidos` del primer token de la línea
        self._pila_linea: Tuple[str, ...] = ()         # la pila al empezar la línea (para las correcciones)

    # --- entrada ------------------------------------------------------------------
    def _traer(self) -> None:
        """Pide un token al analizador léxico y lo agrega a `recibidos`."""
        if self.recibidos and self.recibidos[-1].tipo == "FIN_ARCHIVO":
            return
        t = self._pedir()
        if t.tipo == "FIN_ARCHIVO" and self.recibidos and self.recibidos[-1].tipo != "SALTO":
            self.recibidos.append(SaltoVirtual("SALTO", "", t.linea, t.columna))
        self.recibidos.append(t)

    def _mirar(self, k: int) -> Token:
        """El token que está k lugares después del actual (sin consumir nada). Solo se usa al
        recuperarse de un token ERROR; el análisis normal usa un solo token (LL(1))."""
        while len(self.recibidos) <= self._pos + k and self.recibidos[-1].tipo != "FIN_ARCHIVO":
            self._traer()
        return self.recibidos[min(self._pos + k, len(self.recibidos) - 1)]

    def _avanzar(self) -> Token:
        """Consume el token actual y pide el siguiente al analizador léxico."""
        t = self.actual
        if t.tipo != "FIN_ARCHIVO":
            self._pos += 1
            if self._pos == len(self.recibidos):
                self._traer()
            self.actual = self.recibidos[self._pos]
        if t.tipo == "SALTO":
            self._nueva_linea = True
        return t

    # --- la máquina predictiva ----------------------------------------------------------
    def _foto(self):
        """Estado antes de una acción: la pila y la posición del token actual."""
        return tuple(e.simbolo for e in self.pila), self._pos

    def _anotar(self, accion: str, foto=None) -> None:
        pila, entrada = foto or self._foto()
        self.traza.append(Paso(len(self.traza) + 1, pila, entrada, accion))

    def paso(self) -> None:
        """Ejecuta una acción del analizador (emparejar, expandir, aceptar o recuperarse)."""
        if self.terminado:
            return
        if self._nueva_linea:
            self._nueva_linea = False
            self._linea_empezada = False
            self._inicio_linea = self._pos
            self._pila_linea = tuple(e.simbolo for e in self.pila)
        cima = self.pila[-1]
        if self.actual.tipo == "ERROR" and self._se_puede_corregir():
            self._corregir(cima)
            return
        a = terminal_de(self.actual.tipo)
        if cima.simbolo == FIN:
            if a == FIN:
                self._anotar("aceptar")
                self.terminado = True
            else:
                self._error_general(cima)
            return
        if es_terminal(cima.simbolo):
            if cima.simbolo == a:
                self._anotar(f"emparejar {SIMBOLO[a]}")
                cima.nodo.token = self._avanzar()
                self.pila.pop()
                self._linea_empezada = self._linea_empezada or a != "SALTO"
            else:
                self._error_general(cima)
            return
        p = MATRIZ.get((cima.simbolo, a))
        if p is not None:
            self._anotar(f"M[{cima.simbolo}, {SIMBOLO[a]}] = {p.numero}:  {p.texto()}")
            self._expandir(p)
            return
        if (cima.simbolo, a) in PRODUCCIONES_DE_ERROR:
            self._si_anidado(cima, PRODUCCIONES_DE_ERROR[cima.simbolo, a])
        elif cima.simbolo == "luces" and a == FIN:
            self._si_sin_fin(cima)
        else:
            self._error_general(cima)

    def _expandir(self, p) -> None:
        cima = self.pila.pop()
        hijos = cima.nodo.expandir(p)
        for simbolo, nodo in reversed(list(zip(p.derecha, hijos))):
            self.pila.append(_Entrada(simbolo, nodo))

    def analizar(self) -> NodoDerivacion:
        """Ejecuta todos los pasos y devuelve el árbol de derivación."""
        while not self.terminado:
            self.paso()
        return self.arbol

    def programa(self) -> Programa:
        """Analiza el programa completo y devuelve el AST."""
        return construir_ast(self.analizar())

    def traza_filas(self, max_entrada: int = 8) -> List[tuple]:
        """La traza como tabla: paso, pila (cima a la derecha), entrada restante, acción y el
        token actual (para señalarlo en el programa)."""
        filas = []
        for p in self.traza:
            pila = " ".join(SIMBOLO.get(s, s) for s in p.pila)
            resto = [simbolo_token(t) for t in self.recibidos[p.entrada:]
                     if not (isinstance(t, TokenCorregido) and t.indice_original >= p.entrada)]
            if len(resto) > max_entrada:
                resto = resto[:max_entrada - 1] + ["…", resto[-1]]
            filas.append((p.numero, pila, " ".join(resto), p.accion, self.recibidos[p.entrada]))
        return filas

    # --- errores ----------------------------------------------------------------------
    def _diagnostico(self, codigo, mensaje, token, sugerencia, regla, categoria, correccion="") -> None:
        if token.tipo == "CADENA":
            sugerencia = "las cadenas se reconocen en el léxico, pero ninguna instrucción de la versión 1 las usa"
        lexema = "" if token.tipo in ("SALTO", "FIN_ARCHIVO") else token.lexema
        self.errores.append(Diagnostico(codigo, mensaje, lexema, token.linea, token.columna, sugerencia,
                                        regla, (), "sintáctica", categoria, correccion))

    def _si_anidado(self, cima: _Entrada, p) -> None:
        """M[luces, SI]: producción de error. Se reporta TR-E204 y se analiza el bloque interno
        completo, para que su FIN no cierre el de afuera; el AST lo descarta."""
        t = self.actual
        externo = cima.nodo.ancestro("bloque_si")
        linea = externo.hijos[0].token.linea
        self._diagnostico("TR-E204", f"SI anidado: el bloque de la línea {linea} sigue abierto", t,
                          f"cierre el bloque de la línea {linea} con FIN antes de abrir otro",
                          "M[luces, SI] = 24*", "SI anidado")
        self._anotar(f"M[luces, SI] = {p.numero}*:  {p.texto()}   (producción de error, TR-E204)")
        self._expandir(p)

    def _si_sin_fin(self, cima: _Entrada) -> None:
        """M[luces, $]: el archivo terminó con un bloque abierto (TR-E202). Se saca de la
        pila lo que faltaba del bloque (luces FIN salto) y se continúa."""
        foto = self._foto()
        bloque = cima.nodo.ancestro("bloque_si")
        si = bloque.hijos[0].token
        self._diagnostico("TR-E202", f"el bloque SI de la línea {si.linea} no tiene FIN", si,
                          "agregue FIN al terminar las luces del bloque", "M[luces, $]", "Bloque SI sin FIN")
        sacados = self._sacar_mientras(lambda e: e.nodo is not None and e.nodo.desciende_de(bloque))
        self._anotar(f"error TR-E202: se saca de la pila {' '.join(sacados)}", foto)

    # --- recuperación por frase de un token ERROR (DI-24) ------------------------------
    def _se_puede_corregir(self) -> bool:
        """¿La propuesta del léxico encaja aquí? Se comprueba con la matriz, junto con el token
        que sigue. Una palabra reservada se acepta aunque lo que sigue tenga otro error,
        porque define la estructura de la línea (SI, FIN o el color de una luz); igual un
        identificador demasiado largo, que sí es un identificador (su texto no cambia)."""
        t = self.actual
        if not t.propuesta:
            return False
        tipos = [tipo for tipo, _ in t.propuesta]
        pila = tuple(e.simbolo for e in self.pila)
        siguiente = self._mirar(1)
        if siguiente.tipo != "ERROR" and acepta(pila, tipos + [siguiente.tipo]):
            return True
        if tipos[0] == "KW_SI" and pila[-1] == "luces":
            return True                                      # 'Si' dentro de un bloque: SI anidado (24*)
        sin_cambio = " ".join(lexema for _, lexema in t.propuesta) == t.lexema
        return (tipos[0].startswith("KW_") or sin_cambio) and acepta(pila, tipos)

    def _corregir(self, cima: _Entrada) -> None:
        """Reemplaza el token ERROR por lo que se quiso escribir, reporta el error sintáctico
        con la línea corregida y continúa el análisis con los tokens corregidos."""
        t = self.actual
        foto = self._foto()
        self.errores_lexicos_vistos.append(t)
        self.corregidos.append(t)
        nuevos, desde = [], 0
        for tipo, lexema in t.propuesta:
            if len(t.propuesta) == 1:
                col, ocupa = t.columna, len(t.lexema)
            else:                                            # 'SIautos' → SI (col) + autos (col + 2)
                desde = t.lexema.index(lexema, desde)
                col, ocupa = t.columna + desde, len(lexema)
                desde += len(lexema)
            valor = (int(lexema) if tipo == "ENTERO" else int(lexema[:-1]) if tipo == "TIEMPO"
                     else lexema if tipo.startswith("OP_") else None)
            nuevos.append(TokenCorregido(tipo, lexema, t.linea, col, valor, (), None, (),
                                         t, self._pos, ocupa))
        self.recibidos[self._pos + 1:self._pos + 1] = nuevos
        while not self._linea_completa():                    # trae el resto de la línea (para mostrarla)
            pass
        propuesto = " ".join(lexema for _, lexema in t.propuesta)
        self._pos += 1
        self.actual = self.recibidos[self._pos]
        if propuesto == t.lexema:
            # El texto no cambia (identificador demasiado largo): el token sí es del tipo que
            # espera la gramática y el problema es solo léxico. Se continúa sin otro error.
            self._anotar(f"error léxico {t.error.codigo} ya reportado: se analiza como "
                         f"{simbolo_token(nuevos[0])}", foto)
            return
        _codigo, mensaje, _sug, _cat = self._explicar(cima, t)
        que, categoria = _que_no_es(nuevos[0].tipo)
        mensaje = f"{mensaje}, que no es {que}"
        correccion = self._correccion_completa(self._linea_actual(hasta_salto=True))
        regla = (f"M[{cima.simbolo}, ERROR]" if not es_terminal(cima.simbolo)
                 else f"emparejar {SIMBOLO.get(cima.simbolo, cima.simbolo)}")
        self._diagnostico("TR-E201", mensaje, t, f"se continúa el análisis como si dijera {propuesto}",
                          regla + " · recuperación por frase", categoria, correccion)
        self.por_correccion.append(self.errores[-1])
        self._anotar(f"error TR-E201 (léxico {t.error.codigo} {t.lexema!r}): recuperación por frase, "
                     f"se analiza como {propuesto}", foto)

    def _correccion_completa(self, linea: List[Token]) -> str:
        """La línea con el token ya corregido. Si todavía tiene otro error (como 'VERDDE 60',
        al que también le falta la s), se busca además la corrección de un token de ese otro
        error, para mostrar la línea completa arreglada; si no la hay, no se muestra."""
        tipos = [x.tipo for x in linea]
        if any(x.tipo == "ERROR" for x in linea):
            return ""
        if acepta(self._pila_linea, tipos):
            return _texto_corregido(linea, ("ninguna", -1, ""))
        k = max(i for i in range(len(tipos) + 1) if acepta(self._pila_linea, tipos[:i]))
        return corregir_linea(self._pila_linea, linea, k) if k < len(linea) else ""

    def _linea_completa(self) -> bool:
        """Trae un token más de la línea actual; True cuando ya llegó el SALTO."""
        i = self._pos
        while i < len(self.recibidos) and self.recibidos[i].tipo not in ("SALTO", "FIN_ARCHIVO"):
            i += 1
        if i < len(self.recibidos):
            return True
        self._traer()
        return False

    def _linea_actual(self, hasta_salto: bool = False) -> List[Token]:
        """Tokens de la línea actual (sin los ERROR ya corregidos, con sus reemplazos), hasta
        el token actual o, con `hasta_salto`, hasta el SALTO."""
        fin = self._pos + 1
        if hasta_salto:
            while self.recibidos[fin - 1].tipo not in ("SALTO", "FIN_ARCHIVO"):
                fin += 1
        corregidos = {id(x) for x in self.corregidos}
        return [x for x in self.recibidos[self._inicio_linea:fin] if id(x) not in corregidos]

    def _sacar_mientras(self, condicion) -> List[str]:
        sacados = []
        while len(self.pila) > 1 and condicion(self.pila[-1]):
            e = self.pila.pop()
            if e.nodo is not None and not e.nodo.hijos and e.nodo.token is None:
                e.nodo.estado = "falta" if es_terminal(e.simbolo) else "incompleto"
            sacados.append(SIMBOLO.get(e.simbolo, e.simbolo))
        return sacados

    def _error_general(self, cima: _Entrada) -> None:
        """Celda vacía o terminal distinto: reporta (salvo tokens ERROR) y se recupera en
        modo pánico hasta el fin de la línea."""
        t = self.actual
        foto = self._foto()
        al_inicio = not self._linea_empezada
        if t.tipo == "ERROR":
            self.errores_lexicos_vistos.append(t)            # ya reportado por el léxico
            if al_inicio:
                self.lineas_descartadas.append(t.linea)
        # Modo pánico, primera parte: descartar la entrada hasta el SALTO
        saltados = []
        while self.actual.tipo not in ("SALTO", "FIN_ARCHIVO"):
            saltados.append(self._avanzar())
        self.descartados.extend(saltados)
        linea = self._linea_actual()                          # la línea completa, hasta el SALTO
        if t.tipo != "ERROR":
            codigo, mensaje, sugerencia, categoria = self._explicar(cima, t)
            correccion = ""
            if codigo == "TR-E201" and not any(x.tipo == "ERROR" for x in linea):
                correccion = corregir_linea(self._pila_linea, linea, len(linea) - 1 - len(saltados))
            regla = (f"M[{cima.simbolo}, {simbolo_token(t)}]" if not es_terminal(cima.simbolo)
                     else f"emparejar {SIMBOLO.get(cima.simbolo, cima.simbolo)}")
            self._diagnostico(codigo, mensaje, t, sugerencia, regla, categoria, correccion)
        # Segunda parte: ajustar la pila
        if self.actual.tipo == "FIN_ARCHIVO":
            sacados = self._sacar_mientras(lambda e: e.simbolo != FIN and (e.simbolo, FIN) not in MATRIZ)
        elif al_inicio:
            sacados = []                                      # la línea no empezó: la pila queda igual
        else:
            # La instrucción ya había empezado: se saca de la pila lo que faltaba de ella,
            # hasta el SALTO que la cierra, que se empareja con el SALTO de la entrada.
            sacados = self._sacar_mientras(lambda e: e.simbolo != "SALTO")
            cierre = self.pila.pop()
            cierre.nodo.token = self.actual
            sacados.append("salto")
        quien = "error léxico ya reportado" if t.tipo == "ERROR" else f"error {self.errores[-1].codigo}"
        texto = f"{quien}: modo pánico, se descarta "
        texto += (" ".join(simbolo_token(x) for x in saltados) if saltados else "nada")
        texto += " hasta el fin de línea"
        if sacados:
            texto += f"; se saca de la pila {' '.join(sacados)}"
        self._anotar(texto, foto)
        if self.actual.tipo == "SALTO":
            self._avanzar()

    def _explicar(self, cima: _Entrada, t: Token):
        """Código, mensaje, sugerencia y categoría de un error según la celda de la matriz."""
        x = cima.simbolo
        encontrado = describir(t)
        if x in NIVEL_PROGRAMA:
            if t.tipo == "KW_FIN":
                return ("TR-E203", "FIN sin SI: no hay ningún bloque abierto que cerrar",
                        "borre este FIN o agregue antes la línea SI <condición>", "FIN sin SI")
            return ("TR-E201", f"se esperaba SI o una luz (VERDE, AMARILLO, ROJO); se encontró {encontrado}",
                    "cada línea empieza con SI, FIN o un color", "Instrucción inválida")
        if x == "luces":
            return ("TR-E201", f"se esperaba una luz (VERDE, AMARILLO, ROJO) o FIN; se encontró {encontrado}",
                    "dentro de un bloque solo van luces, una por línea", "Instrucción inválida en un bloque")
        if x in ("condicion", "operando"):
            if t.tipo == "TIEMPO":
                return ("TR-E201", f"se esperaba un sensor o un número; se encontró la duración {encontrado}",
                        "en la condición se comparan conteos de autos, sin unidad s", "Operando esperado")
            return ("TR-E201", f"se esperaba un sensor (identificador) o un número; se encontró {encontrado}",
                    "por ejemplo: SI autos > 40", "Operando esperado")
        if x == "op_rel":
            return ("TR-E201", f"se esperaba un operador relacional (>, <, >=, <=, ==, !=); se encontró {encontrado}",
                    "por ejemplo: SI autos > 40", "Operador relacional esperado")
        if x == "TIEMPO":
            color = cima.nodo.padre.hijos[0].hijos[0].token
            if t.tipo == "ENTERO":
                return ("TR-E201", f"se esperaba una duración; se encontró el número {encontrado}",
                        f"agregue la unidad s: {color.lexema} {t.lexema}s", "Duración esperada")
            return ("TR-E201", f"se esperaba una duración después de {color.lexema}; se encontró {encontrado}",
                    f"por ejemplo: {color.lexema} 30s", "Duración esperada")
        if x == "SALTO":
            padre = cima.nodo.padre
            if padre.simbolo == "luz":
                c, d = padre.hijos[0].hijos[0].token, padre.hijos[1].token
                contexto = f"después de {c.lexema} {d.lexema}"
            elif cima.nodo.indice == 2:
                return ("TR-E201", f"se esperaba fin de línea después de la condición; se encontró {encontrado}",
                        "escriba las luces del bloque en las líneas siguientes", "Fin de línea esperado")
            else:
                contexto = "después de FIN"
            return ("TR-E201", f"se esperaba fin de línea {contexto}; se encontró {encontrado}",
                    "escriba una sola instrucción por línea", "Fin de línea esperado")
        if x == FIN:
            return ("TR-E201", f"se esperaba el fin del archivo; se encontró {encontrado}",
                    "revise las últimas líneas del programa", "Instrucción inválida")
        lista = ", ".join(SIMBOLO[a] for a in (esperados(x) if not es_terminal(x) else [x]))
        return ("TR-E201", f"se esperaba {lista}; se encontró {encontrado}", "revise la línea", "Token inesperado")


# ---------------------------------------------------------------------------
# Recuperación por frase: «¿Quiso decir…?»
# ---------------------------------------------------------------------------
_EJEMPLO = {"ID": "autos", "ENTERO": "<n>", "TIEMPO": "<n>s", "SALTO": "\n"}
_EJEMPLO.update({t: w for w, t in PALABRAS_RESERVADAS.items()})
_EJEMPLO.update(OPERADOR_DE)
# Orden en que se prueban las inserciones: el operador más común primero
_ORDEN = ["OP_MAYOR", "OP_MENOR", "OP_MAYOR_EQ", "OP_MENOR_EQ", "OP_IGUAL", "OP_DISTINTO"]


def acepta(pila: Tuple[str, ...], tipos: List[str]) -> bool:
    """¿La matriz acepta esta secuencia de terminales empezando con esta pila? Se usa para
    comprobar una corrección: la línea corregida debe emparejarse completa, sin errores
    (las producciones de error no cuentan como válidas)."""
    pila = list(pila)
    i = 0
    while i < len(tipos):
        if not pila:
            return False
        x, a = pila[-1], terminal_de(tipos[i])
        if es_terminal(x) or x == FIN:
            if x != a:
                return False
            pila.pop()
            i += 1
            continue
        p = MATRIZ.get((x, a))
        if p is None:
            return False
        pila.pop()
        pila.extend(reversed(p.derecha))
    return True


def corregir_linea(pila: Tuple[str, ...], linea: List[Token], k: int) -> str:
    """Busca la corrección de un solo token más sencilla para la línea, en la posición k
    (el token donde se detectó el error), y la devuelve como texto; "" si no hay ninguna.

    Se prueban, en orden: cambiar el token por uno parecido (60 → 60s, 40s → 40,
    verde → VERDE), insertar uno de los terminales esperados, borrar el token y
    sustituirlo por uno esperado. Cada candidata se comprueba con la misma matriz."""
    if not linea or linea[-1].tipo != "SALTO" or not 0 <= k < len(linea):
        return ""
    original = [t.tipo for t in linea]
    t = linea[k]
    candidatas = []                                # (tipos, edición)
    if t.tipo == "ENTERO":
        candidatas.append(("TIEMPO", ("cambiar", k, t.lexema + "s")))
    if t.tipo == "TIEMPO":
        candidatas.append(("ENTERO", ("cambiar", k, t.lexema[:-1])))
    if t.tipo == "ID" and t.lexema.upper() in PALABRAS_RESERVADAS:
        candidatas.append((PALABRAS_RESERVADAS[t.lexema.upper()], ("cambiar", k, t.lexema.upper())))
    esperado = [a for a in _ORDEN + ["KW_SI", "KW_FIN", "KW_VERDE", "KW_AMARILLO", "KW_ROJO",
                                     "ID", "ENTERO", "TIEMPO", "SALTO"]
                if acepta(pila, original[:k] + [a])]
    if "ID" in esperado and "ENTERO" in esperado and k > 0 and original[k - 1].startswith("OP_"):
        esperado.remove("ID")                     # a la derecha del operador va el número: SI autos > <n>
    for tipo in esperado:
        candidatas.append(((None, tipo), ("insertar", k, _EJEMPLO.get(tipo, tipo))))
    if t.tipo != "SALTO":
        candidatas.append(((), ("borrar", k, "")))
        for tipo in esperado:
            if tipo != "SALTO":
                candidatas.append((tipo, ("cambiar", k, _EJEMPLO.get(tipo, tipo))))
    for nuevo, edicion in candidatas:
        tipos = list(original)
        if edicion[0] == "insertar":
            tipos.insert(k, nuevo[1])
        elif edicion[0] == "borrar":
            del tipos[k]
        else:
            tipos[k] = nuevo
        if acepta(pila, tipos):
            return _texto_corregido(linea, edicion)
    return ""


def _texto_corregido(linea: List[Token], edicion) -> str:
    """Reconstruye la línea con la corrección, respetando los espacios originales."""
    tipo, k, nuevo = edicion
    piezas = []                                # (texto, separación antes)
    for i, t in enumerate(linea):
        if t.tipo == "SALTO":
            break
        sep = "" if i == 0 else " " * max(1, t.columna - (linea[i - 1].columna + ancho(linea[i - 1])))
        if i == k and tipo == "insertar":
            piezas.append((nuevo, sep))
            sep = " "
        if i == k and tipo == "borrar":
            continue
        piezas.append((nuevo if (i == k and tipo == "cambiar") else t.lexema, sep))
    if tipo == "insertar" and k == len(linea) - 1:
        piezas.append((nuevo, " "))
    sangria = " " * (linea[0].columna - 1) if linea[0].tipo != "SALTO" else ""
    texto = sangria + "".join(sep + txt for txt, sep in piezas)
    # Un SALTO insertado parte la línea en dos, con la misma sangría
    return "\n".join(sangria + parte.strip() for parte in texto.split("\n")).rstrip()


# ---------------------------------------------------------------------------
# Del árbol de derivación al AST
# ---------------------------------------------------------------------------
def construir_ast(raiz: NodoDerivacion) -> Programa:
    """Recorre el árbol de derivación y conserva solo lo que importa para las fases
    siguientes. Las instrucciones incompletas se omiten; un bloque al que le faltó el FIN
    se conserva con `cerrado = False`; un SI anidado (producción de error) se descarta."""
    prog = Programa()
    n = raiz.hijos[1] if len(raiz.hijos) == 2 else None          # programa → saltos sentencias
    while n is not None and n.produccion is not None and n.produccion.numero == 4:
        s = _sentencia(n.hijos[0])
        if s is not None:
            prog.sentencias.append(s)
        n = n.hijos[1]
    return prog


def _sentencia(n: NodoDerivacion):
    if n.produccion is None:
        return None
    hijo = n.hijos[0]
    return _bloque(hijo) if hijo.simbolo == "bloque_si" else _luz(hijo)


def _bloque(n: NodoDerivacion) -> Optional[BloqueSi]:
    si, cond, _, luces, fin, _ = n.hijos
    bloque = BloqueSi(_condicion(cond), [], si.token.linea, si.token.columna, cerrado=fin.token is not None)
    while luces.produccion is not None and luces.produccion.numero in (9, 24):
        if luces.produccion.numero == 9:
            luz = _luz(luces.hijos[0])
            if luz is not None:
                bloque.luces.append(luz)
        luces = luces.hijos[1]
    return bloque


def _condicion(n: NodoDerivacion) -> Optional[Condicion]:
    if not n.completo:
        return None
    izq, op, der = (_operando(n.hijos[0]), n.hijos[1].hijos[0].token, _operando(n.hijos[2]))
    return Condicion(izq, op.valor, der, izq.linea, izq.columna)


def _operando(n: NodoDerivacion):
    t = n.hijos[0].token
    if t.tipo == "ID":
        return Identificador(t.lexema, t.linea, t.columna)
    return Entero(t.valor, t.linea, t.columna, t.lexema)


def _luz(n: NodoDerivacion) -> Optional[Luz]:
    if n.produccion is None:
        return None
    color, tiempo, _ = n.hijos
    if color.produccion is None or color.hijos[0].token is None or tiempo.token is None:
        return None
    c, t = color.hijos[0].token, tiempo.token
    return Luz(COLORES[c.tipo], t.valor, c.linea, c.columna, t.linea, t.columna, t.lexema)
