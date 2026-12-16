"""
Nodos del árbol de sintaxis abstracta (AST) de TRAFFIC.

Cada nodo guarda su posición (línea y columna) en el programa fuente, para que las
fases siguientes puedan reportar diagnósticos en el lugar exacto.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Union


@dataclass(eq=False)
class Identificador:
    nombre: str
    linea: int
    columna: int


@dataclass(eq=False)
class Entero:
    valor: int
    linea: int
    columna: int
    lexema: str = ""       # texto original (puede tener ceros a la izquierda: 007)


Operando = Union[Identificador, Entero]


@dataclass(eq=False)
class Condicion:
    izquierdo: Operando
    operador: str          # >, <, >=, <=, ==, !=
    derecho: Operando
    linea: int             # posición del primer operando
    columna: int


@dataclass(eq=False)
class Luz:
    color: str             # "VERDE", "AMARILLO" o "ROJO"
    segundos: int
    linea: int             # posición del color
    columna: int
    linea_tiempo: int = 0  # posición de la duración (para TR-E302)
    columna_tiempo: int = 0
    lexema_tiempo: str = ""


@dataclass(eq=False)
class BloqueSi:
    condicion: Optional[Condicion]
    luces: List[Luz]
    linea: int             # posición de la palabra SI
    columna: int
    cerrado: bool = True   # False si faltó el FIN (TR-E202)


Sentencia = Union[BloqueSi, Luz]


@dataclass(eq=False)
class Programa:
    sentencias: List[Sentencia] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Recorrido y presentación
# ---------------------------------------------------------------------------
def etiqueta(nodo) -> str:
    """Texto de un nodo, con el formato de la sección 7.2 de la documentación."""
    if isinstance(nodo, Programa):
        return "PROGRAMA"
    if isinstance(nodo, BloqueSi):
        return f"BLOQUE_SI (línea {nodo.linea})" + ("" if nodo.cerrado else "  [sin FIN]")
    if isinstance(nodo, Condicion):
        return f"CONDICION {nodo.operador}"
    if isinstance(nodo, Luz):
        return f"LUZ {nodo.color} {nodo.segundos}s (línea {nodo.linea})"
    if isinstance(nodo, Identificador):
        return f"IDENTIFICADOR({nodo.nombre})"
    if isinstance(nodo, Entero):
        return f"ENTERO({nodo.valor})"
    raise TypeError(nodo)


def hijos(nodo) -> list:
    if isinstance(nodo, Programa):
        return list(nodo.sentencias)
    if isinstance(nodo, BloqueSi):
        return ([nodo.condicion] if nodo.condicion else []) + list(nodo.luces)
    if isinstance(nodo, Condicion):
        return [nodo.izquierdo, nodo.derecho]
    return []


def ast_texto(prog: Programa, anotar=None) -> str:
    """Árbol en texto. `anotar(nodo)` puede devolver una anotación para agregarla a la derecha
    (la usa el análisis semántico para el AST anotado)."""

    def texto(nodo):
        nota = anotar(nodo) if anotar else ""
        return etiqueta(nodo) + (f"   {nota}" if nota else "")

    lineas = [texto(prog)]

    def rec(nodo, prefijo, ultimo):
        lineas.append(prefijo + ("└── " if ultimo else "├── ") + texto(nodo))
        hs = hijos(nodo)
        for i, h in enumerate(hs):
            rec(h, prefijo + ("    " if ultimo else "│   "), i == len(hs) - 1)

    hs = hijos(prog)
    for i, h in enumerate(hs):
        rec(h, "", i == len(hs) - 1)
    return "\n".join(lineas) + "\n"


def ast_dict(nodo, anotar=None):
    """AST como diccionario (salida JSON). Con `anotar`, cada nodo lleva su anotación."""
    if isinstance(nodo, Programa):
        d = {"tipo": "PROGRAMA", "sentencias": [ast_dict(s, anotar) for s in nodo.sentencias]}
    elif isinstance(nodo, BloqueSi):
        d = {"tipo": "BLOQUE_SI", "linea": nodo.linea, "columna": nodo.columna, "cerrado": nodo.cerrado,
             "condicion": ast_dict(nodo.condicion, anotar) if nodo.condicion else None,
             "luces": [ast_dict(l, anotar) for l in nodo.luces]}
    elif isinstance(nodo, Condicion):
        d = {"tipo": "CONDICION", "operador": nodo.operador, "linea": nodo.linea, "columna": nodo.columna,
             "izquierdo": ast_dict(nodo.izquierdo, anotar), "derecho": ast_dict(nodo.derecho, anotar)}
    elif isinstance(nodo, Luz):
        d = {"tipo": "LUZ", "color": nodo.color, "segundos": nodo.segundos,
             "linea": nodo.linea, "columna": nodo.columna}
    elif isinstance(nodo, Identificador):
        d = {"tipo": "IDENTIFICADOR", "nombre": nodo.nombre, "linea": nodo.linea, "columna": nodo.columna}
    elif isinstance(nodo, Entero):
        d = {"tipo": "ENTERO", "valor": nodo.valor, "linea": nodo.linea, "columna": nodo.columna}
    else:
        raise TypeError(nodo)
    if anotar:
        nota = anotar(nodo)
        if nota:
            d["anotacion"] = nota
    return d
