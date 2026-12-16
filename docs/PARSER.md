# Analizador sintáctico de TRAFFIC

Este documento explica el analizador sintáctico (fase 2, hito H3): qué tipo de analizador es y
por qué, cómo se calculan FIRST, FOLLOW y la matriz predictiva, cómo trabaja la pila, cómo se
construyen el árbol de derivación y el AST, y cómo se manejan los errores. También dice qué se
tomó del proyecto GameScript y cómo se adaptó.

Las tablas de este documento se generan desde el código (`traffic/compiler/gramatica.py`) y los
ejemplos son salidas reales del programa. La prueba `tests/test_estructura.py` verifica que las
tablas sigan coincidiendo con el código.

## Resumen

- **Tipo:** descendente **predictivo no recursivo** (LL(1) dirigido por tabla): una pila y la matriz M.
- **Gramática:** la EBNF de la Documentación técnica reescrita en BNF, con 23 producciones numeradas y LL(1), sin conflictos.
- **FIRST, FOLLOW y matriz:** se calculan en el código con los algoritmos del curso (punto fijo); no se escriben a mano.
- **Salidas:** la traza de la pila (paso a paso), el árbol de derivación y el AST.
- **Errores:** modo pánico por línea para recuperarse, corrección de un token comprobada con la matriz («¿Quiso decir…?») y una producción de error para el SI anidado.
- **Palabras mal escritas:** si el léxico detecta `Verde`, `VERDDE`, `Fin` o `=`, propone lo que se quiso escribir. El sintáctico reporta su propio error, con la corrección, y sigue analizando como si dijera `VERDE`, `FIN` o `==`. Así no se pierde la línea ni la estructura de los bloques (sección 9.5).
- **Ver:** `python -m traffic gramatica`, `python -m traffic inspeccionar programa.trf --fase traza | derivacion | ast`, y en la ventana, la pestaña **Análisis sintáctico**.

## 1. ¿Ascendente o descendente?

Se eligió un analizador **descendente predictivo por tabla**, por estas razones:

1. **La gramática ya es LL(1).** No tiene recursión por la izquierda y cada alternativa empieza con un token distinto (`SI` o un color; `id` o `entero`). Basta un token de anticipación para decidir.
2. **Es el que usa FIRST, FOLLOW y la matriz predictiva.** La matriz sale directamente de esos conjuntos, y se puede mostrar completa: 11 renglones × 16 columnas.
3. **Los mensajes de error salen de la tabla.** Cuando una celda está vacía, la fila de la matriz dice exactamente qué tokens se esperaban.
4. **El árbol se construye en el orden de la derivación.** Cada expansión de la traza es un nodo del árbol de derivación, de arriba abajo y de izquierda a derecha (derivación por la izquierda).
5. **Un analizador ascendente sería más grande sin ganar nada.** Un LR(0)/SLR necesitaría el autómata de ítems y las tablas ACCIÓN e IR_A, con decenas de estados para esta gramática, y sus errores son más difíciles de explicar («estado 17»). Su ventaja, aceptar gramáticas con recursión por la izquierda, no hace falta aquí.

La versión anterior (0.6) era **descendente recursiva**, como GameScript: un método por regla. Es igual de potente (también LL(1)), pero la tabla queda escondida en los `if` de cada método. Con la tabla explícita se ven FIRST, FOLLOW, la matriz y la pila paso a paso. Los diagnósticos son los mismos: se comprobó con 60 000 programas generados al azar (sección 10).

## 2. Qué se tomó de GameScript y cómo se adaptó

| Elemento del analizador de GameScript | En TRAFFIC |
|---|---|
| Parser descendente recursivo, un método por no terminal | Descendente **por tabla**: los no terminales son renglones de la matriz (sección 1) |
| Gramática documentada en el encabezado de `parser.py` | Gramática BNF numerada en `gramatica.py`, en la especificación y en `docs/gramatica.md` |
| Modo pánico con un conjunto de sincronización (palabras clave, `}`, EOF) | Modo pánico con el **fin de línea** como sincronización, porque en TRAFFIC cada instrucción ocupa una línea |
| Los tokens ERROR del léxico se saltan sin duplicar el error | Si el léxico propone qué se quiso escribir y encaja en la matriz, el parser lo **corrige**, lo reporta como error sintáctico y sigue (sección 9.5). Si no, hace como GameScript: lo anota, no lo reporta otra vez y descarta la línea |
| `ParseError` con línea, columna, «encontrado» y sugerencia | `Diagnostico` con línea, columna, «se esperaba … se encontró …», sugerencia y **corrección comprobada** |
| `_verificar_continuacion`: todos los argumentos en la misma línea | No hace falta código aparte: la gramática pide `salto` al final de cada instrucción |
| «tokens inesperados al final» | Celda `M[sentencias, a]` vacía, o `$` en la cima con más entrada |
| Catálogo de códigos con descripción, categoría, sugerencia y ejemplo | `CATALOGO_SINTACTICO`: TR-E201 a TR-E204 con **categorías** según la celda que detecta el error (sección 9.5) |
| Lista de errores que «no aplican» al lenguaje | `NO_APLICA_SINTACTICO` (sección 9.6) |
| Pestaña «Catálogo» en la ventana | Pestaña **Diagnósticos → Catálogo de errores sintácticos**; al hacer clic se carga el ejemplo |
| «AST parcial (hubo errores)» | La pestaña AST avisa «AST parcial»; el árbol de derivación marca en naranja los nodos con error |

## 3. Archivos

| Archivo | Contenido |
|---|---|
| `traffic/compiler/gramatica.py` | **Nuevo.** Producciones, cálculo de FIRST y FOLLOW, construcción de la matriz y verificación LL(1) |
| `traffic/compiler/parser.py` | Reescrito: máquina predictiva (pila + matriz), traza, manejo de errores, correcciones y paso del árbol al AST |
| `traffic/compiler/derivacion.py` | **Nuevo.** Nodo del árbol de derivación y su presentación en texto, JSON y DOT (Graphviz) |
| `traffic/compiler/diagnostics.py` | Formato de los mensajes sintácticos, campo `correccion`, catálogo y lista de «no aplica» |
| `traffic/compiler/cli.py` | Comando `gramatica` y fases `traza` y `derivacion` |
| `traffic/gui.py` | Pestañas agrupadas por fase; nuevos apartados Gramática, Matriz predictiva, Traza, Árbol de derivación y Catálogo |
| `tests/test_gramatica.py` | **Nuevo.** FIRST y FOLLOW contra los calculados a mano, condiciones LL(1) y celdas |
| `tests/test_parser.py` | Pruebas nuevas de la traza, el árbol, las correcciones y el catálogo |

## 4. Gramática

La EBNF de la sección 6.6 se reescribe en BNF así:

- `{ sentencia }` → `sentencias → sentencia sentencias | ε` (recursión por la derecha: la recursión por la izquierda no sirve en un analizador descendente).
- `{ luz }` → `luces → luz luces | ε`.
- `[ SALTO ]` → `saltos → salto | ε`.
- `fin_de_linea = SALTO | (nada, si sigue el fin de archivo)` → simplemente `salto`. El analizador agrega un **salto virtual** antes del fin de archivo si la última línea no lo tiene (DI-20). Si se dejara `fin_de_linea → ε`, la matriz pondría ε en todo FOLLOW, y aceptaría `VERDE 5s ROJO 3s` en una sola línea.

En las producciones, los terminales se escriben como símbolos: `SI` es el token `KW_SI`, `id` es `ID`, `entero` es `ENTERO`, `tiempo` es `TIEMPO`, `salto` es `SALTO` y `$` es `FIN_ARCHIVO`.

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

## 5. Conjuntos FIRST y FOLLOW

**FIRST(α)** son los terminales con que puede empezar lo que deriva α (y ε si α puede derivar la cadena vacía). **FOLLOW(A)** son los terminales que pueden aparecer justo después de A. Se calculan por punto fijo: se aplican las reglas a todas las producciones una y otra vez hasta que ningún conjunto crece.

- **FIRST:** para A → X1 X2 … Xn se agrega FIRST(X1) − {ε}; si X1 puede derivar ε, también FIRST(X2) − {ε}, y así; si todos pueden derivar ε, se agrega ε.
- **FOLLOW:** $ ∈ FOLLOW(programa). Para A → α B β: FIRST(β) − {ε} ⊆ FOLLOW(B), y si β puede derivar ε, FOLLOW(A) ⊆ FOLLOW(B).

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

`tests/test_gramatica.py` compara estos conjuntos con los calculados a mano.

## 6. Matriz predictiva

Para cada producción A → α: M[A, a] = A → α para cada terminal a de FIRST(α); y si ε ∈ FIRST(α), M[A, b] = A → α para cada b de FOLLOW(A). Si dos producciones cayeran en la misma celda, la gramática no sería LL(1); `CONFLICTOS` está vacío.

Número: la producción que se aplica. `24*`: producción de error (SI anidado). `E202` y `E203`: error específico. Celda vacía: error TR-E201.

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

## 7. Cómo trabaja el analizador

```
pila = [$, programa]          a = primer token
repetir:
    X = cima de la pila
    si X = $ y a = $            → aceptar
    si X es un terminal:
        si X = a                → emparejar: sacar X, pedir el siguiente token al léxico
        si no                   → error
    si X es un no terminal:
        si M[X, a] = X → Y1 … Yn → sacar X y meter Yn … Y1 (Y1 queda en la cima)
        si no                   → error
```

El analizador pide cada token al léxico cuando lo necesita (`siguiente_token()`), igual que antes. Cada renglón de la traza muestra la pila **antes** de la acción (la cima a la derecha), lo que falta de la entrada y la acción. Programa:

```
SI autos > 40
    VERDE 60s
FIN
```

Traza (`python -m traffic inspeccionar ejemplo.trf --fase traza`):

```
Traza del analizador sintáctico predictivo de ejemplo.trf (25 pasos)

Paso  Pila                                              Entrada                                      Acción
-----------------------------------------------------------------------------------------------------------------------------------------
   1  $ programa                                        SI id > entero salto VERDE tiempo … $        M[programa, SI] = 1:  programa → saltos sentencias
   2  $ sentencias saltos                               SI id > entero salto VERDE tiempo … $        M[saltos, SI] = 3:  saltos → ε
   3  $ sentencias                                      SI id > entero salto VERDE tiempo … $        M[sentencias, SI] = 4:  sentencias → sentencia sentencias
   4  $ sentencias sentencia                            SI id > entero salto VERDE tiempo … $        M[sentencia, SI] = 6:  sentencia → bloque_si
   5  $ sentencias bloque_si                            SI id > entero salto VERDE tiempo … $        M[bloque_si, SI] = 8:  bloque_si → SI condicion salto luces FIN salto
   6  $ sentencias salto FIN luces salto condicion SI   SI id > entero salto VERDE tiempo … $        emparejar SI
   7  $ sentencias salto FIN luces salto condicion      id > entero salto VERDE tiempo salto … $     M[condicion, id] = 15:  condicion → operando op_rel operando
   8  … salto FIN luces salto operando op_rel operando  id > entero salto VERDE tiempo salto … $     M[operando, id] = 22:  operando → id
   9  …encias salto FIN luces salto operando op_rel id  id > entero salto VERDE tiempo salto … $     emparejar id
  10  …entencias salto FIN luces salto operando op_rel  > entero salto VERDE tiempo salto FIN … $    M[op_rel, >] = 21:  op_rel → >
  11  $ sentencias salto FIN luces salto operando >     > entero salto VERDE tiempo salto FIN … $    emparejar >
  12  $ sentencias salto FIN luces salto operando       entero salto VERDE tiempo salto FIN salto $  M[operando, entero] = 23:  operando → entero
  13  $ sentencias salto FIN luces salto entero         entero salto VERDE tiempo salto FIN salto $  emparejar entero
  14  $ sentencias salto FIN luces salto                salto VERDE tiempo salto FIN salto $         emparejar salto
  15  $ sentencias salto FIN luces                      VERDE tiempo salto FIN salto $               M[luces, VERDE] = 9:  luces → luz luces
  16  $ sentencias salto FIN luces luz                  VERDE tiempo salto FIN salto $               M[luz, VERDE] = 11:  luz → color tiempo salto
  17  $ sentencias salto FIN luces salto tiempo color   VERDE tiempo salto FIN salto $               M[color, VERDE] = 12:  color → VERDE
  18  $ sentencias salto FIN luces salto tiempo VERDE   VERDE tiempo salto FIN salto $               emparejar VERDE
  19  $ sentencias salto FIN luces salto tiempo         tiempo salto FIN salto $                     emparejar tiempo
  20  $ sentencias salto FIN luces salto                salto FIN salto $                            emparejar salto
  21  $ sentencias salto FIN luces                      FIN salto $                                  M[luces, FIN] = 10:  luces → ε
  22  $ sentencias salto FIN                            FIN salto $                                  emparejar FIN
  23  $ sentencias salto                                salto $                                      emparejar salto
  24  $ sentencias                                      $                                            M[sentencias, $] = 5:  sentencias → ε
  25  $                                                 $                                            aceptar
```

## 8. Árbol de derivación y AST

Cada vez que el analizador aplica una producción, el nodo del no terminal recibe un hijo por cada símbolo del lado derecho (o una hoja ε). Cada vez que empareja un terminal, la hoja guarda el token. Leídas de izquierda a derecha, las hojas son los tokens del programa. Entre corchetes, la producción aplicada (`--fase derivacion`):

```
programa  [1]
├── saltos  [3]
│   └── ε
└── sentencias  [4]
    ├── sentencia  [6]
    │   └── bloque_si  [8]
    │       ├── SI  (1:1)
    │       ├── condicion  [15]
    │       │   ├── operando  [22]
    │       │   │   └── id 'autos'  (1:4)
    │       │   ├── op_rel  [21]
    │       │   │   └── >  (1:10)
    │       │   └── operando  [23]
    │       │       └── entero '40'  (1:12)
    │       ├── salto  (1:14)
    │       ├── luces  [9]
    │       │   ├── luz  [11]
    │       │   │   ├── color  [12]
    │       │   │   │   └── VERDE  (2:5)
    │       │   │   ├── tiempo '60s'  (2:11)
    │       │   │   └── salto  (2:14)
    │       │   └── luces  [10]
    │       │       └── ε
    │       ├── FIN  (3:1)
    │       └── salto  (3:4)
    └── sentencias  [5]
        └── ε
```

El mismo árbol dibujado con Graphviz (`--fase derivacion --formato dot`):

![Árbol de derivación](derivacion_ejemplo.png)

El **AST** se obtiene del árbol de derivación quitando lo que solo sirve para la sintaxis (saltos, listas recursivas, no terminales de un solo hijo). Es el que usa el análisis semántico (`--fase ast`):

```
PROGRAMA
└── BLOQUE_SI (línea 1)
    ├── CONDICION >
    │   ├── IDENTIFICADOR(autos)
    │   └── ENTERO(40)
    └── LUZ VERDE 60s (línea 2)
```

## 9. Manejo de errores sintácticos

### 9.1 Los cuatro requisitos

| Requisito | Cómo se cumple |
|---|---|
| 1. Detectar el error con precisión | En el primer token que no puede continuar: una celda vacía de la matriz o un terminal distinto. LL(1) detecta el error tan pronto como el prefijo leído deja de ser válido |
| 2. Reportarlo con un mensaje útil | Línea, columna, qué se esperaba (sale de la fila de la matriz) y qué se encontró; la línea con la marca; la corrección o la sugerencia |
| 3. Recuperarse para continuar | Modo pánico hasta el fin de línea; el análisis sigue en la línea siguiente con la pila ajustada |
| 4. No generar errores espurios | Un solo error por línea en el modo pánico; un token ERROR sin corrección no se reporta otra vez; uno corregido no rompe los bloques; la regla anticascada (DI-02) quita los errores causados por una línea descartada |

### 9.2 Estrategia elegida

| Estrategia | ¿Se usa? | Para qué |
|---|---|---|
| 1. Recuperación en pánico | **Sí**, para continuar | El símbolo de sincronización es `salto`. Es la que mejor se adapta, porque en TRAFFIC cada instrucción ocupa una línea: descartar el resto de la línea pierde solo esa instrucción |
| 2. Recuperación por frase | **Sí**, para sugerir y para los tokens ERROR | En un error sintáctico se prueba cambiar, insertar o borrar **un** token en el lugar del error, y se comprueba con la misma matriz que la línea corregida sea válida; si lo es, se muestra «¿Quiso decir…?» (solo se sugiere). En un token ERROR con propuesta del léxico (`Verde` → VERDE) sí se aplica: el parser sigue con el token corregido (sección 9.5) |
| 3. Producciones de error | **Sí**, para el SI anidado | La celda vacía M[luces, SI] tiene la producción 24 `luces → bloque_si luces`. Así el bloque interno se analiza completo, su FIN no cierra el de afuera y se reporta TR-E204 |
| 4. Corrección global | No | Es costosa (O(n³)) y aquí no aporta: los errores de TRAFFIC son locales a una línea |

**Cómo se ajusta la pila en el modo pánico.** Se descartan los tokens hasta el `salto`. Si la instrucción aún no había empezado (el error está en su primer token), la pila no cambia y se continúa con la línea siguiente. Si ya había empezado, se saca de la pila todo hasta el `salto` que la cierra, que se empareja con el `salto` de la entrada. Con `$` dentro de un bloque (M[luces, $]) se reporta TR-E202 y se saca lo que faltaba del bloque.

### 9.3 Formato de los mensajes

Sigue el formato propuesto: `error: archivo:línea:columna: mensaje [código]`, la línea del programa, la marca bajo el token y «¿Quiso decir…?» o la sugerencia. `<n>` en una corrección significa «un número».

### 9.4 Ejemplo con varios errores

```
SI autos 40
    VERDE 60
    AMARILLO 5s ROJO 3s
    SI autos > 9
        ROJO 2s
    FIN
FIN
FIN
verde 5s
```

Diagnósticos (`--fase errores`): cada línea con error se reporta una vez y el análisis continúa.

```
Diagnósticos: 6 errores y 0 advertencias (fase sintáctica: 6)

error: errores.trf:1:10: se esperaba un operador relacional (>, <, >=, <=, ==, !=); se encontró '40' [TR-E201]
    SI autos 40
             ^~
    ¿Quiso decir: SI autos > 40 ?

error: errores.trf:2:11: se esperaba una duración; se encontró el número '60' [TR-E201]
        VERDE 60
              ^~
    ¿Quiso decir: VERDE 60s ?

error: errores.trf:3:17: se esperaba fin de línea después de AMARILLO 5s; se encontró 'ROJO' [TR-E201]
        AMARILLO 5s ROJO 3s
                    ^~~~
    ¿Quiso decir?
            AMARILLO 5s
            ROJO 3s

error: errores.trf:4:5: SI anidado: el bloque de la línea 1 sigue abierto [TR-E204]
        SI autos > 9
        ^~
    sugerencia: cierre el bloque de la línea 1 con FIN antes de abrir otro

error: errores.trf:8:1: FIN sin SI: no hay ningún bloque abierto que cerrar [TR-E203]
    FIN
    ^~~
    sugerencia: borre este FIN o agregue antes la línea SI <condición>

error: errores.trf:9:1: se esperaba SI o una luz (VERDE, AMARILLO, ROJO); se encontró 'verde' [TR-E201]
    verde 5s
    ^~~~~
    ¿Quiso decir: VERDE 5s ?

El análisis semántico no se ejecutó: primero corrija los errores léxicos y sintácticos.
```

Los pasos de recuperación en la traza:

```
  10  …entencias salto FIN luces salto operando op_rel  entero salto VERDE entero salto AMARILLO ti…  error TR-E201: modo pánico, se descarta entero hasta el fin de línea; se saca de la pila op_rel operando salto
  15  $ sentencias salto FIN luces salto tiempo         entero salto AMARILLO tiempo ROJO tiempo sa…  error TR-E201: modo pánico, se descarta entero hasta el fin de línea; se saca de la pila tiempo salto
  21  $ sentencias salto FIN luces salto                ROJO tiempo salto SI id > entero … $          error TR-E201: modo pánico, se descarta ROJO tiempo hasta el fin de línea; se saca de la pila salto
  22  $ sentencias salto FIN luces                      SI id > entero salto ROJO tiempo … $          M[luces, SI] = 24*:  luces → bloque_si luces   (producción de error, TR-E204)
  45  $ sentencias                                      FIN salto id tiempo salto $                   error TR-E203: modo pánico, se descarta FIN hasta el fin de línea
  46  $ sentencias                                      id tiempo salto $                             error TR-E201: modo pánico, se descarta id tiempo hasta el fin de línea
```

El AST conserva lo que sí se pudo analizar (las instrucciones con error se omiten; el SI anidado se descarta):

```
PROGRAMA
└── BLOQUE_SI (línea 1)
    └── LUZ AMARILLO 5s (línea 3)
```

Errores léxicos sin propuesta: el parser no los reporta otra vez. El 4@0 de la línea 1 y la línea 3, que empieza con @, solo producen los errores léxicos (las palabras mal escritas, en cambio, se corrigen: sección 9.5):

```
SI autos > 4@0
    VERDE 60s
@ ROJO 3s
FIN
```

```
Diagnósticos: 2 errores y 0 advertencias (fase léxica: 2)

Error léxico [línea 1, columna 13]: Carácter ilegal '@'
 --> SI autos > 4@0
                 ^
     TR-E101 · sugerencia: use solo letras sin acento, dígitos, operadores relacionales, # o /* */ para comentarios y comillas para cadenas

Error léxico [línea 3, columna 1]: Carácter ilegal '@'
 --> @ ROJO 3s
     ^
     TR-E101 · sugerencia: use solo letras sin acento, dígitos, operadores relacionales, # o /* */ para comentarios y comillas para cadenas

El análisis semántico no se ejecutó: primero corrija los errores léxicos y sintácticos.
```

### 9.5 Palabras mal escritas y otros tokens ERROR (recuperación por frase)

Un error léxico también puede afectar la sintaxis. Si en lugar de `SI` dice `Si`, el léxico lo reporta («palabra no reconocida»), pero además la línea queda sin la palabra que define su estructura. Antes de la versión 0.8, el sintáctico descartaba esa línea completa. Por eso no reportaba nada y perdía la estructura: un `Si autos 40` no avisaba que faltaba el operador, y con un `FiN` la luz de la línea siguiente se metía al bloque.

Ahora trabajan juntos:

1. **El léxico propone** qué se quiso escribir y lo guarda en el token ERROR (`Token.propuesta`):

   | Error léxico | Ejemplo | Propuesta |
   |---|---|---|
   | TR-E103 palabra no reconocida | `Verde`, `VERDDE`, `VEDRE`, `AMARIYO`, `Fin` | La palabra reservada más parecida: solo cambian las mayúsculas o hay 1 letra de diferencia (2 en AMARILLO). SI solo por mayúsculas. Si dos quedan igual de cerca, ninguna |
   | TR-E103 palabra pegada | `SIautos`, `VERDE60s` | Las dos partes: `SI autos`, `VERDE 60s` |
   | TR-E101 operador incompleto | `=`, `!` | `==`, `!=` |
   | TR-E102 duración mal formada | `60seg`, `60S` | `60s` |
   | TR-E105 identificador inválido | `mi-variable`, `año` | `mi_variable`, `ano` |
   | TR-E104 identificador largo | (más de 31 letras) | El mismo identificador |

2. **El sintáctico la comprueba con la matriz:** la propuesta, junto con el token que sigue, debe encajar en ese punto. Una palabra reservada basta con que encaje ella sola, porque define la estructura de la línea.
3. **Si encaja**, el sintáctico reporta un **TR-E201** en el mismo lugar («se encontró 'Verde', que no es una palabra reservada»), con la línea completa corregida, y **sigue analizando como si dijera VERDE**. En la traza aparece como «recuperación por frase» y en el árbol de derivación la hoja dice «corregido de 'Verde'». Si el texto no cambia (identificador largo), no se reporta un error nuevo, porque el token sí es un identificador.
4. **Si no hay propuesta o no encaja** (por ejemplo `@`, `Hola`, o `=>`, donde `==` seguido de `>` no tiene sentido), el sintáctico no reporta nada nuevo y descarta la línea, como antes.

Ejemplo:

```
Si autos 40
    VERDDE 60s
FiN
ROJO 3s
```

```
Diagnósticos: 7 errores y 0 advertencias (fase léxica: 3, fase sintáctica: 4)

Error léxico [línea 1, columna 1]: Palabra no reconocida 'Si'
 --> Si autos 40
     ^~
     TR-E103 · sugerencia: ¿quiso decir SI?

error: mal.trf:1:1: se esperaba SI o una luz (VERDE, AMARILLO, ROJO); se encontró 'Si', que no es una palabra reservada [TR-E201]
    Si autos 40
    ^~
    ¿Quiso decir: SI autos > 40 ?

error: mal.trf:1:10: se esperaba un operador relacional (>, <, >=, <=, ==, !=); se encontró '40' [TR-E201]
    Si autos 40
             ^~
    ¿Quiso decir: SI autos > 40 ?

Error léxico [línea 2, columna 5]: Palabra no reconocida 'VERDDE'
 -->     VERDDE 60s
         ^~~~~~
     TR-E103 · sugerencia: ¿quiso decir VERDE?

error: mal.trf:2:5: se esperaba una luz (VERDE, AMARILLO, ROJO) o FIN; se encontró 'VERDDE', que no es una palabra reservada [TR-E201]
        VERDDE 60s
        ^~~~~~
    ¿Quiso decir: VERDE 60s ?

Error léxico [línea 3, columna 1]: Palabra no reconocida 'FiN'
 --> FiN
     ^~~
     TR-E103 · sugerencia: ¿quiso decir FIN?

error: mal.trf:3:1: se esperaba una luz (VERDE, AMARILLO, ROJO) o FIN; se encontró 'FiN', que no es una palabra reservada [TR-E201]
    FiN
    ^~~
    ¿Quiso decir: FIN ?

El análisis semántico no se ejecutó: primero corrija los errores léxicos y sintácticos.
```

Con la corrección, la línea 1 se sigue analizando: por eso aparece también que falta el operador. Y el `FiN` cierra el bloque, así que `ROJO 3s` queda fuera de él:

```
PROGRAMA
├── BLOQUE_SI (línea 1)
│   └── LUZ VERDE 60s (línea 2)
└── LUZ ROJO 3s (línea 4)
```

### 9.6 Catálogo de errores sintácticos

TRAFFIC conserva los cuatro códigos de la Documentación técnica. El TR-E201 se divide en categorías según la celda que lo detecta, como el catálogo de GameScript. Cada ejemplo es un programa real: `tests/test_parser.py` verifica que produzca ese código, esa categoría y esa corrección.

| Código | Categoría | Lo detecta | Ejemplo | Sugerencia o corrección |
|---|---|---|---|---|
| TR-E201 | Instrucción inválida | `M[sentencias, a] vacía` | `autos > 40` | SI autos > 40 |
| TR-E201 | Instrucción inválida en un bloque | `M[luces, a] vacía` | `SI autos > 40 ⏎     60s ⏎ FIN` | VERDE 60s |
| TR-E201 | Operando esperado | `M[condicion, a] o M[operando, a] vacía` | `SI autos > 40s ⏎ FIN` | SI autos > 40 |
| TR-E201 | Operador relacional esperado | `M[op_rel, a] vacía` | `SI autos 40 ⏎ FIN` | SI autos > 40 |
| TR-E201 | Duración esperada | `emparejar tiempo` | `VERDE 60` | VERDE 60s |
| TR-E201 | Fin de línea esperado | `emparejar salto` | `VERDE 60s ROJO 30s` | VERDE 60s ⏎ ROJO 30s |
| TR-E201 | Palabra reservada mal escrita | `token ERROR · recuperación por frase` | `Si autos > 40 ⏎     VERDE 60s ⏎ FIN` | SI autos > 40 |
| TR-E201 | Operador mal escrito | `token ERROR · recuperación por frase` | `SI autos = 40 ⏎ FIN` | SI autos == 40 |
| TR-E201 | Duración mal escrita | `token ERROR · recuperación por frase` | `VERDE 60seg` | VERDE 60s |
| TR-E201 | Identificador inválido | `token ERROR · recuperación por frase` | `SI mi-variable > 40 ⏎ FIN` | SI mi_variable > 40 |
| TR-E202 | Bloque SI sin FIN | `M[luces, $] vacía` | `SI autos > 40 ⏎     VERDE 60s` | agregue FIN al terminar las luces del bloque |
| TR-E203 | FIN sin SI | `M[sentencias, FIN] vacía` | `VERDE 60s ⏎ FIN` | borre este FIN o agregue antes la línea SI <condición> |
| TR-E204 | SI anidado | `M[luces, SI] = 24* (producción de error)` | `SI autos > 40 ⏎     SI autos > 80 ⏎     FIN ⏎ FIN` | cierre el primer bloque con FIN antes de abrir otro |

### 9.7 Errores que no aplican a TRAFFIC

- Llaves y paréntesis sin abrir o sin cerrar: los bloques van de SI a FIN
- Punto y coma o coma faltantes: cada instrucción termina con el fin de línea
- END faltante, ELSE sin IF, WHILE mal formado: solo existe SI … FIN
- Declaraciones incompletas: en la versión 1 no se declara nada (autos ya existe)
- Expresiones aritméticas o lógicas: la condición compara solo dos operandos
- Funciones, return, switch, for, clases, arreglos: no existen en el lenguaje

## 10. Diferencias con versiones anteriores

**Con la 0.7.1** (sección 9.5): se compararon 30 000 programas generados al azar con palabras, operadores y duraciones mal escritos. Los 25 726 en los que el sintáctico no corrigió ningún token dan exactamente los mismos diagnósticos y el mismo AST. En los demás, los errores léxicos son los mismos y se agrega el TR-E201 de cada corrección. También aparecen los errores que antes se perdían al descartar la línea: los de esa misma línea, y los de bloque que ahora sí se ven porque el `SI` o el `FIN` corregido cuenta en la estructura.

**Con la 0.6:**

Se compararon los diagnósticos (código, línea, columna y mensaje) y el AST de la versión 0.6 (descendente recursiva) y la 0.7 (por tabla) en 60 000 programas generados al azar, entre ellos 20 000 con estructura de líneas y errores insertados:

- **Iguales en todo**, salvo un caso: un `SI` en la **última línea, sin salto final**. Antes daba dos errores (TR-E202 «sin FIN» y TR-E201 «se esperaba fin de línea después de la condición»). Ahora solo da TR-E202, porque el salto virtual (DI-20) completa la línea. El segundo error era espurio: el problema real es el FIN que falta.
- **Mensajes:** los sintácticos usan el formato nuevo (sección 9.3), con «¿Quiso decir…?» cuando hay una corrección. El texto de cada mensaje no cambió.
