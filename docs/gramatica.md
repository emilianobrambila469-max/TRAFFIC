# Gramática LL(1) de TRAFFIC

Generado con `python -m traffic gramatica --formato markdown` a partir de `traffic/compiler/gramatica.py`.
En las producciones, los terminales se escriben como símbolos: `SI` es el token `KW_SI`, `id` es `ID`, `entero` es `ENTERO`, `tiempo` es `TIEMPO`, `salto` es `SALTO` y `$` es `FIN_ARCHIVO`.

## Producciones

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

## FIRST y FOLLOW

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

## Matriz predictiva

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
