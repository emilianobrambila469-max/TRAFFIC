"""
Árbol de derivación (árbol sintáctico concreto) de TRAFFIC.

Lo construye el analizador predictivo mientras deriva el programa: cada vez que aplica una
producción A → X1 … Xn de la matriz, el nodo de A recibe un hijo por cada Xi (o una hoja ε
si la producción es vacía), y cada vez que empareja un terminal, la hoja de ese terminal
guarda el token. Así, leídas de izquierda a derecha, las hojas del árbol son exactamente
los tokens del programa (la «frontera» o el «producto» del árbol).

El AST (ast_nodes.py) se obtiene después a partir de este árbol, quitando lo que solo sirve
para la sintaxis: saltos de línea, listas recursivas, no terminales de un solo hijo…

Cuando hubo un error, el árbol queda parcial y lo indica:
    falta       un terminal que se sacó de la pila sin emparejarse
    incompleto  un no terminal que se sacó de la pila sin expandirse
    error       una producción de error (SI anidado)
"""

from dataclasses import dataclass, field
from typing import List, Optional

from .gramatica import EPSILON, SIMBOLO, Produccion, es_terminal


@dataclass(eq=False)
class NodoDerivacion:
    simbolo: str                                   # no terminal, terminal o ε
    padre: Optional["NodoDerivacion"] = None
    hijos: List["NodoDerivacion"] = field(default_factory=list)
    produccion: Optional[Produccion] = None        # la que se aplicó (no terminales)
    token: object = None                           # el token emparejado (terminales)
    estado: str = ""                               # "", "falta", "incompleto" o "error"

    @property
    def es_terminal(self) -> bool:
        return es_terminal(self.simbolo)

    def expandir(self, p: Produccion) -> List["NodoDerivacion"]:
        """Aplica la producción: crea los hijos (una hoja ε si la producción es vacía)."""
        self.produccion = p
        if p.error:
            self.estado = "error"
        if not p.derecha:
            self.hijos = [NodoDerivacion(EPSILON, self)]
            return []
        self.hijos = [NodoDerivacion(s, self) for s in p.derecha]
        return self.hijos

    def ancestro(self, simbolo: str) -> Optional["NodoDerivacion"]:
        n = self.padre
        while n is not None and n.simbolo != simbolo:
            n = n.padre
        return n

    def desciende_de(self, otro: "NodoDerivacion") -> bool:
        n = self
        while n is not None:
            if n is otro:
                return True
            n = n.padre
        return False

    @property
    def indice(self) -> int:
        return self.padre.hijos.index(self) if self.padre else 0

    @property
    def completo(self) -> bool:
        """¿Se derivó por completo (todas sus hojas emparejadas, sin errores)?"""
        if self.simbolo == EPSILON:
            return True
        if self.es_terminal:
            return self.token is not None
        return self.produccion is not None and not self.estado and all(h.completo for h in self.hijos)

    def hojas(self) -> List["NodoDerivacion"]:
        if not self.hijos:
            return [self]
        return [h for hijo in self.hijos for h in hijo.hojas()]

    def frontera(self) -> List[object]:
        """Tokens de las hojas, de izquierda a derecha (sin ε ni terminales faltantes)."""
        return [h.token for h in self.hojas() if h.token is not None]


def etiqueta(n: NodoDerivacion) -> str:
    if n.simbolo == EPSILON:
        return EPSILON
    if n.es_terminal:
        nombre = SIMBOLO.get(n.simbolo, n.simbolo)
        if n.token is None:
            return f"{nombre}  ⚠ falta"
        t = n.token
        if n.simbolo == "SALTO" and not t.lexema:
            return f"{nombre}  (virtual, fin del archivo)"
        if getattr(t, "original", None) is not None:
            return f"{nombre} '{t.lexema}'  ⚠ corregido de '{t.original.lexema}'  ({t.linea}:{t.columna})"
        lexema = "" if n.simbolo == "SALTO" or t.lexema in ("", nombre) else f" '{t.lexema}'"
        return f"{nombre}{lexema}  ({t.linea}:{t.columna})"
    texto = n.simbolo
    if n.produccion is not None:
        texto += f"  [{n.produccion.numero}]"
    if n.estado == "error":
        texto += "  ⚠ producción de error"
    elif n.estado == "incompleto":
        texto += "  ⚠ incompleto"
    return texto


def arbol_texto(raiz: NodoDerivacion) -> str:
    """Árbol en texto, con el número de producción aplicada en cada no terminal."""
    lineas = [etiqueta(raiz)]

    def rec(nodo, prefijo, ultimo):
        lineas.append(prefijo + ("└── " if ultimo else "├── ") + etiqueta(nodo))
        for i, h in enumerate(nodo.hijos):
            rec(h, prefijo + ("    " if ultimo else "│   "), i == len(nodo.hijos) - 1)

    for i, h in enumerate(raiz.hijos):
        rec(h, "", i == len(raiz.hijos) - 1)
    return "\n".join(lineas) + "\n"


def arbol_dict(n: NodoDerivacion) -> dict:
    d = {"simbolo": n.simbolo}
    if n.produccion is not None:
        d["produccion"] = n.produccion.numero
    if n.token is not None:
        d.update(lexema=n.token.lexema, linea=n.token.linea, columna=n.token.columna)
    if n.estado:
        d["estado"] = n.estado
    if n.hijos:
        d["hijos"] = [arbol_dict(h) for h in n.hijos]
    return d


def arbol_dot(raiz: NodoDerivacion) -> str:
    """Árbol en formato DOT de Graphviz (`dot -Tpng arbol.dot -o arbol.png`)."""
    out = ["digraph derivacion {", '  node [fontname="Helvetica", fontsize=11];', "  ordering=out;"]
    ids = {}

    def rec(n):
        ids[n] = f"n{len(ids)}"
        if n.simbolo == EPSILON:
            out.append(f'  {ids[n]} [label="ε", shape=plaintext, fontcolor="#6b7280"];')
        elif n.es_terminal:
            texto = SIMBOLO.get(n.simbolo, n.simbolo)
            if n.token is not None and n.token.lexema not in ("", texto) and n.simbolo != "SALTO":
                texto += "\\n" + n.token.lexema.replace("\\", "\\\\").replace('"', '\\"')
            corregido = getattr(n.token, "original", None) is not None
            if corregido:
                texto += "\\n(era " + n.token.original.lexema.replace('"', '\\"') + ")"
            color = "#fee2e2" if n.token is None else ("#fed7aa" if corregido else "#e0f2fe")
            out.append(f'  {ids[n]} [label="{texto}", shape=box, style="rounded,filled", fillcolor="{color}"];')
        else:
            color = "#fef3c7" if n.estado else "#ecfccb"
            numero = f" [{n.produccion.numero}]" if n.produccion else ""
            out.append(f'  {ids[n]} [label="{n.simbolo}{numero}", shape=ellipse, style=filled, fillcolor="{color}"];')
        for h in n.hijos:
            rec(h)
            out.append(f"  {ids[n]} -> {ids[h]};")

    rec(raiz)
    out.append("}")
    return "\n".join(out) + "\n"
