"""
Posición de los nodos para dibujar un árbol (árbol de derivación o AST) en la ventana.

No depende de tkinter, para poder probarlo sin pantalla. El acomodo es el clásico de los
libros: cada nivel del árbol va en un renglón, tan alto como su nodo más alto; las hojas
se reparten de izquierda a derecha sin encimarse; cada padre queda centrado sobre sus
hijos; y cada subárbol ocupa al menos el ancho de su propia etiqueta.
"""

from dataclasses import dataclass, field
from typing import Callable, Dict, List


@dataclass(eq=False)
class Caja:
    nodo: object
    x: float                  # centro
    y: float                  # centro
    ancho: float
    alto: float
    nivel: int
    hijos: List["Caja"] = field(default_factory=list)

    @property
    def izquierda(self) -> float:
        return self.x - self.ancho / 2

    @property
    def derecha(self) -> float:
        return self.x + self.ancho / 2


def acomodar(raiz, hijos: Callable[[object], list], medida: Callable[[object], tuple],
             separacion: float = 14, entre_niveles: float = 36, margen: float = 20) -> Dict[object, Caja]:
    """Devuelve la caja (posición y tamaño) de cada nodo.

    `hijos(nodo)` da la lista de hijos; `medida(nodo)` da (ancho, alto) de su etiqueta;
    `entre_niveles` es el espacio vertical libre entre un renglón y el siguiente."""
    tam = {}
    ancho_subarbol = {}
    alto_nivel: Dict[int, float] = {}

    def medir(n, nivel=0):
        tam[n] = medida(n)
        alto_nivel[nivel] = max(alto_nivel.get(nivel, 0), tam[n][1])
        hs = hijos(n)
        for h in hs:
            medir(h, nivel + 1)
        suma = sum(ancho_subarbol[h] for h in hs) + separacion * max(len(hs) - 1, 0)
        ancho_subarbol[n] = max(tam[n][0], suma)

    cajas: Dict[object, Caja] = {}
    centro_nivel: Dict[int, float] = {}

    def colocar(n, izquierda, nivel):
        hs = hijos(n)
        y = centro_nivel[nivel]
        if not hs:
            x = izquierda + ancho_subarbol[n] / 2
        else:
            suma = sum(ancho_subarbol[h] for h in hs) + separacion * (len(hs) - 1)
            cursor = izquierda + (ancho_subarbol[n] - suma) / 2
            for h in hs:
                colocar(h, cursor, nivel + 1)
                cursor += ancho_subarbol[h] + separacion
            x = (cajas[hs[0]].x + cajas[hs[-1]].x) / 2
        cajas[n] = Caja(n, x, y, tam[n][0], tam[n][1], nivel, [cajas[h] for h in hs])

    medir(raiz)
    arriba = margen
    for nivel in sorted(alto_nivel):
        centro_nivel[nivel] = arriba + alto_nivel[nivel] / 2
        arriba += alto_nivel[nivel] + entre_niveles
    colocar(raiz, margen, 0)
    return cajas


def tamano_total(cajas: Dict[object, Caja], margen: float = 20) -> tuple:
    """Ancho y alto del dibujo completo (para la región de desplazamiento)."""
    if not cajas:
        return (0, 0)
    return (max(c.derecha for c in cajas.values()) + margen,
            max(c.y + c.alto / 2 for c in cajas.values()) + margen)
