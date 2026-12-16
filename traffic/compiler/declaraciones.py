"""
Tabla de declaraciones de TRAFFIC (la tabla de la sección 7.3 de la Documentación técnica).

Se precarga antes del recorrido del AST con lo único que declara la versión 1: el sensor
`autos` y las tres acciones integradas VERDE, AMARILLO y ROJO. El análisis semántico la
consulta (¿es un sensor?, ¿de qué tipo?) y registra en ella cada uso (línea y columna).

No confundir con la tabla de símbolos (tabla_simbolos.py), que guarda todos los lexemas
que encontró el analizador léxico.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class Declaracion:
    nombre: str
    categoria: str          # "sensor" o "acción"
    tipo: str               # "entero" o "(duración) → luz"
    ambito: str             # "sensores" o "integrado"
    atributos: str
    usos: List[Tuple[int, int]] = field(default_factory=list)   # (línea, columna)


class TablaDeclaraciones:
    def __init__(self):
        self._simbolos: Dict[str, Declaracion] = {}

    @classmethod
    def precargada(cls) -> "TablaDeclaraciones":
        """Tabla de la sección 7.3."""
        t = cls()
        t.declarar(Declaracion("autos", "sensor", "entero", "sensores",
                               "Solo lectura; valor ≥ 0; lo asigna el simulador al inicio de cada ciclo"))
        t.declarar(Declaracion("VERDE", "acción", "(duración) → luz", "integrado", "Emite luz verde"))
        t.declarar(Declaracion("AMARILLO", "acción", "(duración) → luz", "integrado", "Emite luz amarilla"))
        t.declarar(Declaracion("ROJO", "acción", "(duración) → luz", "integrado", "Emite luz roja"))
        return t

    def declarar(self, simbolo: Declaracion) -> None:
        if simbolo.nombre in self._simbolos:
            raise ValueError(f"símbolo duplicado: {simbolo.nombre}")
        self._simbolos[simbolo.nombre] = simbolo

    def buscar(self, nombre: str) -> Optional[Declaracion]:
        return self._simbolos.get(nombre)

    def registrar_uso(self, nombre: str, linea: int, columna: int) -> None:
        self._simbolos[nombre].usos.append((linea, columna))

    def sensores(self) -> List[str]:
        return [s.nombre for s in self._simbolos.values() if s.categoria == "sensor"]

    def __iter__(self):
        return iter(self._simbolos.values())

    def __len__(self):
        return len(self._simbolos)

    # --- presentación ------------------------------------------------------------
    def texto(self) -> str:
        filas = [("Identificador", "Categoría", "Tipo", "Ámbito", "Usos (lín:col)", "Atributos")]
        for s in self:
            usos = ", ".join(f"{l}:{c}" for l, c in s.usos) or "—"
            filas.append((s.nombre, s.categoria, s.tipo, s.ambito, usos, s.atributos))
        anchos = [max(len(f[i]) for f in filas) for i in range(5)]
        out = []
        for n, f in enumerate(filas):
            out.append("  ".join(f[i].ljust(anchos[i]) for i in range(5)) + "  " + f[5])
            if n == 0:
                out.append("-" * (sum(anchos) + 2 * 5 + len(f[5])))
        return "\n".join(out) + "\n"

    def como_lista(self) -> list:
        return [{"identificador": s.nombre, "categoria": s.categoria, "tipo": s.tipo, "ambito": s.ambito,
                 "atributos": s.atributos, "usos": [{"linea": l, "columna": c} for l, c in s.usos]}
                for s in self]
