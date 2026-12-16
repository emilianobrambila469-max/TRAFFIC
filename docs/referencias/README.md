# Referencias

Coloca aquí el material docente y la bibliografía de la sección 14 de la Documentación técnica. Por ejemplo, los PDF de *Fases de un compilador* y del Tema 4, para que el repositorio tenga todo lo necesario para la revisión.

La matriz de trazabilidad del Anexo C relaciona cada concepto del material docente con su lugar en el código:

| Material docente | Dónde está en el código |
|---|---|
| Fases, pp. 2–3: tokens, expresiones regulares, autómata, errores léxicos | `traffic/compiler/lexer.py`, `docs/tabla_tokens.md`, `docs/automata.png` |
| Fases, pp. 4–5: gramática, AST, errores sintácticos | `traffic/compiler/parser.py`, `traffic/compiler/ast_nodes.py` |
| Fases, pp. 6–7: tipos, tabla de símbolos, funciones en la tabla | `traffic/compiler/semantic.py`, `traffic/compiler/declaraciones.py` |
| Fases, pp. 8–12: TAC, optimización, código final | `ir.py`, `optimizer.py`, `generator_python.py` (hito H5, pendiente) |
| Tema 4, p. 4: el parser pide tokens con `siguiente_token()` | `Lexer.siguiente_token()`; prueba `TokensBajoDemanda` |
| Tema 4, pp. 6–10: estructura del token, tabla de tokens, coincidencia más larga | `Token`, `TABLA_TOKENS`, `python -m traffic tabla-tokens` |
| Tema 4, pp. 12–14: errores léxicos, modo pánico, formato del mensaje | `Diagnostico.formatear()`; casos TC-02, TC-04 y TC-05 |
