"""
TRAFFIC — Tabla de símbolos (tabla dinámica del analizador léxico).

Se llena mientras el lexer avanza: cada token que se entrega, incluidos los tokens ERROR,
se anota en orden de aparición con su número (#), lexema, tipo de token (el nombre de la
columna Token de la tabla de tokens: KEYWORD_SI, IDENTIFICADOR…), línea y columna.
Los espacios, los comentarios y los saltos de línea no generan entradas; tampoco el fin
de archivo, que no es un lexema del programa.

No confundir con la tabla de tokens (tokens.py), que es estática y contiene las reglas, ni
con la tabla de declaraciones del análisis semántico (declaraciones.py).
"""

from dataclasses import dataclass
from typing import Iterator, List

NO_SE_REGISTRAN = frozenset({"SALTO", "FIN_ARCHIVO"})


@dataclass(frozen=True)
class EntradaSimbolo:
    numero: int          # «#»: posición dentro de la tabla, desde 1
    lexema: str          # texto original
    tipo_token: str      # nombre de la columna Token de la tabla de tokens (KEYWORD_SI, IDENTIFICADOR…)
    linea: int
    columna: int


class TablaSimbolos:
    def __init__(self):
        self._entradas: List[EntradaSimbolo] = []

    def anotar(self, token) -> None:
        """Agrega el token si es un lexema del programa (no SALTO ni FIN_ARCHIVO)."""
        if token.tipo in NO_SE_REGISTRAN:
            return
        self._entradas.append(EntradaSimbolo(len(self._entradas) + 1, token.lexema, token.nombre,
                                             token.linea, token.columna))

    def __iter__(self) -> Iterator[EntradaSimbolo]:
        return iter(self._entradas)

    def __len__(self) -> int:
        return len(self._entradas)

    def __getitem__(self, i) -> EntradaSimbolo:
        return self._entradas[i]

    def errores(self) -> List[EntradaSimbolo]:
        return [e for e in self._entradas if e.tipo_token == "ERROR"]

    # --- presentación ------------------------------------------------------------
    def texto(self) -> str:
        filas = [("#", "Lexema", "Tipo de Token", "Línea", "Columna")]
        for e in self._entradas:
            filas.append((str(e.numero), _ver(e.lexema), e.tipo_token, str(e.linea), str(e.columna)))
        anchos = [max(len(f[i]) for f in filas) for i in range(5)]
        out = []
        for n, f in enumerate(filas):
            out.append("  ".join(f[i].ljust(anchos[i]) for i in range(5)).rstrip())
            if n == 0:
                out.append("-" * (sum(anchos) + 8))
        return "\n".join(out) + "\n"

    def como_lista(self) -> list:
        return [{"numero": e.numero, "lexema": e.lexema, "tipo_token": e.tipo_token,
                 "linea": e.linea, "columna": e.columna} for e in self._entradas]


def _ver(lexema: str) -> str:
    """Un comentario sin cerrar puede ocupar varias líneas: se muestra en una sola."""
    una = lexema.replace("\r\n", "⏎").replace("\n", "⏎").replace("\r", "⏎")
    return una if len(una) <= 40 else una[:37] + "…"
