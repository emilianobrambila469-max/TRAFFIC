"""
Diagnósticos del compilador TRAFFIC (Documentación técnica, sección 7.7).

Todas las fases reportan sus errores y advertencias con la misma clase `Diagnostico`:
código, fase, posición, mensaje y sugerencia. Los códigos TR-E detienen la compilación;
los TR-W son advertencias y no impiden generar código.
"""

from dataclasses import dataclass
from typing import Tuple

BOM = "﻿"          # marca que algunos editores de Windows ponen al inicio del archivo

# Catálogo completo de códigos (sección 7.7). Una prueba verifica que todo código emitido
# esté aquí y que docs/especificacion_v1.md los documente.
CATALOGO = {
    # código: (fase, descripción)
    "TR-E001": ("lectura", "archivo inaccesible, extensión distinta de .trf o no UTF-8"),
    "TR-E101": ("léxica", "carácter ilegal u operador incompleto"),
    "TR-E102": ("léxica", "número o duración mal formados"),
    "TR-E103": ("léxica", "palabra no reconocida"),
    "TR-E104": ("léxica", "identificador de más de 31 caracteres"),
    "TR-E105": ("léxica", "identificador con caracteres inválidos"),
    "TR-E106": ("léxica", "literal de cadena no cerrada"),
    "TR-E107": ("léxica", "comentario de bloque no cerrado"),
    "TR-E108": ("léxica", "secuencia de escape inválida"),
    "TR-E201": ("sintáctica", "token esperado o inesperado"),
    "TR-E202": ("sintáctica", "bloque SI sin FIN"),
    "TR-E203": ("sintáctica", "FIN sin SI"),
    "TR-E204": ("sintáctica", "SI anidado"),
    "TR-E301": ("semántica", "identificador no declarado (no es un sensor)"),
    "TR-E302": ("semántica", "duración fuera de rango (1 s a 3600 s)"),
    "TR-E303": ("semántica", "entero fuera de rango (32 bits con signo)"),
    "TR-W301": ("semántica", "condición constante (siempre verdadera o siempre falsa)"),
    "TR-W302": ("semántica", "bloque SI vacío"),
    "TR-W303": ("semántica", "secuencia sin AMARILLO entre VERDE y ROJO (orientativa)"),
    "TR-W304": ("semántica", "condiciones solapadas"),
    # Fases pendientes (hitos H5 y H6): se definen aquí para que el catálogo esté completo.
    "TR-E401": ("código final", "operación del TAC no admitida por el generador"),
    "TR-R101": ("simulación", "escenario inexistente, no UTF-8 o sin columnas ciclo,autos"),
    "TR-R102": ("simulación", "conteo que no es un entero no negativo"),
    "TR-R201": ("simulación", "no se puede escribir la salida o la ruta sale del directorio de trabajo"),
}


@dataclass(frozen=True)
class Diagnostico:
    """Error o advertencia de cualquier fase."""
    codigo: str
    mensaje: str
    lexema: str
    linea: int
    columna: int
    sugerencia: str
    estado: str                       # quién lo detectó: estado del AFD, regla de la gramática o regla S-xx
    recorrido: Tuple[int, ...] = ()   # estados del AFD (solo errores léxicos)
    fase: str = "léxica"
    categoria: str = ""               # tipo de error: «Carácter ilegal», «Duración esperada»…
    correccion: str = ""              # errores sintácticos: la línea corregida («¿Quiso decir…?»)

    @property
    def es_advertencia(self) -> bool:
        return self.codigo.startswith("TR-W")

    @property
    def es_error(self) -> bool:
        return not self.es_advertencia

    def formatear(self, fuente: str, archivo: str = "<entrada>") -> str:
        """Mensaje con la línea original y una marca bajo el lexema (inicio y extensión).

        Errores léxicos (formato de la especificación del lexer):

            Error léxico [línea 1, columna 13]: Carácter ilegal '@'
             --> SI autos > 4@0
                             ^
                 TR-E101 · sugerencia: …

        Errores sintácticos (formato del manejo de errores sintácticos):

            error: obra.trf:2:11: se esperaba una duración; se encontró el número '60' [TR-E201]
                VERDE 60
                      ^~
                ¿Quiso decir: VERDE 60s ?

        Errores semánticos (formato del Anexo A):

            obra.trf:2:11: error TR-E302 [fase semántica]: …
             2 |     VERDE 0s
               |           ^~
             sugerencia: …
        """
        if fuente.startswith(BOM):
            fuente = fuente[1:]
        lineas = fuente.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        # Un tabulador ocupa una columna, igual que en el analizador: se muestra como un espacio
        texto = (lineas[self.linea - 1] if 0 < self.linea <= len(lineas) else "").replace("\t", " ")
        # Solo se marca la parte del lexema que está en la primera línea (p. ej. un comentario sin cerrar)
        primera = self.lexema.replace("\r\n", "\n").replace("\r", "\n").split("\n")[0]
        largo = max(len(primera), 1)
        marca = "^" + "~" * (largo - 1)
        if self.fase == "léxica":
            return (
                f"Error léxico [línea {self.linea}, columna {self.columna}]: {self.mensaje}\n"
                f" --> {texto}\n"
                f"     {' ' * (self.columna - 1)}{marca}\n"
                f"     {self.codigo} · sugerencia: {self.sugerencia}"
            )
        if self.fase == "sintáctica":
            out = (f"error: {archivo}:{self.linea}:{self.columna}: {self.mensaje} [{self.codigo}]\n"
                   f"    {texto}\n"
                   f"    {' ' * (self.columna - 1)}{marca}\n")
            if "\n" in self.correccion:
                out += "    ¿Quiso decir?\n" + "\n".join(f"        {l}" for l in self.correccion.split("\n"))
            elif self.correccion:
                out += f"    ¿Quiso decir: {self.correccion.strip()} ?"
            else:
                out += f"    sugerencia: {self.sugerencia}"
            return out
        ancho = len(str(self.linea))
        tipo = "advertencia" if self.es_advertencia else "error"
        return (
            f"{archivo}:{self.linea}:{self.columna}: {tipo} {self.codigo} [fase {self.fase}]: {self.mensaje}\n"
            f" {self.linea} | {texto}\n"
            f" {' ' * ancho} | {' ' * (self.columna - 1)}{marca}\n"
            f" sugerencia: {self.sugerencia}"
        )


def ordenar(diagnosticos):
    """Orden de presentación: por línea y columna."""
    return sorted(diagnosticos, key=lambda d: (d.linea, d.columna))


# ---------------------------------------------------------------------------
# Catálogo de errores sintácticos (adaptado del catálogo de GameScript)
# ---------------------------------------------------------------------------
# TRAFFIC conserva los cuatro códigos de la Documentación técnica (TR-E201 a TR-E204); el
# TR-E201 se divide en categorías según la celda de la matriz que detecta el error, igual
# que el léxico divide sus errores en categorías. Cada ejemplo es un programa real: una
# prueba verifica que produce exactamente ese código y esa categoría, y la corrección.
@dataclass(frozen=True)
class ErrorSintactico:
    codigo: str
    categoria: str
    detecta: str          # celda de la matriz o terminal que no se pudo emparejar
    descripcion: str
    ejemplo: str          # programa (una o varias líneas)
    sugerencia: str


CATALOGO_SINTACTICO = (
    ErrorSintactico("TR-E201", "Instrucción inválida", "M[sentencias, a] vacía",
                    "La línea no empieza con SI, FIN ni un color.", "autos > 40",
                    "SI autos > 40"),
    ErrorSintactico("TR-E201", "Instrucción inválida en un bloque", "M[luces, a] vacía",
                    "Dentro de un bloque SI solo van luces y el FIN.", "SI autos > 40\n    60s\nFIN",
                    "VERDE 60s"),
    ErrorSintactico("TR-E201", "Operando esperado", "M[condicion, a] o M[operando, a] vacía",
                    "Falta el sensor o el número de la condición, o se escribió una duración.",
                    "SI autos > 40s\nFIN", "SI autos > 40"),
    ErrorSintactico("TR-E201", "Operador relacional esperado", "M[op_rel, a] vacía",
                    "Entre los dos operandos va ==, !=, <=, >=, < o >.", "SI autos 40\nFIN",
                    "SI autos > 40"),
    ErrorSintactico("TR-E201", "Duración esperada", "emparejar tiempo",
                    "Después del color va una duración con unidad s.", "VERDE 60", "VERDE 60s"),
    ErrorSintactico("TR-E201", "Fin de línea esperado", "emparejar salto",
                    "Sobra algo al final de la instrucción: va una sola por línea.", "VERDE 60s ROJO 30s",
                    "VERDE 60s\nROJO 30s"),
    ErrorSintactico("TR-E201", "Palabra reservada mal escrita", "token ERROR · recuperación por frase",
                    "Una palabra reservada mal escrita (error léxico). El sintáctico la corrige y sigue.",
                    "Si autos > 40\n    VERDE 60s\nFIN", "SI autos > 40"),
    ErrorSintactico("TR-E201", "Operador mal escrito", "token ERROR · recuperación por frase",
                    "Un = o ! solo (error léxico) donde va un operador relacional.", "SI autos = 40\nFIN",
                    "SI autos == 40"),
    ErrorSintactico("TR-E201", "Duración mal escrita", "token ERROR · recuperación por frase",
                    "Una duración con otra unidad (error léxico) donde va una duración.", "VERDE 60seg",
                    "VERDE 60s"),
    ErrorSintactico("TR-E201", "Identificador inválido", "token ERROR · recuperación por frase",
                    "Un identificador con guion, acento o ñ (error léxico) donde va un sensor.",
                    "SI mi-variable > 40\nFIN", "SI mi_variable > 40"),
    ErrorSintactico("TR-E202", "Bloque SI sin FIN", "M[luces, $] vacía",
                    "El archivo terminó con un bloque SI abierto.", "SI autos > 40\n    VERDE 60s",
                    "agregue FIN al terminar las luces del bloque"),
    ErrorSintactico("TR-E203", "FIN sin SI", "M[sentencias, FIN] vacía",
                    "Hay un FIN sin un bloque SI abierto.", "VERDE 60s\nFIN",
                    "borre este FIN o agregue antes la línea SI <condición>"),
    ErrorSintactico("TR-E204", "SI anidado", "M[luces, SI] = 24* (producción de error)",
                    "Se abrió un SI dentro de otro; la versión 1 no admite bloques anidados.",
                    "SI autos > 40\n    SI autos > 80\n    FIN\nFIN",
                    "cierre el primer bloque con FIN antes de abrir otro"),
)

# Errores del catálogo de GameScript que no pueden ocurrir en TRAFFIC, porque el lenguaje no
# tiene esas construcciones.
NO_APLICA_SINTACTICO = (
    "Llaves y paréntesis sin abrir o sin cerrar: los bloques van de SI a FIN",
    "Punto y coma o coma faltantes: cada instrucción termina con el fin de línea",
    "END faltante, ELSE sin IF, WHILE mal formado: solo existe SI … FIN",
    "Declaraciones incompletas: en la versión 1 no se declara nada (autos ya existe)",
    "Expresiones aritméticas o lógicas: la condición compara solo dos operandos",
    "Funciones, return, switch, for, clases, arreglos: no existen en el lenguaje",
)
