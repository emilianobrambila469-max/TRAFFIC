"""
Orquestación de las fases del compilador TRAFFIC.

    fuente ──► Fase 1 léxica ──► Fase 2 sintáctica ──► Fase 3 semántica ──► (H5: TAC, optimización, código)
               (arreglo de tokens, (traza de la pila,   (tabla de declaraciones,
                tabla de símbolos)  árbol de derivación, AST anotado)
                                    AST)

El analizador sintáctico conduce el proceso: pide cada token al léxico cuando lo necesita.
La fase semántica se ejecuta solo si las fases 1 y 2 terminaron sin errores, porque sus
reglas necesitan un AST completo.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .ast_nodes import Programa
from .derivacion import NodoDerivacion
from .diagnostics import Diagnostico, ordenar
from .lexer import Lexer, Token
from .parser import Parser
from .semantic import AnalizadorSemantico
from .declaraciones import TablaDeclaraciones
from .tabla_simbolos import TablaSimbolos


@dataclass
class Resultado:
    fuente: str
    tokens: List[Token]
    ast: Programa
    diagnosticos: List[Diagnostico]                 # errores y advertencias de todas las fases, por posición
    declaraciones: Optional[TablaDeclaraciones] = None   # None si la fase semántica no se ejecutó
    anotaciones: Dict[object, str] = field(default_factory=dict)
    tabla_simbolos: Optional[TablaSimbolos] = None  # lexemas encontrados por el analizador léxico
    comentarios: List[tuple] = field(default_factory=list)   # (línea, columna, texto) descartados
    derivacion: Optional[NodoDerivacion] = None     # árbol de derivación del analizador predictivo
    traza: List[tuple] = field(default_factory=list)          # (paso, pila, entrada, acción, token)

    @property
    def errores(self) -> List[Diagnostico]:
        """Diagnósticos TR-E: impiden generar código."""
        return [d for d in self.diagnosticos if d.es_error]

    @property
    def advertencias(self) -> List[Diagnostico]:
        """Diagnósticos TR-W: no impiden generar código."""
        return [d for d in self.diagnosticos if d.es_advertencia]

    @property
    def semantica_ejecutada(self) -> bool:
        return self.declaraciones is not None

    def de_fase(self, fase: str) -> List[Diagnostico]:
        return [d for d in self.diagnosticos if d.fase == fase]

    def anotacion(self, nodo) -> str:
        return self.anotaciones.get(nodo, "")


def _sin_cascada(tokens: List[Token], err_lex: List[Diagnostico], err_sin: List[Diagnostico],
                 lineas_descartadas: List[int], corregidos: List[Token] = (),
                 por_correccion: List[Diagnostico] = ()) -> List[Diagnostico]:
    """Quita los errores sintácticos que son consecuencia de un error léxico (sin cascada).

    Un token ERROR solo produce un error sintáctico cuando el parser lo pudo corregir con la
    propuesta del léxico (DI-24); esos se conservan siempre. Quedan dos consecuencias
    indirectas de los demás tokens ERROR, que se omiten aquí:

      1. Otro error sintáctico en una línea que tiene un error léxico sin corregir, p. ej. en
         «VERDE 1@5s» el parser ve el ENTERO 1 donde esperaba una duración. Si todos los
         errores léxicos de la línea se corrigieron, la línea se analizó completa y sus otros
         errores sintácticos son reales: se conservan.
      2. Una línea descartada por empezar con un error léxico pudo ser un SI o un FIN
         (bien o mal escrito: «= SI …», «Si autos > 40», «Fin»). Cada línea descartada que
         empezaba con SI absorbe un TR-E203 (FIN sin SI) posterior, el más cercano; cada una
         que empezaba con FIN absorbe un TR-E202 (SI sin FIN) de un bloque abierto antes y
         un TR-E204 (SI anidado) posterior: ese FIN habría cerrado el bloque.
    """
    resueltos = {id(t.error) for t in corregidos}
    lineas_con_error = {e.linea for e in err_lex if id(e) not in resueltos}
    propios = {id(e) for e in por_correccion}

    def empezaba_con(linea, palabra):
        """¿La instrucción descartada empezaba con SI/FIN? Se miran los tokens ERROR iniciales
        (un «Si» o «Fin» mal escrito) y el primer token válido después de ellos."""
        for t in (t for t in tokens if t.linea == linea and t.tipo not in ("SALTO", "FIN_ARCHIVO")):
            if t.tipo != "ERROR":
                return t.tipo == f"KW_{palabra}"
            if t.lexema.upper().startswith(palabra):
                return True
        return False

    descartadas = sorted(set(lineas_descartadas))
    con_si = [l for l in descartadas if empezaba_con(l, "SI")]
    con_fin = [l for l in descartadas if empezaba_con(l, "FIN")]
    usadas_si, usadas_fin, usadas_fin_204 = set(), set(), set()
    quedan = []
    for e in err_sin:
        if id(e) in propios:
            quedan.append(e)
            continue
        if e.linea in lineas_con_error:
            continue
        if e.codigo == "TR-E203":
            antes = [l for l in con_si if l < e.linea and l not in usadas_si]
            if antes:
                usadas_si.add(antes[-1])
                continue
        if e.codigo == "TR-E202":
            despues = [l for l in con_fin if l > e.linea and l not in usadas_fin]
            if despues:
                usadas_fin.add(despues[0])
                continue
        if e.codigo == "TR-E204":
            antes = [l for l in con_fin if l < e.linea and l not in usadas_fin_204]
            if antes:
                usadas_fin_204.add(antes[-1])
                continue
        quedan.append(e)
    return quedan


def compilar(fuente: str) -> Resultado:
    """Ejecuta las fases implementadas (1 a 3) sobre el texto de un programa TRAFFIC."""
    lexer = Lexer(fuente)
    parser = Parser(lexer)                  # el parser pide los tokens con lexer.siguiente_token()
    ast = parser.programa()

    diagnosticos = lexer.errores + _sin_cascada(lexer.tokens, lexer.errores, parser.errores,
                                                 parser.lineas_descartadas, parser.corregidos,
                                                 parser.por_correccion)
    resultado = Resultado(fuente, lexer.tokens, ast, [], tabla_simbolos=lexer.tabla_simbolos,
                          comentarios=lexer.comentarios, derivacion=parser.arbol,
                          traza=parser.traza_filas())

    if not diagnosticos:
        semantica = AnalizadorSemantico(fuente=fuente)
        diagnosticos = semantica.analizar(ast)
        resultado.declaraciones = semantica.tabla
        resultado.anotaciones = semantica.anotaciones

    resultado.diagnosticos = ordenar(diagnosticos)
    return resultado
