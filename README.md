# TRAFFIC

Compilador de **TRAFFIC**, un lenguaje de dominio específico en español para escribir reglas que deciden la secuencia de un semáforo según el conteo de vehículos. Es un proyecto académico de Lenguajes y Autómatas. TRAFFIC es solo una simulación: no controla semáforos reales.

```
# Reglas para la calle con obra   /* también hay comentarios de bloque */
SI autos > 40
    VERDE 60s
    AMARILLO 5s
    ROJO 30s
FIN
```

## Estado

| Fase | Hito | Estado |
|---|---|---|
| 1. Análisis léxico (AFD de 21 estados, tabla de tokens, arreglo de tokens, tabla de símbolos) | H2 | ✅ Terminada y mejorada |
| 2. Análisis sintáctico (predictivo LL(1) por tabla: FIRST/FOLLOW, matriz, árbol de derivación, AST) | H3 | ✅ Terminada y rehecha en 0.7 |
| 3. Análisis semántico y tabla de declaraciones | H4 | ✅ Terminada |
| 4–6. Código intermedio, optimización y código final | H5 | ⏳ Pendiente |
| Simulador y escenarios | H6 | ⏳ Pendiente |

El detalle está en [`docs/ESTADO_PROYECTO.md`](docs/ESTADO_PROYECTO.md).

## Requisitos

Python 3.10 o posterior, solo con la biblioteca estándar. Las pruebas usan `pytest` (`pip install pytest`).

Opcional: con `pip install -e .` se instala el comando `traffic`. Sin instalar nada, se usa `python -m traffic`.

## Ventana

- **Windows:** doble clic en `TRAFFIC.pyw` (o en `abrir_windows.bat`).
- **Mac:** doble clic en `abrir_mac.command`. La primera vez: clic derecho → Abrir.
- **Cualquier sistema:** `python TRAFFIC.pyw`

Escribe el programa a la izquierda o elige uno en **Ejemplos**. El análisis se hace mientras escribes.

- **Colores de los diagnósticos:** los errores léxicos se marcan en rojo, los sintácticos en naranja, los semánticos en morado y las advertencias en ámbar. Al pasar el mouse por encima se ven el código y la sugerencia.
- **Pestañas, una por fase:**
  - **Análisis léxico:**
    - **Tabla de tokens:** la tabla de referencia (Prioridad, Token, Patrón y Acción). No depende del programa.
    - **Símbolos de los patrones:** qué significa cada símbolo de la columna Patrón (`[a-z]`, `+`, `*`, `|`, `[^…]`, `(?!…)`…) y el alfabeto del autómata (sus 19 clases de caracteres).
    - **Arreglo de tokens:** los tokens que recibe el parser con sus atributos (tipo, código, lexema, línea, columna, valor y error) y, abajo, la secuencia por instrucción. Los errores van en rojo.
    - **Tabla de símbolos:** cada lexema encontrado: #, Lexema, Tipo de Token, Línea y Columna.
    - **Autómata:** la tabla δ; al elegir un token del arreglo se marca su recorrido.
  - **Análisis sintáctico:**
    - **Gramática:** las producciones numeradas y los conjuntos FIRST y FOLLOW.
    - **Matriz predictiva:** M[no terminal, token] con el número de producción.
    - **Traza:** la pila, la entrada y la acción de cada paso; los errores y recuperaciones en naranja.
    - **Árbol de derivación:** dibujado con nodos y líneas (o como lista), con la producción de cada nodo; al hacer clic en un nodo se marca en el programa lo que deriva. **Ventana grande** lo abre en una ventana propia.
    - **AST:** dibujado igual, con las anotaciones del análisis semántico (o parcial, si hubo errores).
  - **Análisis semántico:** la tabla de declaraciones (sensor `autos` y acciones de luz, con sus usos).
  - **Diagnósticos:** los errores del programa, con «¿Quiso decir…?» cuando hay corrección, y el catálogo de errores sintácticos. Una palabra reservada mal escrita (`Verde`, `Fin`) la reportan el léxico y el sintáctico; el sintáctico la corrige y sigue analizando la línea.
- **Semáforo de abajo:** verde si no hay errores ni advertencias, ámbar si solo hay advertencias y rojo si hay errores.

## Línea de comandos (Documentación técnica, sección 9.1)

```bash
python -m traffic ejemplos/validos/obra.trf                                  # todas las fases implementadas
python -m traffic inspeccionar ejemplos/validos/obra.trf --fase tokens [--recorrido]   # arreglo de tokens
python -m traffic inspeccionar ejemplos/errores/lexicos_seis_tipos.trf --fase simbolos # tabla de símbolos
python -m traffic inspeccionar ejemplos/validos/referencia.trf --fase traza      # pila del analizador
python -m traffic inspeccionar ejemplos/validos/referencia.trf --fase derivacion [--formato dot]
python -m traffic inspeccionar ejemplos/validos/referencia.trf --fase ast
python -m traffic inspeccionar ejemplos/validos/referencia.trf --fase ast-anotado
python -m traffic inspeccionar ejemplos/validos/referencia.trf --fase declaraciones
python -m traffic inspeccionar ejemplos/errores/semantica_varios.trf --fase errores
python -m traffic inspeccionar ejemplos/validos/obra.trf --fase ast --formato json
python -m traffic tabla-tokens [--formato markdown]                          # tabla de tokens
python -m traffic patrones [--formato markdown]                              # símbolos de los patrones y alfabeto
python -m traffic gramatica [--formato markdown]                             # gramática, FIRST/FOLLOW y matriz
python -m traffic automata [--formato dot]
python -m pytest                                                             # todas las pruebas
```

Códigos de salida:
- `0`: correcto, aunque haya advertencias.
- `1`: errores de compilación.
- `2`: error de uso o de archivo (TR-E001), o función todavía no implementada.

## Estructura (Documentación técnica, sección 5.3)

```
traffic/                      paquete de Python
  compiler/
    tokens.py                 tabla de tokens, códigos y estructura Token
    lexer.py                  fase 1: AFD, errores A–F, siguiente_token()
    tabla_simbolos.py         tabla de símbolos (lexemas encontrados por el léxico)
    gramatica.py              gramática LL(1), FIRST, FOLLOW y matriz predictiva
    parser.py                 fase 2: analizador predictivo por tabla (pila + matriz)
    derivacion.py             árbol de derivación
    ast_nodes.py              nodos del árbol
    declaraciones.py          tabla de declaraciones (análisis semántico)
    semantic.py               fase 3: reglas S-01 a S-07, AST anotado
    ir.py                     fase 4: TAC                         (H5, pendiente)
    optimizer.py              fase 5: optimización                (H5, pendiente)
    generator_python.py       fase 6: programa Python             (H5, pendiente)
    generator_c.py            fase 6: programa C, opcional        (H7, pendiente)
    diagnostics.py            clase Diagnostico y catálogo de códigos
    pipeline.py               une las fases: compilar()
    cli.py                    línea de comandos
  runtime/                    simulador, escenarios y reporte     (H6, pendiente)
  gui.py                      ventana
ejemplos/
  validos/                    compilan sin errores ni advertencias
  errores/                    un programa por cada error o advertencia
  esperados.json              diagnóstico esperado de cada programa de errores/
escenarios/                   CSV ciclo,autos para el simulador
tests/                        pruebas por fase, corpus y estructura
docs/
  especificacion_v1.md        el lenguaje tal como está implementado
  LEXER.md                    cómo funciona el analizador léxico, con ejemplos de ejecución
  PARSER.md                   cómo funciona el analizador sintáctico y el manejo de errores
  gramatica.md, derivacion_ejemplo.png
  DECISIONES.md               decisiones pendientes y de implementación
  ESTADO_PROYECTO.md          avance por hito y casos de prueba
  tabla_tokens.md, automata.dot, automata.png
  referencias/                material docente
TRAFFIC.pyw                   abre la ventana con doble clic
pyproject.toml
```

## Diagnósticos

| Fase | Errores (detienen la compilación) | Advertencias |
|---|---|---|
| Lectura | TR-E001 | |
| Léxica | TR-E101 a TR-E108 | |
| Sintáctica | TR-E201 a TR-E204 | |
| Semántica | TR-E301 a TR-E303 | TR-W301 a TR-W304 |

El catálogo completo está en [`docs/especificacion_v1.md`](docs/especificacion_v1.md#5-catálogo-de-diagnósticos). El analizador léxico se explica a detalle en [`docs/LEXER.md`](docs/LEXER.md) y el sintáctico en [`docs/PARSER.md`](docs/PARSER.md).

## Control de versiones

El plan pide historial en Git. Para empezarlo, desde esta carpeta:

```bash
git init
git add .
git commit -m "H2 a H4 y mejora del analizador léxico"
```
