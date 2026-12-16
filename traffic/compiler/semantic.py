"""
TRAFFIC — Fase 3: análisis semántico (hito H4)

Recorre el AST aplicando las reglas S-01 a S-07 (Documentación técnica, sección 6.7)
con la tabla de declaraciones precargada (sección 7.3). Produce el AST anotado, la tabla de
declaraciones con los usos registrados y los diagnósticos:

    S-01  TR-E301  identificador no declarado: solo `autos` es sensor en la versión 1
    S-02  TR-E302  duración fuera de rango: 1 s ≤ d ≤ 3600 s
    S-03  TR-E303  entero fuera de rango: ≤ 2 147 483 647 (32 bits con signo)
    S-04  TR-W301  condición constante (siempre verdadera o siempre falsa)
    S-05  TR-W302  bloque SI vacío
    S-06  TR-W303  VERDE seguido directamente de ROJO (sin AMARILLO)
    S-07  TR-W304  dos bloques cuyas condiciones pueden cumplirse con el mismo valor de autos

TRAFFIC tiene dos tipos, entero y duración, y la gramática ya impide mezclarlos; por eso
la comprobación de tipos consiste en verificar que cada condición compare enteros con un
sensor declarado y que cada luz reciba una duración válida.

S-07 se resuelve con intervalos: cada condición sobre `autos` define un conjunto de valores
(autos > 40 es [41, ∞)) y dos conjuntos que se cruzan indican solapamiento.
"""

import difflib
import operator
from typing import Dict, List, Optional, Tuple

from .ast_nodes import BloqueSi, Condicion, Entero, Identificador, Luz, Programa
from .diagnostics import BOM, Diagnostico, ordenar
from .declaraciones import TablaDeclaraciones

MAX_ENTERO = 2_147_483_647
DURACION_MIN = 1
DURACION_MAX = 3600

OPERACIONES = {">": operator.gt, "<": operator.lt, ">=": operator.ge,
               "<=": operator.le, "==": operator.eq, "!=": operator.ne}
# «5 < autos» equivale a «autos > 5»: se invierte el operador al pasar el número a la derecha
ESPEJO = {">": "<", "<": ">", ">=": "<=", "<=": ">=", "==": "==", "!=": "!="}


# ---------------------------------------------------------------------------
# Conjuntos de valores de autos (unión de intervalos de enteros dentro de [0, ∞))
# ---------------------------------------------------------------------------
class Conjunto:
    """Unión de intervalos cerrados de enteros [a, b]; b = None significa ∞."""

    def __init__(self, intervalos: List[Tuple[int, Optional[int]]]):
        self.intervalos = [(a, b) for a, b in intervalos if b is None or a <= b]

    @classmethod
    def de_condicion(cls, operador: str, n: int) -> "Conjunto":
        """Valores de autos (≥ 0) que cumplen «autos <operador> n», con n ≥ 0."""
        if operador == ">":
            return cls([(n + 1, None)])
        if operador == ">=":
            return cls([(n, None)])
        if operador == "<":
            return cls([(0, n - 1)])
        if operador == "<=":
            return cls([(0, n)])
        if operador == "==":
            return cls([(n, n)])
        if operador == "!=":
            return cls([(0, n - 1), (n + 1, None)])
        raise ValueError(operador)

    @property
    def vacio(self) -> bool:
        return not self.intervalos

    @property
    def completo(self) -> bool:
        """True si son todos los valores posibles de autos: [0, ∞)."""
        return self.intervalos == [(0, None)]

    def se_cruza(self, otro: "Conjunto") -> bool:
        for a1, b1 in self.intervalos:
            for a2, b2 in otro.intervalos:
                inicio = max(a1, a2)
                fin = b1 if b2 is None else (b2 if b1 is None else min(b1, b2))
                if fin is None or inicio <= fin:
                    return True
        return False

    def __str__(self) -> str:
        if self.vacio:
            return "∅"
        return " ∪ ".join(f"[{a}, ∞)" if b is None else f"[{a}, {b}]" for a, b in self.intervalos)


# ---------------------------------------------------------------------------
# Analizador
# ---------------------------------------------------------------------------
class AnalizadorSemantico:
    def __init__(self, tabla: Optional[TablaDeclaraciones] = None, fuente: str = ""):
        self.tabla = tabla if tabla is not None else TablaDeclaraciones.precargada()
        self.diagnosticos: List[Diagnostico] = []
        self.anotaciones: Dict[object, str] = {}        # nodo del AST → anotación
        texto = fuente[1:] if fuente.startswith(BOM) else fuente
        self._lineas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    # --- recorrido -------------------------------------------------------------
    def analizar(self, prog: Programa) -> List[Diagnostico]:
        bloques: List[Tuple[BloqueSi, Conjunto]] = []
        luces_sueltas: List[Luz] = []            # luces seguidas fuera de bloque forman una secuencia
        for s in prog.sentencias:
            if isinstance(s, BloqueSi):
                self._secuencia(luces_sueltas)
                luces_sueltas = []
                conjunto = self._bloque(s)
                if conjunto is not None:
                    bloques.append((s, conjunto))
            else:
                self._luz(s)
                luces_sueltas.append(s)
        self._secuencia(luces_sueltas)
        self._solapamientos(bloques)
        self.diagnosticos = ordenar(self.diagnosticos)
        return self.diagnosticos

    def _bloque(self, b: BloqueSi) -> Optional[Conjunto]:
        conjunto = self._condicion(b.condicion) if b.condicion is not None else None
        for luz in b.luces:
            self._luz(luz)
        self._secuencia(b.luces)
        if not b.luces:                                                   # S-05
            self._diag("TR-W302", "bloque SI vacío: no emite ninguna luz", "SI", b.linea, b.columna,
                       "agregue las luces del bloque o bórrelo", "S-05")
            self.anotaciones[b] = "[bloque vacío]"
        return conjunto

    def _condicion(self, c: Condicion) -> Optional[Conjunto]:
        """Devuelve el conjunto de valores de autos que cumplen la condición, o None si la
        condición tiene un error o es constante (no participa en S-07)."""
        valida = all([self._operando(c.izquierdo), self._operando(c.derecho)])
        tipos = f"entero {c.operador} entero"
        if not valida:
            self.anotaciones[c] = f"[{tipos}: ERROR]"
            return None

        izq, der = c.izquierdo, c.derecho
        texto = self._texto_condicion(c)
        if isinstance(izq, Entero) and isinstance(der, Entero):            # S-04: dos constantes
            valor = OPERACIONES[c.operador](izq.valor, der.valor)
            self._constante(c, texto, valor, "compara dos números")
            return None
        if isinstance(izq, Identificador) and isinstance(der, Identificador):
            valor = OPERACIONES[c.operador](0, 0)                          # mismo sensor en ambos lados
            self._constante(c, texto, valor, f"compara {izq.nombre} consigo mismo")
            return None

        sensor, numero, operador = (izq, der, c.operador) if isinstance(izq, Identificador) \
            else (der, izq, ESPEJO[c.operador])
        conjunto = Conjunto.de_condicion(operador, numero.valor)
        if conjunto.vacio or conjunto.completo:                            # S-04: p. ej. autos < 0
            self._constante(c, texto, conjunto.completo, f"{sensor.nombre} nunca es negativo")
            return None
        self.anotaciones[c] = f"[{tipos} OK]  {sensor.nombre} ∈ {conjunto}"
        return conjunto

    def _operando(self, o) -> bool:
        if isinstance(o, Identificador):                                   # S-01
            simbolo = self.tabla.buscar(o.nombre)
            if simbolo is None or simbolo.categoria != "sensor":
                sensores = self.tabla.sensores()
                parecido = difflib.get_close_matches(o.nombre, sensores, n=1, cutoff=0.6)
                sugerencia = (f"¿quiso decir {parecido[0]}?" if parecido else
                              f"en la versión 1 el único sensor es {', '.join(sensores)}")
                self._diag("TR-E301", f"identificador no declarado '{o.nombre}': no es un sensor",
                           o.nombre, o.linea, o.columna, sugerencia, "S-01")
                self.anotaciones[o] = "[NO DECLARADO]"
                return False
            self.tabla.registrar_uso(o.nombre, o.linea, o.columna)
            self.anotaciones[o] = f"[{simbolo.categoria}, {simbolo.tipo}]"
            return True
        if o.valor > MAX_ENTERO:                                           # S-03
            self._diag("TR-E303", f"entero fuera de rango: {o.valor} (máximo {MAX_ENTERO})",
                       o.lexema or str(o.valor), o.linea, o.columna,
                       "los conteos deben caber en 32 bits con signo", "S-03")
            self.anotaciones[o] = "[FUERA DE RANGO]"
            return False
        return True

    def _constante(self, c: Condicion, texto: str, valor: bool, motivo: str) -> None:
        cual = "verdadera" if valor else "falsa"
        sugerencia = ("el bloque se ejecuta en todos los ciclos; si es intencional, escriba sus luces fuera del SI"
                      if valor else "el bloque nunca se ejecuta; revise el operador o el número")
        self._diag("TR-W301", f"condición siempre {cual}: {texto} ({motivo})", texto, c.linea, c.columna,
                   sugerencia, "S-04")
        self.anotaciones[c] = f"[entero {c.operador} entero OK]  siempre {cual}"

    def _luz(self, luz: Luz) -> None:
        self.tabla.registrar_uso(luz.color, luz.linea, luz.columna)
        s = luz.segundos
        if DURACION_MIN <= s <= DURACION_MAX:
            self.anotaciones[luz] = f"[duración {s} s OK]"
            return
        linea, columna = (luz.linea_tiempo, luz.columna_tiempo) if luz.linea_tiempo else (luz.linea, luz.columna)
        sugerencia = ("una luz debe durar al menos 1 s" if s < DURACION_MIN
                      else "una luz puede durar como máximo 3600 s (una hora)")
        self._diag("TR-E302", f"duración fuera de rango: {s} s (se permite de {DURACION_MIN} s a {DURACION_MAX} s)",
                   luz.lexema_tiempo or f"{s}s", linea, columna, sugerencia, "S-02")      # S-02
        self.anotaciones[luz] = f"[duración {s} s FUERA DE RANGO]"

    def _secuencia(self, luces: List[Luz]) -> None:
        for anterior, actual in zip(luces, luces[1:]):                     # S-06
            if anterior.color == "VERDE" and actual.color == "ROJO":
                self._diag("TR-W303", f"secuencia sin AMARILLO: ROJO justo después de VERDE (línea {anterior.linea})",
                           "ROJO", actual.linea, actual.columna,
                           "agregue AMARILLO entre VERDE y ROJO (advertencia orientativa)", "S-06")

    def _solapamientos(self, bloques: List[Tuple[BloqueSi, Conjunto]]) -> None:
        for j, (bj, cj) in enumerate(bloques):                            # S-07
            for bi, ci in bloques[:j]:
                if ci.se_cruza(cj):
                    self._diag("TR-W304",
                               f"condiciones solapadas: {ci} y {cj} (bloques de las líneas {bi.linea} y {bj.linea})",
                               "SI", bj.linea, bj.columna,
                               "con un mismo conteo se emitirán las luces de ambos bloques (sección 6.8); "
                               "si no es intencional, ajuste los límites", "S-07")

    # --- utilidades --------------------------------------------------------------
    def _texto_condicion(self, c: Condicion) -> str:
        """Texto de la condición tal como está escrita en el programa."""
        fin = c.derecho.columna - 1 + len(c.derecho.nombre if isinstance(c.derecho, Identificador)
                                           else (c.derecho.lexema or str(c.derecho.valor)))
        if 0 < c.linea <= len(self._lineas) and self._lineas[c.linea - 1]:
            return self._lineas[c.linea - 1][c.columna - 1:fin]
        izq = c.izquierdo.nombre if isinstance(c.izquierdo, Identificador) else str(c.izquierdo.valor)
        der = c.derecho.nombre if isinstance(c.derecho, Identificador) else str(c.derecho.valor)
        return f"{izq} {c.operador} {der}"

    def _diag(self, codigo, mensaje, lexema, linea, columna, sugerencia, regla) -> None:
        self.diagnosticos.append(Diagnostico(codigo, mensaje, lexema, linea, columna, sugerencia,
                                             regla, (), "semántica"))
