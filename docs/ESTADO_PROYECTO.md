# Estado del proyecto

**Versión:** 0.8.1 · **Punto de revisión:** fases de análisis completas (H2 a H4), analizador léxico mejorado según su especificación (`docs/LEXER.md`) y analizador sintáctico predictivo por tabla con FIRST/FOLLOW, matriz predictiva, árbol de derivación y manejo de errores (`docs/PARSER.md`)

## Hitos (Documentación técnica, sección 10.1)

| Hito | Entregable | Estado | Evidencia |
|---|---|---|---|
| H0 | Documento de diseño | ✅ Hecho | Documentación técnica formal |
| H1 | Especificación congelada y corpus de ejemplos | ✅ Hecho para las fases 1 a 3 | `docs/especificacion_v1.md`, `ejemplos/` (6 válidos, 31 con diagnóstico esperado) |
| H2 | Analizador léxico, diagnósticos, `tabla-tokens` y `automata` | ✅ Hecho y ampliado en 0.5 y 0.6 | `compiler/lexer.py`, `tokens.py`, `tabla_simbolos.py`; TC-02 a TC-05 y TC-15 superados; errores A–F de la especificación del lexer |
| H3 | Analizador sintáctico y AST | ✅ Hecho y rehecho en 0.7 | `compiler/parser.py`, `gramatica.py`, `derivacion.py`: predictivo por tabla, traza, árbol de derivación, correcciones «¿Quiso decir…?»; TC-06 a TC-08 superados |
| H4 | Análisis semántico y tabla de declaraciones | ✅ Hecho | `compiler/semantic.py`, `compiler/declaraciones.py`; TC-09 a TC-11 (parte semántica) superados |
| H5 | TAC, optimizador, generador Python y comando `compilar` | ⏳ Pendiente | Módulos creados con su responsabilidad; lanzan `NotImplementedError` |
| H6 | Simulador y escenarios | ⏳ Pendiente | Escenarios CSV listos en `escenarios/` |
| H7 | Generador C (solo si la docente lo pide, D-01) | ⏳ Opcional | |
| H8 | Integración, manual de usuario y presentación | ⏳ Pendiente | |

## Pruebas

Se corren con `python -m pytest`, desde la raíz del proyecto. **212 pruebas, 1748 subcasos, todas superadas**:

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `tests/test_lexer.py` | 40 | Tabla δ (y que conserve la del Avance 2), 17 tokens del programa del avance, `siguiente_token()`, BOM y `\r\n`, coincidencia más larga, errores léxicos |
| `tests/test_lexer_especificacion.py` | 50 | Especificación del lexer: tabla de tokens, símbolos de los patrones y alfabeto, prioridades y patrones contra el AFD, reservadas frente a identificadores, máxima coincidencia, comentarios y cadenas, errores A–F con su recuperación, token ERROR y tabla de símbolos, mensajes, integración con el parser |
| `tests/test_arbol_layout.py` | 3 | Dibujo de los árboles: un renglón por nivel, sin nodos encimados, padres centrados, hijos en orden |
| `tests/test_gramatica.py` | 9 | FIRST y FOLLOW contra los calculados a mano, condiciones LL(1), celdas de la matriz |
| `tests/test_parser.py` | 54 | AST, tokens bajo demanda, TR-E201 a TR-E204, modo pánico, errores en cascada; traza, derivación por la izquierda, árbol de derivación, salto virtual, formato de mensajes, catálogo y correcciones comprobadas; palabras mal escritas corregidas por el sintáctico (DI-24) |
| `tests/test_semantic.py` | 23 | Tabla de declaraciones, reglas S-01 a S-07 con las posiciones del Anexo A.2, intervalos, AST anotado |
| `tests/test_corpus.py` | 5 | Cada programa de `ejemplos/errores/` contra `esperados.json`; los válidos sin diagnósticos; catálogo |
| `tests/test_cli.py` | 16 | Comandos de la sección 9.1, `patrones` y `gramatica`, fases `tokens`, `simbolos`, `traza`, `derivacion` y `declaraciones`, tokens en JSON, TR-E001 y códigos de salida |
| `tests/test_estructura.py` | 12 | Estructura de la sección 5.3; la especificación, `LEXER.md` y `PARSER.md` coinciden con el código; sin `eval` ni `exec` |

## Casos de prueba de la sección 11.1

| Caso | Resultado esperado | Estado |
|---|---|---|
| TC-01 | Programa de referencia: tokens, AST, tabla de símbolos (declaraciones), TAC y programa destino sin diagnósticos | 🟡 Parcial: tokens (33), AST y tabla sin diagnósticos; faltan el TAC y el programa destino (H5) |
| TC-02 | `SI autos > 4@0` → TR-E101 en 1:13 | ✅ |
| TC-03 | `60s`, `60` y `>=` por coincidencia más larga | ✅ |
| TC-04 | `VERDE 60seg` → TR-E102 sobre el lexema completo | ✅ |
| TC-05 | `Si autos > 40` → TR-E103 «¿quiso decir SI?» | ✅ |
| TC-06 | `SI` sin `FIN` → TR-E202 en la línea del `SI` | ✅ |
| TC-07 | `FIN` sin `SI` → TR-E203 | ✅ |
| TC-08 | `VERDE 60` → TR-E201 con la sugerencia de agregar `s` | ✅ |
| TC-09 | `SI velocidad > 40` → TR-E301 | ✅ |
| TC-10 | `ROJO 0s` → TR-E302 | ✅ |
| TC-11 | `SI 5 > 3` → TR-W301; en el TAC optimizado desaparece el salto | 🟡 TR-W301 ✅; la parte del TAC es de H5 |
| TC-12 | El TAC optimizado conserva las seis instrucciones `LUZ` | ⏳ H5 |
| TC-13 | Programa optimizado y sin optimizar con 200 escenarios: misma línea de tiempo | ⏳ H6 |
| TC-14 | Escenario con `autos` = -3 → TR-R102 | ⏳ H6 |
| TC-15 | Programa con BOM y `\r\n`: mismos tokens y posiciones | ✅ |
| TC-16 | `traffic compilar` no ejecuta; solo `traffic simular` ejecuta | ⏳ H6 |

## Lista del Anexo E (verificación previa a la entrega)

- [ ] El equipo aprobó o corrigió las propuestas I-01 a I-12 y las decisiones de implementación de `DECISIONES.md`.
- [ ] La docente respondió D-01 (código final) y D-02 (alcance del lenguaje).
- [x] La tabla de tokens, el AFD y la EBNF del documento coinciden con el código (prueba `test_estructura.py`).
- [ ] Los 16 casos de prueba pasan, ejecutados en Windows. Hoy pasan 10 completos (TC-02 a TC-10 y TC-15) y 2 en parte (TC-01 y TC-11); las pruebas se ejecutaron en Linux.
- [x] Cada programa erróneo del corpus produce exactamente su diagnóstico esperado.
- [ ] `traffic compilar --trazas` exporta las seis fases (H5).
- [ ] El programa del avance produce en simulación la tabla de 6.8 (H6).
- [ ] El programa optimizado y el no optimizado producen la misma línea de tiempo (H5, H6).
- [ ] Revisión de antecedentes (D-03).
- [ ] Manual de usuario y presentación con el aviso de que TRAFFIC es solo una simulación (H8).

## Qué revisar en este punto

1. **Decisiones de implementación:** las DI-01 a DI-24 de `docs/DECISIONES.md` se tomaron al implementar y necesitan el visto bueno del equipo. Las DI-11 a DI-17 son de la mejora del lexer: cadenas y comentarios de bloque, códigos TR-E105 a TR-E108, token ERROR y un cambio en dos celdas de la tabla δ del Avance 2. La DI-18 (0.6) registra los nombres nuevos de los tokens y de las tablas. Las DI-19 a DI-22 (0.7) son del analizador sintáctico: predictivo por tabla, salto virtual al final, formato de mensajes y estrategia de errores.
2. **Ventana o línea de comandos:** abrir los ejemplos y revisar los mensajes y las sugerencias.
3. **Pruebas en Windows:** correr `python -m pytest` en Windows; es un requisito del Anexo E.

## Siguiente paso: H5

Fases 4 a 6:
- **Código intermedio:** generar el TAC desde el AST anotado (`ir.py`).
- **Optimización:** optimizarlo sin cambiar las instrucciones `LUZ` (`optimizer.py`).
- **Código final:** generar el programa Python con `ciclo(autos)` (`generator_python.py`, contrato del Anexo B).
- **CLI:** activar `traffic compilar` con `--trazas`.
