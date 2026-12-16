# TRAFFIC — Especificación del lenguaje, versión 1

Este documento describe el lenguaje **tal como está implementado** en el código. Las tablas de
tokens, de transiciones y de diagnósticos se generan desde el código, y la prueba
`tests/test_estructura.py` falla si dejan de coincidir. El diseño completo, con su justificación,
está en la *Documentación técnica formal* del proyecto. El detalle del analizador léxico está en
`docs/LEXER.md`.

## 1. Alcance de la versión 1

- Un programa TRAFFIC decide qué luces emite un semáforo en cada ciclo según el conteo de vehículos.
- Hay un solo sensor: `autos` (entero ≥ 0), que el simulador asigna al inicio de cada ciclo.
- Sentencias: bloques `SI <condición> … FIN` y luces sueltas (`VERDE`, `AMARILLO`, `ROJO` con una duración).
- No hay bloques anidados, `SINO` ni condiciones compuestas (decisión D-02, pendiente con la docente).
- Comentarios de línea (`# …`) y de bloque (`/* … */`, pueden ocupar varias líneas).
- El léxico reconoce cadenas (`"texto"`, con escapes `\n`, `\t`, `\"` y `\\`), aunque ninguna
  instrucción de la versión 1 las usa todavía.
- TRAFFIC es solo una simulación: no controla semáforos reales.

Ejemplo (programa del avance):

```
SI autos > 40
    VERDE 60s
    AMARILLO 5s
    ROJO 30s
FIN
```

## 2. Análisis léxico (fase 1)

### 2.1 Alfabeto

Cada carácter se agrupa en una de 19 clases:

- **Letras y dígitos:** `may` (A–Z), `min` (a–z salvo `s`), `s`, `díg` (0–9) y `ñá` (letras no ASCII: ñ, á, ü…).
- **Símbolos:** `_`, `>`, `<`, `=`, `!`, `#`, `.`, `"`, `\`, `/` y `*`.
- **Separadores:** `esp` (espacio o tabulador) y `salto` (`\n` o `\r`).
- **Cualquier otro carácter:** `otro`.

La `s` tiene clase propia porque cierra las duraciones (`60s`). Las 13 primeras clases son las del
Avance 2; `ñá`, `.`, `"`, `\`, `/` y `*` se agregaron para las cadenas, los comentarios de bloque
y la detección de errores específicos.

### 2.2 Tabla de tokens (referencia)

Tabla estática: describe **qué** reconoce el analizador léxico y qué hace con cada lexema. Es solo
de referencia; no depende del programa analizado, por eso no tiene línea, columna ni recorrido
del autómata (esos datos están en el arreglo de tokens, sección 2.4).

- **Prioridad:** a igual lexema gana el número menor.
- **Token:** nombre de la regla. Es el que aparece como *Tipo de Token* en la tabla de símbolos (sección 2.5).
- **Patrón (Expresión Regular):** expresión regular **equivalente** al lenguaje que reconoce el
  AFD; el reconocimiento lo hace el AFD (sección 2.3), no la expresión regular.
- **Acción:** `return X` entrega al analizador sintáctico un token de tipo `X` (con `val=` cuando
  lleva valor); `descartar` no entrega nada. Los tipos que recibe el sintáctico son los de la
  columna Acción: `KEYWORD_SI` se entrega como `KW_SI` e `IDENTIFICADOR` como `ID`.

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

**Máxima coincidencia y prioridad trabajan juntas.**

- **Primero la longitud:** el AFD siempre lee el lexema válido más largo (`60s` es un TIEMPO, `>=` es un solo operador, `3.14.2` es un solo error).
- **Después la prioridad:** cuando varias reglas terminan en el mismo estado con el mismo lexema, gana la de menor número. En q1, `SI` es KEYWORD_SI (prioridad 1) y no IDENTIFICADOR (prioridad 2).
- **Sin cortes:** una palabra reservada nunca se separa de un identificador más largo: `SIautos` y `FINAL` son palabras completas.
- **Mayúsculas y minúsculas:** se distinguen. `si` y `final` son identificadores; `Si` es un error (TR-E103).

#### Símbolos de los patrones

Qué significa cada símbolo de la columna Patrón (`python -m traffic patrones`):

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

#### Alfabeto

Las 19 clases de caracteres sobre las que trabaja el autómata (las columnas de la tabla δ de la sección 2.3):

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

### 2.3 Autómata finito determinista

El analizador recorre el AFD mientras exista transición y, al detenerse, ejecuta la acción de la
regla del estado en que quedó. Nunca retrocede. Entrega un token por llamada a `siguiente_token()`.
Los estados q13 a q20 y las clases nuevas extienden la tabla del Avance 2, que conserva sus filas
salvo dos celdas: δ(q0, _) y δ(q1, otro) ahora llevan a q13 para no fragmentar identificadores inválidos.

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

Diagrama: `docs/automata.png` (generado con `python -m traffic automata --formato dot`).

**AFD de escapes.** Dentro de una cadena, cada `\x` se valida con un segundo AFD:
`e0 —\→ e1 —[n t " \]→ e2` (válido); cualquier otro carácter lleva a `e3` (escape inválido, TR-E108).

**Reglas del token SALTO.**
- `\r\n` cuenta como un solo fin de línea.
- Varias líneas seguidas, vacías o con comentarios, producen un solo SALTO.
- No se entrega SALTO antes del primer token.
- Un comentario de bloque de varias líneas no produce SALTO.

En TRAFFIC el SALTO es un delimitador que termina cada instrucción, como el `;` en C; por eso es
un token. Los espacios, los comentarios y las líneas vacías de más se descartan. El BOM de UTF-8 al
inicio del archivo se ignora.

### 2.4 Arreglo de tokens

Es la salida del analizador léxico: los tokens que entrega a `siguiente_token()`, en orden, cada
uno con sus atributos. Se ve en la pestaña *Arreglo de tokens* de la ventana o con
`python -m traffic inspeccionar programa.trf --fase tokens` (con `--recorrido` se agrega el
recorrido del autómata).

| Atributo | Contenido |
|---|---|
| `tipo` | Tipo que recibe el sintáctico (lo que dice `return` en la columna Acción): `KW_SI`, `ID`, `OP_MAYOR`… |
| `codigo` | Número del tipo (tabla de abajo) |
| `lexema` | Texto original del programa |
| `linea`, `columna` | Posición donde empieza (desde 1) |
| `valor` | `int` en ENTERO y TIEMPO (segundos); `str` en los operadores y en CADENA (con los escapes aplicados); vacío en los demás |
| `error` | Solo en tokens ERROR: el diagnóstico con código, categoría, descripción y sugerencia |

Códigos: `KW_SI` = 256 · `KW_FIN` = 257 · `KW_VERDE` = 258 · `KW_AMARILLO` = 259 · `KW_ROJO` = 260 · `ID` = 261 · `TIEMPO` = 262 · `ENTERO` = 263 · `CADENA` = 264 · `OP_IGUAL` = 265 · `OP_DISTINTO` = 266 · `OP_MENOR_EQ` = 267 · `OP_MAYOR_EQ` = 268 · `OP_MENOR` = 269 · `OP_MAYOR` = 270 · `SALTO` = 271 · `FIN_ARCHIVO` = 272 · `ERROR` = 300.

### 2.5 Tabla de símbolos

Se llena durante el análisis, en orden de aparición, con una entrada por cada token entregado que
sea un lexema del programa, **incluidos los errores**:

| Columna | Contenido |
|---|---|
| `#` | Número de la entrada, desde 1 |
| `Lexema` | Texto original |
| `Tipo de Token` | Nombre de la columna Token de la tabla de tokens: `KEYWORD_SI`, `IDENTIFICADOR`, `OP_MAYOR_EQ`, `ERROR`… |
| `Línea`, `Columna` | Posición donde empieza |

No tiene entradas para espacios, comentarios, saltos de línea ni el fin de archivo. Se ve en la
pestaña *Tabla de símbolos* o con `python -m traffic inspeccionar programa.trf --fase simbolos`.
Ejemplo con `SI autos > 40`:

| # | Lexema | Tipo de Token | Línea | Columna |
|---|---|---|---|---|
| 1 | SI | KEYWORD_SI | 1 | 1 |
| 2 | autos | IDENTIFICADOR | 1 | 4 |
| 3 | > | OP_MAYOR | 1 | 10 |
| 4 | 40 | ENTERO | 1 | 12 |

No es la tabla de declaraciones del análisis semántico (sección 4).

### 2.6 Errores léxicos y recuperación

Cada error produce un token ERROR, que va en el arreglo de tokens y en la tabla de símbolos, y un diagnóstico. El análisis siempre continúa (modo pánico):

| Código | Error | Ejemplo | Recuperación |
|---|---|---|---|
| TR-E101 | Carácter ilegal u operador incompleto | `4@0`, `=` | Se reporta el carácter y se descarta |
| TR-E102 | Número mal formado | `3.14.2`, `60seg` | Toda la secuencia es un solo error |
| TR-E103 | Palabra no reconocida | `Si`, `AZUL` | Toda la palabra es un solo error |
| TR-E104 | Identificador demasiado largo | 32 caracteres o más | Todo el identificador es un solo error |
| TR-E105 | Identificador con caracteres inválidos | `mi-variable`, `año` | Toda la secuencia es un solo error; no se fragmenta |
| TR-E106 | Literal de cadena no cerrada | `"Hola` | Error hasta el fin de la línea; se sigue en la siguiente |
| TR-E107 | Comentario de bloque no cerrado | `/* …` | Error hasta el fin del archivo |
| TR-E108 | Secuencia de escape inválida | `"\q"` | Se reporta el escape; la cadena se sigue leyendo |

### 2.7 Formato de los mensajes léxicos

```
Error léxico [línea 2, columna 11]: Duración mal formada '60seg'
 -->     VERDE 60seg
               ^~~~~
     TR-E102 · sugerencia: una duración es un entero seguido de s, por ejemplo 60s
```

La marca empieza en la columna del error y mide lo mismo que el lexema; si el lexema ocupa varias
líneas, como un comentario sin cerrar, se marca la parte de la primera línea.

## 3. Análisis sintáctico (fase 2)

El analizador sintáctico es **descendente predictivo no recursivo**: LL(1) dirigido por una
tabla. Usa una pila y la matriz predictiva M, que se calcula a partir de los conjuntos FIRST y
FOLLOW de la gramática. La explicación completa, con ejemplos, está en `docs/PARSER.md`.

### 3.1 Gramática

La gramática de la Documentación técnica (sección 6.6, en EBNF) se reescribe en BNF para la
tabla: cada repetición `{ }` se vuelve una lista con recursión por la derecha (`sentencias`,
`luces`) y la opción `[ SALTO ]` una producción ε (`saltos`). Los terminales se escriben como
símbolos: `SI` es el token `KW_SI`, `id` es `ID`, `entero` es `ENTERO`, `tiempo` es `TIEMPO`,
`salto` es `SALTO` y `$` es `FIN_ARCHIVO`.

| # | Producción |
|---|---|
| 1 | `programa → saltos sentencias` |
| 2 | `saltos → salto` |
| 3 | `saltos → ε` |
| 4 | `sentencias → sentencia sentencias` |
| 5 | `sentencias → ε` |
| 6 | `sentencia → bloque_si` |
| 7 | `sentencia → luz` |
| 8 | `bloque_si → SI condicion salto luces FIN salto` |
| 9 | `luces → luz luces` |
| 10 | `luces → ε` |
| 11 | `luz → color tiempo salto` |
| 12 | `color → VERDE` |
| 13 | `color → AMARILLO` |
| 14 | `color → ROJO` |
| 15 | `condicion → operando op_rel operando` |
| 16 | `op_rel → ==` |
| 17 | `op_rel → !=` |
| 18 | `op_rel → <=` |
| 19 | `op_rel → >=` |
| 20 | `op_rel → <` |
| 21 | `op_rel → >` |
| 22 | `operando → id` |
| 23 | `operando → entero` |
| 24 | `luces → bloque_si luces` *(producción de error, TR-E204)* |

El lenguaje aceptado es el mismo de la EBNF. La única diferencia es el fin de la última línea:
toda instrucción termina con `salto`, y el analizador agrega un `salto` virtual antes del fin de
archivo cuando la última línea no lo tiene (DI-20).

### 3.2 Conjuntos FIRST y FOLLOW

| No terminal | FIRST | FOLLOW |
|---|---|---|
| `programa` | `{ SI, VERDE, AMARILLO, ROJO, salto, ε }` | `{ $ }` |
| `saltos` | `{ salto, ε }` | `{ SI, VERDE, AMARILLO, ROJO, $ }` |
| `sentencias` | `{ SI, VERDE, AMARILLO, ROJO, ε }` | `{ $ }` |
| `sentencia` | `{ SI, VERDE, AMARILLO, ROJO }` | `{ SI, VERDE, AMARILLO, ROJO, $ }` |
| `bloque_si` | `{ SI }` | `{ SI, VERDE, AMARILLO, ROJO, $ }` |
| `luces` | `{ VERDE, AMARILLO, ROJO, ε }` | `{ FIN }` |
| `luz` | `{ VERDE, AMARILLO, ROJO }` | `{ SI, FIN, VERDE, AMARILLO, ROJO, $ }` |
| `color` | `{ VERDE, AMARILLO, ROJO }` | `{ tiempo }` |
| `condicion` | `{ id, entero }` | `{ salto }` |
| `op_rel` | `{ ==, !=, <=, >=, <, > }` | `{ id, entero }` |
| `operando` | `{ id, entero }` | `{ ==, !=, <=, >=, <, >, salto }` |

### 3.3 Matriz predictiva

Número: la producción que se aplica. `24*`: producción de error (SI anidado, TR-E204).
`E202` y `E203`: error específico. Celda vacía: error TR-E201. No hay celdas con dos
producciones (sin conflictos), así que la gramática es LL(1).

| M | `SI` | `FIN` | `VERDE` | `AMARILLO` | `ROJO` | `id` | `entero` | `tiempo` | `==` | `!=` | `<=` | `>=` | `<` | `>` | `salto` | `$` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `programa` | 1 | E203 | 1 | 1 | 1 |  |  |  |  |  |  |  |  |  | 1 | 1 |
| `saltos` | 3 | E203 | 3 | 3 | 3 |  |  |  |  |  |  |  |  |  | 2 | 3 |
| `sentencias` | 4 | E203 | 4 | 4 | 4 |  |  |  |  |  |  |  |  |  |  | 5 |
| `sentencia` | 6 |  | 7 | 7 | 7 |  |  |  |  |  |  |  |  |  |  |  |
| `bloque_si` | 8 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| `luces` | 24* | 10 | 9 | 9 | 9 |  |  |  |  |  |  |  |  |  |  | E202 |
| `luz` |  |  | 11 | 11 | 11 |  |  |  |  |  |  |  |  |  |  |  |
| `color` |  |  | 12 | 13 | 14 |  |  |  |  |  |  |  |  |  |  |  |
| `condicion` |  |  |  |  |  | 15 | 15 |  |  |  |  |  |  |  |  |  |
| `op_rel` |  |  |  |  |  |  |  |  | 16 | 17 | 18 | 19 | 20 | 21 |  |  |
| `operando` |  |  |  |  |  | 22 | 23 |  |  |  |  |  |  |  |  |  |

### 3.4 Algoritmo

Se empieza con la pila `$ programa` y el primer token. En cada paso, con la cima `X` y el
token actual `a`: si `X = a = $` se acepta; si `X` es un terminal igual a `a`, se empareja (se
saca `X` y se pide el siguiente token); si `X` es un no terminal y `M[X, a]` tiene la producción
`X → Y1 … Yn`, se saca `X` y se meten `Yn … Y1`; en cualquier otro caso hay un error. Cada
producción aplicada agrega hijos al **árbol de derivación**, y del árbol se obtiene el AST.

### 3.5 Manejo de errores sintácticos

- **Detección:** celda vacía de la matriz o terminal distinto del token actual.
- **Informe:** línea, columna, lo que se esperaba y lo que se encontró, con la línea marcada.
- **Corrección sugerida (recuperación por frase):** se busca una corrección de un solo token
  (cambiar, insertar o borrar) y se comprueba con la misma matriz; si existe, se muestra como
  «¿Quiso decir…?».
- **Recuperación (modo pánico):** el símbolo de sincronización es el fin de línea. Se descarta
  el resto de la línea y, si la instrucción ya había empezado, se saca de la pila todo hasta el
  `salto` que la cierra. Así hay un solo error por línea y el análisis continúa en la siguiente.
- **Producción de error:** un `SI` dentro de un bloque usa la producción 24: se analiza el
  bloque interno completo (para que su `FIN` no cierre el de afuera) y se reporta TR-E204.
- **Sin errores espurios:** un token ERROR que no se puede corregir no se reporta otra vez, y
  los errores de bloque que provoca una línea descartada por un error léxico tampoco (DI-02).

**Tokens ERROR (DI-24).** Ninguna celda acepta un token ERROR. Si el léxico propone qué se quiso
escribir (`Verde` → `VERDE`, `Fin` → `FIN`, `=` → `==`, `60seg` → `60s`, `mi-variable` →
`mi_variable`) y la matriz acepta esa propuesta en ese punto, el parser reporta un TR-E201 en el
mismo lugar («se encontró 'Verde', que no es una palabra reservada»), con la línea corregida, y
**sigue analizando con el token corregido** (recuperación por frase). Así se revisa el resto de
la línea y el `SI` o el `FIN` corregido cuenta en la estructura de los bloques. Si no hay una
propuesta que encaje, el parser no reporta nada nuevo (el léxico ya lo hizo), lo anota y
descarta el resto de la línea; si esa línea empezaba con `SI` o `FIN`, el error de bloque que
provoca más abajo (TR-E202, TR-E203 o TR-E204) tampoco se reporta.

**Cadenas.** El léxico reconoce cadenas, pero ninguna producción de la versión 1 las usa. Una
cadena donde se espera una instrucción produce TR-E201.

### 3.6 Formato de los mensajes sintácticos

```
error: obra.trf:1:10: se esperaba un operador relacional (>, <, >=, <=, ==, !=); se encontró '40' [TR-E201]
    SI autos 40
             ^~
    ¿Quiso decir: SI autos > 40 ?
```

Si no hay una corrección de un solo token, la última línea es `sugerencia: …`. Si la corrección
ocupa dos líneas (por ejemplo, dos instrucciones en una línea), se muestran debajo de
`¿Quiso decir?`. `<n>` en una corrección significa «un número».

## 4. Análisis semántico (fase 3)

Tipos: **entero** (conteos y constantes) y **duración** (segundos). La gramática impide
mezclarlos. La **tabla de declaraciones** (la tabla de la sección 7.3 de la Documentación técnica;
se llama así para no confundirla con la tabla de símbolos del léxico) se precarga con:

| Identificador | Categoría | Tipo | Ámbito | Atributos |
|---|---|---|---|---|
| `autos` | sensor | entero | sensores | Solo lectura; valor ≥ 0; lo asigna el simulador al inicio de cada ciclo |
| `VERDE` | acción | (duración) → luz | integrado | Emite luz verde |
| `AMARILLO` | acción | (duración) → luz | integrado | Emite luz amarilla |
| `ROJO` | acción | (duración) → luz | integrado | Emite luz roja |

| Regla | Comprobación | Diagnóstico |
|---|---|---|
| S-01 | Todo `ID` de una condición es un sensor de la tabla de declaraciones (en la versión 1, solo `autos`) | TR-E301 |
| S-02 | Toda duración cumple 1 s ≤ d ≤ 3600 s | TR-E302 |
| S-03 | Todo entero cabe en 32 bits con signo (≤ 2 147 483 647) | TR-E303 |
| S-04 | Condición siempre verdadera o siempre falsa (dos constantes, el sensor contra sí mismo, o imposible porque `autos` ≥ 0) | TR-W301 |
| S-05 | Bloque `SI` sin luces | TR-W302 |
| S-06 | `VERDE` seguido directamente de `ROJO` en la misma secuencia | TR-W303 |
| S-07 | Dos bloques cuyas condiciones pueden cumplirse con el mismo valor de `autos` | TR-W304 |

S-07 se resuelve con intervalos: `autos > 40` es [41, ∞), `autos != 5` es [0, 4] ∪ [6, ∞), y
dos conjuntos que se cruzan indican solapamiento. Los códigos TR-E detienen la compilación;
los TR-W son advertencias. El análisis semántico se ejecuta solo si las fases 1 y 2 no tienen errores.

## 5. Catálogo de diagnósticos

| Código | Fase | Descripción |
|---|---|---|
| TR-E001 | lectura | archivo inaccesible, extensión distinta de .trf o no UTF-8 |
| TR-E101 | léxica | carácter ilegal u operador incompleto |
| TR-E102 | léxica | número o duración mal formados |
| TR-E103 | léxica | palabra no reconocida |
| TR-E104 | léxica | identificador de más de 31 caracteres |
| TR-E105 | léxica | identificador con caracteres inválidos |
| TR-E106 | léxica | literal de cadena no cerrada |
| TR-E107 | léxica | comentario de bloque no cerrado |
| TR-E108 | léxica | secuencia de escape inválida |
| TR-E201 | sintáctica | token esperado o inesperado |
| TR-E202 | sintáctica | bloque SI sin FIN |
| TR-E203 | sintáctica | FIN sin SI |
| TR-E204 | sintáctica | SI anidado |
| TR-E301 | semántica | identificador no declarado (no es un sensor) |
| TR-E302 | semántica | duración fuera de rango (1 s a 3600 s) |
| TR-E303 | semántica | entero fuera de rango (32 bits con signo) |
| TR-W301 | semántica | condición constante (siempre verdadera o siempre falsa) |
| TR-W302 | semántica | bloque SI vacío |
| TR-W303 | semántica | secuencia sin AMARILLO entre VERDE y ROJO (orientativa) |
| TR-W304 | semántica | condiciones solapadas |
| TR-E401 | código final | operación del TAC no admitida por el generador |
| TR-R101 | simulación | escenario inexistente, no UTF-8 o sin columnas ciclo,autos |
| TR-R102 | simulación | conteo que no es un entero no negativo |
| TR-R201 | simulación | no se puede escribir la salida o la ruta sale del directorio de trabajo |

Los códigos TR-E401 y TR-R1xx/TR-R2xx pertenecen a fases pendientes (hitos H5 y H6).

Los errores léxicos usan el formato de la sección 2.7 y los sintácticos el de la sección 3.6.
Los semánticos conservan el formato del Anexo A de la Documentación técnica:

```
obra.trf:2:11: error TR-E302 [fase semántica]: duración fuera de rango: 0 s (se permite de 1 s a 3600 s)
 2 |     VERDE 0s
   |           ^~
 sugerencia: una luz debe durar al menos 1 s
```
