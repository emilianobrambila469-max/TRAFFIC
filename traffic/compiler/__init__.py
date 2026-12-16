"""
Compilador de TRAFFIC.

Fases implementadas: 1 léxica (lexer.py), 2 sintáctica (gramatica.py, parser.py, derivacion.py), 3 semántica
(semantic.py, declaraciones.py). Fases pendientes: 4 código intermedio (ir.py),
5 optimización (optimizer.py), 6 código final (generator_python.py, generator_c.py).
"""

from .pipeline import Resultado, compilar

__all__ = ["compilar", "Resultado"]
