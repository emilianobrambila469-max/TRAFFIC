# Analizador léxico de TRAFFIC

Este documento explica cómo se implementó la especificación de mejora del lexer sobre la arquitectura existente del proyecto. Responde a los ocho puntos de su «Entrega esperada».

La tabla de tokens y la tabla δ de este documento se generan desde el código, y los ejemplos son salidas reales del programa. La prueba `tests/test_estructura.py` verifica que las tablas sigan coincidiendo.

## Resumen

El proyecto ya tenía un lexer basado en un AFD con tabla de transiciones, con tabla de tokens, máxima coincidencia, modo pánico y entrega de tokens bajo demanda al parser (`siguiente_token()`). La mejora conserva ese diseño y agrega lo que faltaba:

- **Tabla de tokens de referencia:** cuatro columnas, como en el formato acordado: Prioridad, Token, Patrón (Expresión Regular) y Acción. Las reglas de error tienen la menor prioridad.
- **Arreglo de tokens con atributos:** tipo, código, lexema, línea, columna, valor y error de cada token entregado.
- **Tabla de símbolos:** la «tabla dinámica» de la especificación: `#`, Lexema, Tipo de Token, Línea y Columna.
- **Token `ERROR` en el flujo:** cada error léxico es un token que llega al parser y queda en la tabla de símbolos, con su categoría, descripción y posición.
- **Seis tipos de error (A–F):** cada uno con su propio AFD de error y su propia recuperación. Para B, E y F se agregaron al léxico las cadenas y los comentarios `/* */` (decisión del equipo; la gramática no cambia).
- **Formato nuevo para los mensajes léxicos.**
- **Integración mínima con el parser:** reconoce los tokens ERROR, no los duplica y se recupera.

El lenguaje de implementación (Python) y la estructura de carpetas no cambiaron.

## 1. Archivos modificados

| Archivo | Cambio |
|---|---|
| `traffic/compiler/tokens.py` | **Nuevo.** Tabla de tokens (`TABLA_TOKENS`), códigos numéricos (`CODIGOS`) y estructura `Token` |
| `traffic/compiler/tabla_simbolos.py` | **Nuevo.** Tabla de símbolos del léxico (`TablaSimbolos`) |
| `traffic/compiler/declaraciones.py` | Antes `symbols.py`: tabla del análisis semántico, ahora `TablaDeclaraciones` |
| `traffic/compiler/lexer.py` | AFD ampliado (19 clases, 21 estados), AFD de escapes, token ERROR, cola de tokens y clasificación por prioridad de la tabla |
| `traffic/compiler/diagnostics.py` | Códigos TR-E105 a TR-E108, campo `categoria` y formato nuevo de los mensajes léxicos |
| `traffic/compiler/parser.py` | Regla `op_rel` para los seis operadores; reconoce los tokens ERROR: no los reporta otra vez y descarta la línea |
| `traffic/compiler/pipeline.py` | Expone la tabla de símbolos, la tabla de declaraciones y los comentarios; regla anticascada actualizada (DI-02) |
| `traffic/compiler/cli.py` | Tabla de tokens de cuatro columnas, arreglo de tokens con atributos y fases `simbolos` y `declaraciones` |
| `traffic/gui.py` | Pestañas **Tabla de tokens**, **Arreglo de tokens**, **Tabla de símbolos** y **Declaraciones**; filas ERROR en rojo |
| `tests/test_lexer_especificacion.py` | **Nuevo.** Pruebas que cubren la sección 8 de la especificación |
| `tests/test_lexer.py`, `tests/test_cli.py`, … | Actualizadas por los cambios intencionales |
| `ejemplos/errores/` y `esperados.json` | 8 programas nuevos con su diagnóstico esperado |
| `docs/` | Esta guía, la tabla de tokens, el AFD (DOT y PNG) y la especificación regenerados |

## 2. Cómo funciona

```
 texto ─► AFD (tabla δ) ─► estado final ─► reglas de ese estado, por prioridad ─► acción
                                                                                   ├ return X   → token válido de tipo X
                                                                                   ├ descartar  → nada (blancos, comentarios)
                                                                                   └ return ERROR → token ERROR + diagnóstico
 cada token entregado ─► arreglo de tokens (orden de aparición) ─► tabla de símbolos (si es un lexema)
 el parser pide cada token con siguiente_token()
```

1. **Lectura:** `Lexer._reconocer()` avanza por la tabla δ mientras exista transición. Así obtiene la coincidencia más larga, sin retroceder.
2. **Acción:** donde se detiene, `_accion()` ejecuta la acción de la regla que corresponde a ese estado. En q1 terminan varias reglas (palabras reservadas, IDENTIFICADOR, TR-E103 y TR-E104), y `_clasificar_palabra()` las prueba **en el orden de prioridad de la tabla**. Por eso `SI` es KEYWORD_SI y no IDENTIFICADOR. En q9 terminan los cuatro operadores dobles y la regla que coincide con el lexema da el tipo (`>=` → OP_MAYOR_EQ).
3. **Entrega:** una cadena puede producir varios tokens (la CADENA y un ERROR por cada escape inválido). Por eso el lexer usa una cola interna, y `siguiente_token()` entrega de uno en uno, en orden.

## 3. Tabla de tokens (referencia)

Tabla estática, solo de referencia: no depende del programa, así que no tiene línea, columna ni recorrido del autómata. La columna **Token** es el nombre de la regla (y el *Tipo de Token* de la tabla de símbolos); la columna **Acción** dice qué tipo de token recibe el analizador sintáctico.

| Prioridad | Token | Patrón (Expresión Regular) | Acción |
|---|---|---|---|
| 1 | KEYWORD_SI | `SI` | return KW_SI |
| 1 | KEYWORD_FIN | `FIN` | return KW_FIN |
| 1 | KEYWORD_VERDE | `VERDE` | return KW_VERDE |
| 1 | KEYWORD_AMARILLO | `AMARILLO` | return KW_AMARILLO |
| 1 | KEYWORD_ROJO | `ROJO` | return KW_ROJO |
| 2 | IDENTIFICADOR | `[a-z][a-z0-9_]*   (máximo 31 caracteres)` | return ID |
| 3 | TIEMPO | `[0-9]+s` | return TIEMPO, val=int(lexema sin la s) |
| 3 | ENTERO | `[0-9]+` | return ENTERO, val=int(lexema) |
| 3 | CADENA | `"([^"\\\n]\|\\[nt"\\])*"` | return CADENA, val=texto con los escapes aplicados |
| 4 | OP_IGUAL | `==` | return OP_IGUAL |
| 4 | OP_DISTINTO | `!=` | return OP_DISTINTO |
| 4 | OP_MENOR_EQ | `<=` | return OP_MENOR_EQ |
| 4 | OP_MAYOR_EQ | `>=` | return OP_MAYOR_EQ |
| 5 | OP_MENOR | `<` | return OP_MENOR |
| 5 | OP_MAYOR | `>` | return OP_MAYOR |
| 6 | SALTO | `(\r\n\|\n\|\r)+` | return SALTO (uno por grupo de líneas; ninguno al inicio) |
| 6 | FIN_ARCHIVO | `EOF (fin de la entrada)` | return FIN_ARCHIVO |
| 7 | BLANCO | `[ \t]+` | descartar |
| 7 | COMENTARIO | `#[^\n]*` | descartar |
| 7 | COMENTARIO_BLOQUE | `/\*([^*]\|\*+[^*/])*\*+/` | descartar (puede ocupar varias líneas) |
| 8 | ERROR | `[.\\*] \| /(?!\*) \| carácter fuera del alfabeto` | return ERROR (TR-E101 carácter ilegal); descartar el carácter |
| 8 | ERROR | `=(?!=) \| !(?!=)` | return ERROR (TR-E101 operador incompleto); descartar el símbolo |
| 8 | ERROR | `[0-9]+(s[\w.]+\|[^\W0-9s][\w.]*\|\.[\w.]*)` | return ERROR (TR-E102 número mal formado); toda la secuencia |
| 8 | ERROR | `[A-Za-z][A-Za-z0-9_]*   que no sea palabra reservada ni identificador` | return ERROR (TR-E103 palabra no reconocida) |
| 8 | ERROR | `[a-z][a-z0-9_]{31,}` | return ERROR (TR-E104 identificador demasiado largo) |
| 8 | ERROR | `(_\|letra_no_ascii)Y* \| [A-Za-z][A-Za-z0-9_]*[^\sA-Za-z0-9_><=!#"\\/*]Y*` | return ERROR (TR-E105 identificador con caracteres inválidos); toda la secuencia |
| 8 | ERROR | `"([^"\\\n]\|\\.)*\\?$` | return ERROR (TR-E106 cadena no cerrada); seguir en la línea siguiente |
| 8 | ERROR | `/\*([^*]\|\*+[^*/])*\**\Z` | return ERROR (TR-E107 comentario no cerrado); hasta el fin del archivo |
| 8 | ERROR | `\\[^nt"\\\n]   (dentro de una cadena)` | return ERROR (TR-E108 escape inválido); seguir leyendo la cadena |

**Notación del patrón:** expresiones regulares en notación estándar. El patrón es **equivalente** al lenguaje que reconoce el AFD; el reconocimiento lo hace el AFD de la sección 6, no la expresión regular.

**Prioridades**, de mayor a menor:
1. Palabras reservadas.
2. Identificadores.
3. Literales.
4. Operadores de dos caracteres.
5. Operadores de un carácter.
6. Delimitadores.
7. Lo que se descarta.
8. Errores, que solo se activan ante una secuencia inválida.

### 3.1 Símbolos de los patrones

Qué significa cada símbolo de la columna Patrón, con un patrón de la tabla donde aparece (`python -m traffic patrones`; en la ventana, **Análisis léxico → Símbolos de los patrones**). Una prueba verifica que todo símbolo usado en la tabla esté aquí.

| Símbolo | Significado | Ejemplo en la tabla | Token |
|---|---|---|---|
| `SI, ==, …` | Texto literal: el lexema se escribe exactamente así | `SI` | KEYWORD_SI |
| `[a-z]` | Un carácter del rango: una letra minúscula | `[a-z][a-z0-9_]*` | IDENTIFICADOR |
| `[0-9]` | Un dígito | `[0-9]+` | ENTERO |
| `[A-Za-z]` | Una letra, mayúscula o minúscula | `[A-Za-z][A-Za-z0-9_]*` | ERROR |
| `[ \t]` | Un carácter de la lista: espacio o tabulador | `[ \t]+` | BLANCO |
| `[^…]` | Un carácter que NO esté en la lista | `#[^\n]*` | COMENTARIO |
| `*` | Lo anterior, cero o más veces | `[a-z][a-z0-9_]*` | IDENTIFICADOR |
| `+` | Lo anterior, una o más veces | `[0-9]+s` | TIEMPO |
| `?` | Lo anterior es opcional (cero o una vez) | `"([^"\\\n]\|\\.)*\\?$` | ERROR |
| `{31,}` | Lo anterior, 31 veces o más | `[a-z][a-z0-9_]{31,}` | ERROR |
| `|` | Una opción u otra | `(\r\n\|\n\|\r)+` | SALTO |
| `( )` | Agrupa una parte del patrón (para repetirla o dar opciones) | `(\r\n\|\n\|\r)+` | SALTO |
| `.` | Cualquier carácter, salvo el salto de línea | `"([^"\\\n]\|\\.)*\\?$` | ERROR |
| `\n` | Salto de línea (LF) | `(\r\n\|\n\|\r)+` | SALTO |
| `\r` | Retorno de carro (CR; Windows termina las líneas con \r\n) | `(\r\n\|\n\|\r)+` | SALTO |
| `\t` | Tabulador | `[ \t]+` | BLANCO |
| `\\, \*, \.` | El carácter mismo, aunque sea un símbolo especial: \\ es la diagonal invertida, \* el asterisco, \. el punto | `/\*([^*]\|\*+[^*/])*\*+/` | COMENTARIO_BLOQUE |
| `\w` | Letra, dígito o guion bajo | `[0-9]+(s[\w.]+\|…)` | ERROR |
| `\W` | Lo contrario de \w: cualquier carácter que no sea letra, dígito ni _ | `[^\W0-9s]` | ERROR |
| `\s` | Espacio en blanco: espacio, tabulador o salto | `[^\sA-Za-z0-9_…]` | ERROR |
| `(?!…)` | «Sin … después»: lo anterior no debe ir seguido de eso | `=(?!=)` | ERROR |
| `$` | Fin de la línea | `"([^"\\\n]\|\\.)*\\?$` | ERROR |
| `\Z` | Fin del archivo | `/\*([^*]\|\*+[^*/])*\**\Z` | ERROR |
| `EOF` | Fin de la entrada (no es un carácter) | `EOF (fin de la entrada)` | FIN_ARCHIVO |
| `Y` | Cualquier carácter que no separe lexemas (no es espacio, salto ni operador) | `(_\|letra_no_ascii)Y*` | ERROR |
| `letra_no_ascii` | Una letra que no está en el alfabeto inglés: ñ, á, é, í, ó, ú, ü… | `(_\|letra_no_ascii)Y*` | ERROR |

### 3.2 Alfabeto del autómata

Los patrones se escriben sobre estos caracteres. El autómata no trabaja carácter por carácter sino por **clase**: las 19 clases son las columnas de la tabla δ (sección 6).

| Clase | Caracteres | Para qué sirve |
|---|---|---|
| `may` | A … Z | Palabras reservadas (SI, FIN, VERDE…) |
| `min` | a … z, menos la s | Identificadores (autos) |
| `s` | s | Separada de las demás minúsculas porque es la unidad de las duraciones: 60s |
| `díg` | 0 … 9 | Números y duraciones |
| `_` | _ | Dentro de un identificador (mi_sensor); al inicio es un error |
| `>` | > | Operadores > y >= |
| `<` | < | Operadores < y <= |
| `=` | = | Operadores ==, >=, <= y != |
| `!` | ! | Operador != |
| `#` | # | Comentario de una línea |
| `esp` | espacio, tabulador | Separa lexemas; se descarta |
| `salto` | \n (LF), \r (CR) | Fin de línea: fin de instrucción (token SALTO) |
| `otro` | cualquier otro carácter: @ $ % & ( ) + - , ; : ? … | No pertenece al lenguaje: carácter ilegal (TR-E101) |
| `ñá` | ñ, á, é, í, ó, ú, ü… (letras no ASCII) | No se permiten en identificadores: error TR-E105 |
| `.` | . | Solo aparece en errores (3.14: número mal formado) |
| `"` | " | Inicio y fin de una cadena |
| `\` | \ | Secuencias de escape dentro de una cadena (\n, \t, \", \\) |
| `/` | / | Inicio y fin de un comentario de bloque /* */ |
| `*` | * | Dentro de /* */ |

## 4. Tabla de símbolos

`TablaSimbolos` (en `tabla_simbolos.py`) se llena mientras el lexer avanza. Cada entrada es un `EntradaSimbolo` con:

| Columna | Campo | Contenido |
|---|---|---|
| # | `numero` | Número de la entrada, desde 1 |
| Lexema | `lexema` | Texto original |
| Tipo de Token | `tipo_token` | Nombre de la columna Token de la tabla de tokens (`KEYWORD_SI`, `IDENTIFICADOR`… y `ERROR` para los errores) |
| Línea, Columna | `linea`, `columna` | Dónde empieza |

- **Qué se anota:** cada token entregado, incluidos los ERROR.
- **Qué no se anota:** espacios, comentarios, saltos de línea y el fin de archivo.
- **No confundir** con la *tabla de declaraciones* del análisis semántico (`declaraciones.py`), que guarda el sensor `autos` y las acciones de luz.

## 5. Arreglo de tokens

`Lexer.tokens` es el arreglo que consume el parser, en orden de aparición. Cada `Token` (en `tokens.py`) es el equivalente en Python del `struct Token` de la especificación, y sus atributos son los que muestra el apartado *Arreglo de tokens*:

```python
@dataclass(frozen=True)
class Token:
    tipo: str            # lo que dice la Acción: KW_SI, ID, OP_MAYOR…; token.nombre da KEYWORD_SI, IDENTIFICADOR…
    lexema: str          # texto original
    linea: int
    columna: int
    valor: object        # int (ENTERO, TIEMPO), str (operadores; CADENA con escapes aplicados) o None
    recorrido: tuple     # estados del AFD (para mostrar el recorrido)
    error: Diagnostico   # solo en tokens ERROR: código, categoría, descripción, sugerencia
    propuesta: tuple     # solo en tokens ERROR: lo que se quiso escribir ('Verde' → (KW_VERDE, VERDE))
    # token.codigo da el número (256…)
```

La «unión» del `valor` se resuelve con el tipo dinámico de Python. En lugar de ampliar el `struct`, el campo `error` guarda la información del error. El fin de archivo es el token `FIN_ARCHIVO`, como ya lo usaba el parser.

## 6. AFD y patrones

```
δ         may   min     s   díg     _     >     <     =     !     #   esp salto  otro    ñá     .     "     \     /     *
→q0        q1    q1    q1    q2   q13    q5    q6    q7    q8   q10   q11   q12     —   q13     —   q14     —   q17     —
 q1*       q1    q1    q1    q1    q1     —     —     —     —     —     —     —   q13   q13   q13     —     —     —     —
 q2*       q4    q4    q3    q2    q4     —     —     —     —     —     —     —     —    q4    q4     —     —     —     —
 q3*       q4    q4    q4    q4    q4     —     —     —     —     —     —     —     —    q4    q4     —     —     —     —
 q4        q4    q4    q4    q4    q4     —     —     —     —     —     —     —     —    q4    q4     —     —     —     —
 q5*        —     —     —     —     —     —     —    q9     —     —     —     —     —     —     —     —     —     —     —
 q6*        —     —     —     —     —     —     —    q9     —     —     —     —     —     —     —     —     —     —     —
 q7         —     —     —     —     —     —     —    q9     —     —     —     —     —     —     —     —     —     —     —
 q8         —     —     —     —     —     —     —    q9     —     —     —     —     —     —     —     —     —     —     —
 q9*        —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —
 q10*     q10   q10   q10   q10   q10   q10   q10   q10   q10   q10   q10     —   q10   q10   q10   q10   q10   q10   q10
 q11*       —     —     —     —     —     —     —     —     —     —   q11     —     —     —     —     —     —     —     —
 q12*       —     —     —     —     —     —     —     —     —     —     —   q12     —     —     —     —     —     —     —
 q13      q13   q13   q13   q13   q13     —     —     —     —     —     —     —   q13   q13   q13     —     —     —     —
 q14      q14   q14   q14   q14   q14   q14   q14   q14   q14   q14   q14     —   q14   q14   q14   q16   q15   q14   q14
 q15      q14   q14   q14   q14   q14   q14   q14   q14   q14   q14   q14     —   q14   q14   q14   q14   q14   q14   q14
 q16*       —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —
 q17        —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —   q18
 q18      q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q19
 q19      q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q18   q20   q19
 q20*       —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —     —

* estado de aceptación   — sin transición

```

Las filas q0 a q12 y las 13 primeras columnas son las del Avance 2. Solo cambiaron dos celdas: δ(q0, _) y δ(q1, otro) ahora van a q13, para que `_x` o `mi-variable` sean un solo error y no se partan en piezas que parecen válidas. Una prueba (`test_conserva_la_tabla_del_avance_2`) lo verifica celda por celda.

El diagrama completo está en `docs/automata.png`.

**Cómo se integran los AFD de error.** El AFD principal es la unión de los AFD de cada regla: todos parten de q0, y el estado donde se detiene dice qué regla reconoció el lexema. Los estados de error son la parte complementaria que reconoce secuencias inválidas **concretas**, en lugar de un error genérico:

| Estado | Reconoce | Error |
|---|---|---|
| q0 sin transición, q17 | Carácter fuera del alfabeto, `.`, `\`, `*` o `/` sin `*` | TR-E101 |
| q7, q8 | `=` o `!` sin `=` después | TR-E101 |
| q4 | Dígitos seguidos de letras, `_` o `.` | TR-E102 |
| q1 (clasificación) | Palabra que no es reservada ni identificador válido | TR-E103, TR-E104 |
| q13 | Palabra con caracteres inválidos (`-`, `$`, `.`, `ñ`, `á`…) o que empieza con `_` | TR-E105 |
| q14, q15 | Cadena que llega al fin de la línea sin `"` de cierre | TR-E106 |
| q18, q19 | `/*` que llega al fin del archivo sin `*/` | TR-E107 |
| AFD de escapes | `\x` con x fuera de {n, t, ", \} | TR-E108 |

**AFD de escapes** (`AFD_ESCAPE` en `lexer.py`): `e0 —\→ e1 —[n t " \]→ e2` es válido; `e1 —otro→ e3` es inválido. Se aplica a cada `\` del contenido de una cadena reconocida por q14–q16.

## 7. Recuperación de errores

| Error | Recuperación implementada |
|---|---|
| A. Carácter ilegal | Se reporta el carácter, se descarta y se sigue con el siguiente (q0 sin transición) |
| B. Cadena sin cerrar | El error abarca de la comilla al fin de la línea; el salto **no** se consume, así que el análisis sigue en la línea siguiente |
| C. Número mal formado | q4 absorbe toda la secuencia: `3.14.15` es un error, no `3` + `.` + `14`… |
| D. Identificador inválido | q13 absorbe toda la secuencia: `mi-variable` es un error, no `mi` + error + `variable` |
| E. Comentario sin cerrar | q18/q19 leen hasta el fin del archivo; ahí termina la recuperación |
| F. Escape inválido | Se reporta el `\x` y la cadena se sigue leyendo; los demás escapes y el cierre se procesan normal |

**Sin duplicados:** cada error produce exactamente un diagnóstico y un token ERROR, y una prueba lo verifica.

**En el parser:** cuando encuentra un token ERROR donde esperaba otra cosa, lo anota en `errores_lexicos_vistos` y descarta el resto de la línea **sin** reportar un error sintáctico. Si la línea descartada empezaba con `SI` o `FIN`, el pipeline tampoco reporta el error de bloque que eso provoca más abajo (decisión DI-02).

## 8. Ejemplos de ejecución

Salidas reales de `python -m traffic inspeccionar`.

### 8.1 Tokens válidos, comentarios y recorrido del AFD

```
# Todos los tokens válidos
SI autos >= 40   /* hora pico */
    VERDE 60s
    AMARILLO 5s
    ROJO 30s
FIN
```

Arreglo de tokens con el recorrido del autómata (`--fase tokens --recorrido`):

```
Arreglo de tokens de validos.trf (17 tokens)

  #  Tipo         Código  Lexema         Línea  Columna  Valor          Error  Recorrido del autómata
-----------------------------------------------------------------------------------------------------
  1  KW_SI        256     SI             2      1                              q0 → q1 → q1
  2  ID           261     autos          2      4                              q0 → q1 ×5
  3  OP_MAYOR_EQ  268     >=             2      10       >=                    q0 → q5 → q9
  4  ENTERO       263     40             2      13       40                    q0 → q2 → q2
  5  SALTO        271     fin de línea   2      33                             q0 → q12
  6  KW_VERDE     258     VERDE          3      5                              q0 → q1 ×5
  7  TIEMPO       262     60s            3      11       60                    q0 → q2 → q2 → q3
  8  SALTO        271     fin de línea   3      14                             q0 → q12
  9  KW_AMARILLO  259     AMARILLO       4      5                              q0 → q1 ×8
 10  TIEMPO       262     5s             4      14       5                     q0 → q2 → q3
 11  SALTO        271     fin de línea   4      16                             q0 → q12
 12  KW_ROJO      260     ROJO           5      5                              q0 → q1 ×4
 13  TIEMPO       262     30s            5      10       30                    q0 → q2 → q2 → q3
 14  SALTO        271     fin de línea   5      13                             q0 → q12
 15  KW_FIN       257     FIN            6      1                              q0 → q1 → q1 → q1
 16  SALTO        271     fin de línea   6      4                              q0 → q12
 17  FIN_ARCHIVO  272     —              7      1                              fin de la entrada

Secuencia de tokens para el analizador sintáctico:
  KW_SI ID OP_MAYOR_EQ ENTERO SALTO
  KW_VERDE TIEMPO SALTO
  KW_AMARILLO TIEMPO SALTO
  KW_ROJO TIEMPO SALTO
  KW_FIN SALTO
  FIN_ARCHIVO

Sin errores ni advertencias.
```

Tabla de símbolos (`--fase simbolos`):

```
Tabla de símbolos de validos.trf (11 lexemas, 0 con error)

#   Lexema    Tipo de Token     Línea  Columna
----------------------------------------------
1   SI        KEYWORD_SI        2      1
2   autos     IDENTIFICADOR     2      4
3   >=        OP_MAYOR_EQ       2      10
4   40        ENTERO            2      13
5   VERDE     KEYWORD_VERDE     3      5
6   60s       TIEMPO            3      11
7   AMARILLO  KEYWORD_AMARILLO  4      5
8   5s        TIEMPO            4      14
9   ROJO      KEYWORD_ROJO      5      5
10  30s       TIEMPO            5      10
11  FIN       KEYWORD_FIN       6      1
```

### 8.2 Palabras reservadas e identificadores parecidos

```
SI si sistema FIN fin final FINAL SIautos
```

```
Arreglo de tokens de reservadas.trf (10 tokens)

  #  Tipo         Código  Lexema         Línea  Columna  Valor          Error
-----------------------------------------------------------------------------
  1  KW_SI        256     SI             1      1
  2  ID           261     si             1      4
  3  ID           261     sistema        1      7
  4  KW_FIN       257     FIN            1      15
  5  ID           261     fin            1      19
  6  ID           261     final          1      23
  7  ERROR        300     FINAL          1      29                      TR-E103 Palabra no reconocida
  8  ERROR        300     SIautos        1      35                      TR-E103 Palabra no reconocida
  9  SALTO        271     fin de línea   1      42
 10  FIN_ARCHIVO  272     —              2      1

Secuencia de tokens para el analizador sintáctico:
  KW_SI ID ID KW_FIN ID ID ERROR ERROR SALTO
  FIN_ARCHIVO

Diagnósticos: 2 errores y 0 advertencias (fase léxica: 2)

Error léxico [línea 1, columna 29]: Palabra no reconocida 'FINAL'
 --> SI si sistema FIN fin final FINAL SIautos
                                 ^~~~~
     TR-E103 · sugerencia: las palabras reservadas van en mayúsculas (SI, FIN, VERDE, AMARILLO, ROJO) y los identificadores empiezan con minúscula

Error léxico [línea 1, columna 35]: Palabra no reconocida 'SIautos'
 --> SI si sistema FIN fin final FINAL SIautos
                                       ^~~~~~~
     TR-E103 · sugerencia: ¿falta un espacio? quizá quiso escribir 'SI autos'

El análisis semántico no se ejecutó: primero corrija los errores léxicos y sintácticos.
```

### 8.3 Operadores de uno y dos caracteres

```
> >= < <= == != = !
```

```
Arreglo de tokens de operadores.trf (10 tokens)

  #  Tipo         Código  Lexema         Línea  Columna  Valor          Error
-----------------------------------------------------------------------------
  1  OP_MAYOR     270     >              1      1        >
  2  OP_MAYOR_EQ  268     >=             1      3        >=
  3  OP_MENOR     269     <              1      6        <
  4  OP_MENOR_EQ  267     <=             1      8        <=
  5  OP_IGUAL     265     ==             1      11       ==
  6  OP_DISTINTO  266     !=             1      14       !=
  7  ERROR        300     =              1      17                      TR-E101 Operador incompleto
  8  ERROR        300     !              1      19                      TR-E101 Operador incompleto
  9  SALTO        271     fin de línea   1      20
 10  FIN_ARCHIVO  272     —              2      1

Secuencia de tokens para el analizador sintáctico:
  OP_MAYOR OP_MAYOR_EQ OP_MENOR OP_MENOR_EQ OP_IGUAL OP_DISTINTO ERROR ERROR SALTO
  FIN_ARCHIVO

Diagnósticos: 2 errores y 0 advertencias (fase léxica: 2)

Error léxico [línea 1, columna 17]: Operador incompleto '='
 --> > >= < <= == != = !
                     ^
     TR-E101 · sugerencia: TRAFFIC no tiene asignación; para comparar use ==

Error léxico [línea 1, columna 19]: Operador incompleto '!'
 --> > >= < <= == != = !
                       ^
     TR-E101 · sugerencia: para «distinto de» use !=

El análisis semántico no se ejecutó: primero corrija los errores léxicos y sintácticos.
```

### 8.4 Los seis tipos de error, con código válido entre ellos

```
# Los seis tipos de error léxico en un solo archivo
SI autos > 4@0
    VERDE 60s
    AMARILLO 5s
    ROJO 30s
FIN
"aviso sin cerrar
SI 3.14.15 < autos
    VERDE 20s
FIN
SI mi-variable > 10
FIN
"texto \q con escape inválido"
VERDE 15s
/* comentario sin cerrar
ROJO 99s
```

Arreglo de tokens y diagnósticos (`--fase tokens`):

```
Arreglo de tokens de seis_errores.trf (45 tokens)

  #  Tipo         Código  Lexema         Línea  Columna  Valor          Error
-----------------------------------------------------------------------------
  1  KW_SI        256     SI             2      1
  2  ID           261     autos          2      4
  3  OP_MAYOR     270     >              2      10       >
  4  ENTERO       263     4              2      12       4
  5  ERROR        300     @              2      13                      TR-E101 Carácter ilegal
  6  ENTERO       263     0              2      14       0
  7  SALTO        271     fin de línea   2      15
  8  KW_VERDE     258     VERDE          3      5
  9  TIEMPO       262     60s            3      11       60
 10  SALTO        271     fin de línea   3      14
 11  KW_AMARILLO  259     AMARILLO       4      5
 12  TIEMPO       262     5s             4      14       5
 13  SALTO        271     fin de línea   4      16
 14  KW_ROJO      260     ROJO           5      5
 15  TIEMPO       262     30s            5      10       30
 16  SALTO        271     fin de línea   5      13
 17  KW_FIN       257     FIN            6      1
 18  SALTO        271     fin de línea   6      4
 19  ERROR        300     "aviso sin ce… 7      1                       TR-E106 Literal de cadena no cerrada
 20  SALTO        271     fin de línea   7      18
 21  KW_SI        256     SI             8      1
 22  ERROR        300     3.14.15        8      4                       TR-E102 Número mal formado
 23  OP_MENOR     269     <              8      12       <
 24  ID           261     autos          8      14
 25  SALTO        271     fin de línea   8      19
 26  KW_VERDE     258     VERDE          9      5
 27  TIEMPO       262     20s            9      11       20
 28  SALTO        271     fin de línea   9      14
 29  KW_FIN       257     FIN            10     1
 30  SALTO        271     fin de línea   10     4
 31  KW_SI        256     SI             11     1
 32  ERROR        300     mi-variable    11     4                       TR-E105 Identificador con caracteres inválidos
 33  OP_MAYOR     270     >              11     16       >
 34  ENTERO       263     10             11     18       10
 35  SALTO        271     fin de línea   11     20
 36  KW_FIN       257     FIN            12     1
 37  SALTO        271     fin de línea   12     4
 38  CADENA       264     "texto \q con… 13     1        'texto \\q co…
 39  ERROR        300     \q             13     8                       TR-E108 Secuencia de escape inválida
 40  SALTO        271     fin de línea   13     31
 41  KW_VERDE     258     VERDE          14     1
 42  TIEMPO       262     15s            14     7        15
 43  SALTO        271     fin de línea   14     10
 44  ERROR        300     /* comentario… 15     1                       TR-E107 Comentario de bloque no cerrado
 45  FIN_ARCHIVO  272     —              17     1

Secuencia de tokens para el analizador sintáctico:
  KW_SI ID OP_MAYOR ENTERO ERROR ENTERO SALTO
  KW_VERDE TIEMPO SALTO
  KW_AMARILLO TIEMPO SALTO
  KW_ROJO TIEMPO SALTO
  KW_FIN SALTO
  ERROR SALTO
  KW_SI ERROR OP_MENOR ID SALTO
  KW_VERDE TIEMPO SALTO
  KW_FIN SALTO
  KW_SI ERROR OP_MAYOR ENTERO SALTO
  KW_FIN SALTO
  CADENA ERROR SALTO
  KW_VERDE TIEMPO SALTO
  ERROR FIN_ARCHIVO

Diagnósticos: 7 errores y 0 advertencias (fase léxica: 6, fase sintáctica: 1)

Error léxico [línea 2, columna 13]: Carácter ilegal '@'
 --> SI autos > 4@0
                 ^
     TR-E101 · sugerencia: use solo letras sin acento, dígitos, operadores relacionales, # o /* */ para comentarios y comillas para cadenas

Error léxico [línea 7, columna 1]: Literal de cadena no cerrada
 --> "aviso sin cerrar
     ^~~~~~~~~~~~~~~~~
     TR-E106 · sugerencia: cierre la cadena con " antes del fin de la línea

Error léxico [línea 8, columna 4]: Número mal formado '3.14.15'
 --> SI 3.14.15 < autos
        ^~~~~~~
     TR-E102 · sugerencia: TRAFFIC solo admite números enteros (sin punto decimal)

Error léxico [línea 11, columna 4]: Identificador con caracteres inválidos 'mi-variable'
 --> SI mi-variable > 10
        ^~~~~~~~~~~
     TR-E105 · sugerencia: un identificador solo lleva letras sin acento, dígitos y _; por ejemplo 'mi_variable'

error: seis_errores.trf:11:4: se esperaba un sensor (identificador) o un número; se encontró 'mi-variable', que no es un identificador válido [TR-E201]
    SI mi-variable > 10
       ^~~~~~~~~~~
    ¿Quiso decir: SI mi_variable > 10 ?

Error léxico [línea 13, columna 8]: Secuencia de escape inválida '\q'
 --> "texto \q con escape inválido"
            ^~
     TR-E108 · sugerencia: escapes válidos: \n, \t, \" y \\

Error léxico [línea 15, columna 1]: Comentario de bloque no cerrado
 --> /* comentario sin cerrar
     ^~~~~~~~~~~~~~~~~~~~~~~~
     TR-E107 · sugerencia: cierre el comentario con */

El análisis semántico no se ejecutó: primero corrija los errores léxicos y sintácticos.
```

Tabla de símbolos (`--fase simbolos`):

```
Tabla de símbolos de seis_errores.trf (31 lexemas, 6 con error)

#   Lexema                              Tipo de Token     Línea  Columna
------------------------------------------------------------------------
1   SI                                  KEYWORD_SI        2      1
2   autos                               IDENTIFICADOR     2      4
3   >                                   OP_MAYOR          2      10
4   4                                   ENTERO            2      12
5   @                                   ERROR             2      13
6   0                                   ENTERO            2      14
7   VERDE                               KEYWORD_VERDE     3      5
8   60s                                 TIEMPO            3      11
9   AMARILLO                            KEYWORD_AMARILLO  4      5
10  5s                                  TIEMPO            4      14
11  ROJO                                KEYWORD_ROJO      5      5
12  30s                                 TIEMPO            5      10
13  FIN                                 KEYWORD_FIN       6      1
14  "aviso sin cerrar                   ERROR             7      1
15  SI                                  KEYWORD_SI        8      1
16  3.14.15                             ERROR             8      4
17  <                                   OP_MENOR          8      12
18  autos                               IDENTIFICADOR     8      14
19  VERDE                               KEYWORD_VERDE     9      5
20  20s                                 TIEMPO            9      11
21  FIN                                 KEYWORD_FIN       10     1
22  SI                                  KEYWORD_SI        11     1
23  mi-variable                         ERROR             11     4
24  >                                   OP_MAYOR          11     16
25  10                                  ENTERO            11     18
26  FIN                                 KEYWORD_FIN       12     1
27  "texto \q con escape inválido"      CADENA            13     1
28  \q                                  ERROR             13     8
29  VERDE                               KEYWORD_VERDE     14     1
30  15s                                 TIEMPO            14     7
31  /* comentario sin cerrar⏎ROJO 99s⏎  ERROR             15     1
```

El código válido después de cada error se siguió analizando. El único error sintáctico es el de `mi-variable`: el parser lo corrigió a `mi_variable` (DI-24, ver `docs/PARSER.md`, sección 9.5) y por eso la condición de la línea 11 sí está en el AST. Los demás tokens ERROR no tienen una corrección que encaje y no se reportan otra vez:

```
PROGRAMA
├── BLOQUE_SI (línea 2)
│   ├── CONDICION >
│   │   ├── IDENTIFICADOR(autos)
│   │   └── ENTERO(4)
│   ├── LUZ VERDE 60s (línea 3)
│   ├── LUZ AMARILLO 5s (línea 4)
│   └── LUZ ROJO 30s (línea 5)
├── BLOQUE_SI (línea 8)
│   └── LUZ VERDE 20s (línea 9)
├── BLOQUE_SI (línea 11)
│   └── CONDICION >
│       ├── IDENTIFICADOR(mi_variable)
│       └── ENTERO(10)
└── LUZ VERDE 15s (línea 14)
```

## 9. Diferencias con los ejemplos de la especificación

1. **Ejemplos en C traducidos a TRAFFIC:** los ejemplos de la especificación están en C (`int`, `float`, `=`, `++`). TRAFFIC no tiene asignación, aritmética ni números reales: `=` y `!` solos son TR-E101 «operador incompleto» (Avance 2), y `3.14` es TR-E102. Las pruebas usan los equivalentes en TRAFFIC.
2. **SALTO sigue siendo un token:** en TRAFFIC el fin de línea termina cada instrucción, como el `;` en C. Por eso llega al parser; los saltos de más, los espacios y los comentarios sí se descartan. El SALTO tampoco se anota en la tabla de símbolos.
3. **Nombres de los tokens:** la columna Token usa nombres descriptivos como los del ejemplo de la tabla (`KEYWORD_SI`, `IDENTIFICADOR`, `OP_MAYOR_EQ`…), y la columna Acción dice qué tipo recibe el sintáctico (`return KW_SI`, `return ID`), igual que `KEYWORD_INT → return KW_INT` en el ejemplo. Los seis operadores relacionales son tokens distintos (`OP_IGUAL`, `OP_DISTINTO`, `OP_MENOR_EQ`, `OP_MAYOR_EQ`, `OP_MENOR`, `OP_MAYOR`) en lugar del `OP_REL` del Avance 2.
4. **El `valor` de los identificadores sigue siendo `None`:** la especificación lo dejaba como opción, y así no cambia la tabla del Avance 2.
5. **Columnas exactas desde 1:** algunas columnas de los ejemplos de mensaje de la especificación no coinciden con su propia línea de código (por ejemplo, `$` en `int x = 5$3;` está en la columna 10, no en la 9). Aquí la columna se calcula desde 1 y la marca `^` cae exactamente bajo el error.
6. **Códigos nuevos:** se agregaron TR-E105 a TR-E108 al catálogo; los códigos TR-E101 a TR-E104 no cambiaron.
7. **«Tipo de Token» en la tabla de símbolos:** el ejemplo muestra categorías generales (`KEYWORD`). Aquí se usa el nombre completo de la columna Token (`KEYWORD_SI`), para que cada entrada se pueda buscar directamente en la tabla de tokens.
8. **Tabla de declaraciones:** la tabla del análisis semántico (sensor `autos` y acciones de luz, sección 7.3 de la Documentación técnica) se llama *tabla de declaraciones*, para que «tabla de símbolos» designe solo la del analizador léxico.
