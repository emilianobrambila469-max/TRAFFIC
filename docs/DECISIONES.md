# Registro de decisiones

Hay dos tipos de decisiones:

- **D-xx:** preguntas para la docente. Vienen de la Documentación técnica, sección 13.2.
- **DI-xx:** decisiones que se tomaron al implementar algo que la documentación no detallaba. Todas están **pendientes de aprobación del equipo**. Cada una dice dónde está en el código y qué prueba la cubre, para poder cambiarla sin romper lo demás.

## Pendientes con la docente

| ID | Pregunta | Recomendación del equipo | Estado |
|---|---|---|---|
| D-01 | ¿Se acepta Python como código final, o la fase 6 debe producir código nativo o ensamblador? | Python como destino principal y C como destino nativo si se pide | Abierta |
| D-02 | ¿La entrega final debe incluir `SINO`, condiciones compuestas o varias vías? | Mantenerlas fuera de la versión 1 para terminar las seis fases | Abierta |
| D-03 | ¿Se requiere una revisión formal de antecedentes? | Ampliar 3.4 con DSL de reglas de tránsito antes de afirmar originalidad | Abierta |

## Decisiones de implementación

### DI-01 · El parser pide los tokens bajo demanda
Sigue las secciones 7.1 y el Anexo C (Tema 4, p. 4). `Parser` llama a `Lexer.siguiente_token()` cada vez que consume un token, con un token de anticipación (LL(1)). Para las pruebas también acepta una lista de tokens.
*Código:* `compiler/parser.py`, `compiler/lexer.py` · *Pruebas:* `test_parser.py::TokensBajoDemanda`, `test_lexer.py::SiguienteToken`

### DI-02 · Sin errores en cascada entre las fases 1 y 2 (revisada en las versiones 0.5 y 0.8)
*Desde la versión 0.8, un token ERROR que el parser corrige con la propuesta del léxico sí produce un error sintáctico (DI-24). Lo que sigue aplica a los tokens ERROR sin corrección.*
- **Tokens ERROR:** el parser recibe los tokens ERROR y nunca los reporta como error sintáctico (DI-13).
- **Misma línea:** si una línea tiene un error léxico, tampoco se reportan otros errores sintácticos en ella; por ejemplo, en `VERDE 1@5s` el parser ve el ENTERO `1` donde esperaba una duración.
- **Línea descartada que empezaba con SI o FIN:** puede ser bien o mal escrito (`= SI …`, `Si autos > 40`, `Fin`). Cada línea así absorbe **un** error de bloque:
  - Si empezaba con `SI`, absorbe el «FIN sin SI» (TR-E203) posterior más cercano.
  - Si empezaba con `FIN`, absorbe el «SI sin FIN» (TR-E202) del bloque anterior y el «SI anidado» (TR-E204) posterior.

  Como cada línea absorbe uno solo, con tres `FIN` sueltos después de un `Si` se siguen reportando dos.

*Código:* `compiler/pipeline.py::_sin_cascada` · *Pruebas:* `test_parser.py::SinErroresEnCascada`, `test_lexer_especificacion.py::IntegracionConElParser`

### DI-03 · La fase semántica solo se ejecuta sin errores léxicos ni sintácticos
Sus reglas necesitan un AST completo. Si hay errores previos, la tabla de declaraciones queda vacía y la ventana y la CLI lo indican.
*Código:* `compiler/pipeline.py::compilar` · *Prueba:* `test_semantic.py::TablaDeSimbolos::test_no_se_ejecuta_con_errores_previos`

### DI-04 · Qué es una «secuencia» en S-06 (TR-W303)
Una secuencia es:
- Las luces de un mismo bloque, en orden.
- Las luces sueltas consecutivas, sin un bloque `SI` de por medio.

La advertencia se marca en el `ROJO`.
*Pruebas:* `test_semantic.py::test_s06_*`

### DI-05 · Solapamiento S-07 (TR-W304)
- **Una advertencia por par:** hay una advertencia por cada par de bloques cuyos conjuntos se cruzan, marcada en el `SI` del segundo bloque (Anexo A.2).
- **Bloques que no participan:** quedan fuera los bloques con una condición constante (ya tienen TR-W301) y los que tienen un error en la condición.

*Pruebas:* `test_semantic.py::test_s07_*`

### DI-06 · Alcance de S-04 (TR-W301)
Además de dos constantes (`5 > 3`), se detectan:
- **El sensor contra sí mismo:** `autos == autos`.
- **Condiciones imposibles o seguras porque `autos` ≥ 0:** `autos < 0` es siempre falsa y `autos >= 0` es siempre verdadera.

La marca abarca toda la condición.
*Pruebas:* `test_semantic.py::test_s04_*`

### DI-07 · TR-E303 solo para los enteros de las condiciones
Una duración enorme (`99999999999s`) se reporta como TR-E302, no como TR-E303, porque la regla de las duraciones es más específica.

### DI-08 · TR-E001 y códigos de salida
- **Rechazo en la CLI:** la CLI rechaza con TR-E001 y código de salida 2 un archivo que no existe, cuya extensión no es `.trf` o que no está en UTF-8.
- **Rechazo en la ventana:** la ventana también rechaza los archivos que no están en UTF-8.
- **Advertencias:** si solo hay advertencias, el código de salida es 0.

*Pruebas:* `test_cli.py`

### DI-09 · Los ejemplos válidos no tienen advertencias
Los programas de `ejemplos/validos/` deben compilar sin errores ni advertencias. Los casos con advertencias están en `ejemplos/errores/`, con su resultado esperado en `ejemplos/esperados.json`.

### DI-10 · Funciones pendientes visibles
Los comandos `compilar` y `simular`, y las fases `ir`, `ir-optimizada`, `optimizacion` y `codigo`, ya aparecen en la CLI de la sección 9.1. Por ahora responden que se implementan en H5 o H6, con código de salida 2. Los módulos de esas fases existen con su responsabilidad documentada y lanzan `NotImplementedError`.

## Decisiones de la mejora del analizador léxico (versión 0.5)

### DI-11 · Cadenas y comentarios de bloque en el léxico
La especificación del lexer pide detectar cadenas sin cerrar, comentarios `/* */` sin cerrar y escapes inválidos, pero TRAFFIC no tenía cadenas ni comentarios de bloque. El equipo decidió agregarlos al léxico:
- **CADENA:** `"…"` con los escapes `\n`, `\t`, `\"` y `\\`.
- **COMENTARIO_BLOQUE:** se descarta y puede ocupar varias líneas.

La gramática no cambia: una cadena donde se espera una instrucción da TR-E201.
*Código:* `compiler/lexer.py`, `compiler/tokens.py`

### DI-12 · Códigos nuevos TR-E105 a TR-E108
Son las categorías D (identificador con caracteres inválidos), B (cadena no cerrada), E (comentario no cerrado) y F (escape inválido) de la especificación. Los códigos TR-E101 a TR-E104 del Avance 2 no cambian.

### DI-13 · Los errores léxicos son tokens
Cada error produce un token `ERROR` en el arreglo de tokens y en la tabla de símbolos, además de su diagnóstico. El parser:
- **Reconoce el error:** anota el token ERROR en `errores_lexicos_vistos`.
- **No lo duplica:** no lo reporta otra vez como error sintáctico.
- **Se recupera:** descarta el resto de la línea.

Así, `SI autos => 25` ya no se lee como `SI autos > 25`, que era una condición que nadie escribió.
*Código:* `compiler/parser.py::Parser._error`

### DI-14 · Dos celdas de la tabla δ del Avance 2 cambian
δ(q0, _) y δ(q1, otro) ahora llevan a q13 (identificador inválido), para que `_x` o `mi-variable` sean un solo error en lugar de piezas que parecen identificadores válidos (requisito D de la especificación). Antes, `_x` daba TR-E101 + ID `x`, y `año` daba ID `a` + TR-E101 + ID `o`. Todo lo demás de la tabla del Avance 2 se conserva, y una prueba lo verifica celda por celda.

### DI-15 · Tabla de símbolos y tabla de declaraciones (revisada en la versión 0.6)
La especificación llama «tabla de símbolos» a la tabla de lexemas encontrados, y así se llama ahora en el código (`compiler/tabla_simbolos.py`, `TablaSimbolos`). En la versión 0.5 se llamaba «registro de lexemas» porque el nombre ya lo usaba la tabla del análisis semántico (sección 7.3). Desde la 0.6, por indicación del equipo, esa tabla se llama **tabla de declaraciones** (`compiler/declaraciones.py`, `TablaDeclaraciones`). La tabla de símbolos no anota los SALTO ni el FIN_ARCHIVO, porque no son lexemas del programa.
*Desviación de la sección 5.3:* `symbols.py` pasa a llamarse `declaraciones.py`.

### DI-16 · El SALTO sigue siendo un token
La especificación pide no generar tokens para los saltos de línea, pero en TRAFFIC el fin de línea termina cada instrucción, como el `;` en C, y la gramática lo necesita. Se conserva un SALTO por grupo de líneas; los saltos de más, los espacios y los comentarios se descartan.

### DI-17 · Formato de mensaje nuevo solo para los errores léxicos
Los errores léxicos usan el formato de la especificación, con `-->`, la línea original y la marca `^~~~`, más el código y la sugerencia. Los sintácticos y semánticos conservan el formato del Anexo A. *(En la versión 0.7 los sintácticos pasan a su propio formato: DI-21.)*

## Decisiones de la versión 0.6 (formato de las tablas)

### DI-18 · Nombres de los tokens y tablas del analizador léxico
Por indicación del equipo, con un ejemplo de formato:
- **Tabla de tokens solo de referencia:** cuatro columnas, Prioridad, Token, Patrón (Expresión Regular) y Acción. No tiene línea, columna ni recorrido del autómata, porque no depende del programa.
- **Nombres descriptivos en la columna Token** (`KEYWORD_SI`, `IDENTIFICADOR`, `OP_MAYOR_EQ`…). La columna Acción dice qué tipo recibe el sintáctico (`return KW_SI`, `return ID`), como en el ejemplo `KEYWORD_INT → return KW_INT`. Así la gramática y el parser siguen usando `KW_SI`, `ID`, etc.
- **Seis operadores relacionales:** `OP_REL` se divide en `OP_IGUAL`, `OP_DISTINTO`, `OP_MENOR_EQ`, `OP_MAYOR_EQ`, `OP_MENOR` y `OP_MAYOR`, cada uno con su código (265 a 270). La gramática agrega la regla `op_rel` que los agrupa; el lenguaje aceptado no cambia. `SALTO` y `FIN_ARCHIVO` pasan a los códigos 271 y 272.
- **Tabla de símbolos:** `#`, Lexema, Tipo de Token, Línea y Columna. El Tipo de Token es el nombre completo de la columna Token (`KEYWORD_SI`) y no una categoría general (`KEYWORD`), para que cada entrada se pueda buscar directamente en la tabla de tokens.
- **Arreglo de tokens en su propio apartado:** con los atributos de cada token: tipo, código, lexema, línea, columna, valor y error. El recorrido del autómata se muestra al seleccionar un token y, en la CLI, con `--recorrido`.

*Código:* `compiler/tokens.py`, `compiler/tabla_simbolos.py`, `compiler/parser.py::Parser.op_rel`, `compiler/cli.py`, `gui.py`

## Decisiones de la versión 0.7 (analizador sintáctico)

### DI-19 · Analizador descendente predictivo por tabla
El analizador recursivo de la versión 0.6 se reemplaza por uno **descendente predictivo no recursivo**: una pila y la matriz M, calculada con FIRST y FOLLOW. Se eligió descendente y no ascendente porque la gramática ya es LL(1) (sin recursión por la izquierda), la matriz es pequeña (11 × 16) y se puede mostrar completa, y los mensajes de error salen de la fila de la matriz. La EBNF se reescribe en BNF con 23 producciones numeradas; las repeticiones se vuelven listas con recursión por la derecha. Los diagnósticos y el AST son los mismos que en la 0.6, salvo el caso de DI-20 (comprobado con 60 000 programas generados al azar).
*Desviación de la sección 5.3:* dos archivos nuevos, `compiler/gramatica.py` (gramática, FIRST, FOLLOW y matriz) y `compiler/derivacion.py` (árbol de derivación).
*Código:* `compiler/gramatica.py`, `compiler/parser.py`, `compiler/derivacion.py`

### DI-20 · SALTO virtual al final del archivo
En la EBNF, el fin de línea podía faltar antes del fin de archivo (`fin_de_linea = SALTO | nada`). En una tabla LL(1), esa ε se pondría en todo FOLLOW y aceptaría dos instrucciones en la misma línea. Por eso toda instrucción termina con SALTO, y el parser agrega un **SALTO virtual** antes del fin de archivo si la última línea no lo tiene. No aparece en el arreglo de tokens del léxico; en la traza y en el árbol se muestra como «salto (virtual, fin del archivo)».
*Efecto:* un `SI` en la última línea sin salto final ya no da además «se esperaba fin de línea después de la condición»; solo TR-E202. Ese segundo error era espurio.

### DI-21 · Formato de los mensajes sintácticos
Los errores sintácticos usan el formato del material de manejo de errores: `error: archivo:línea:columna: mensaje [código]`, la línea, la marca y «¿Quiso decir: … ?» (o la sugerencia, si no hay corrección). Los léxicos conservan el suyo (DI-17) y los semánticos el del Anexo A.

### DI-22 · Estrategia de manejo de errores sintácticos
- **Recuperación:** modo pánico con el fin de línea como símbolo de sincronización, porque cada instrucción ocupa una línea.
- **Sugerencia:** recuperación por frase limitada a un token (cambiar, insertar o borrar), comprobada con la misma matriz. Solo se sugiere, no se aplica al programa, para no enmascarar otros errores. En las inserciones, `<n>` significa «un número» y el operador propuesto es `>`.
- **Producción de error:** `luces → bloque_si luces` (24) en la celda M[luces, SI], para el SI anidado (TR-E204).
- **No se usa la corrección global:** es costosa y los errores de TRAFFIC son locales a una línea.
- **Categorías:** el TR-E201 se divide en categorías según la celda que lo detecta (catálogo adaptado del de GameScript). Los códigos siguen siendo los cuatro de la Documentación técnica.
*Código:* `compiler/parser.py` (`_error_general`, `corregir_linea`), `compiler/diagnostics.py` (`CATALOGO_SINTACTICO`)

### DI-23 · Árboles dibujados en la ventana (versión 0.7.1)
El árbol de derivación y el AST se dibujan en sus pestañas con nodos y líneas, como en los libros, sin bibliotecas externas (un `Canvas` de tkinter y el acomodo de `traffic/arbol_layout.py`). La vista de lista con sangrías se conserva como opción. El dibujo reduce la letra para que el árbol quepa a lo ancho (hasta 7 puntos); si aun así no cabe, se desplaza o se abre en **Ventana grande**.

## Decisiones de la versión 0.8 (errores léxicos en el análisis sintáctico)

### DI-24 · Recuperación por frase de los tokens ERROR
**Problema:** con una palabra reservada mal escrita, el léxico reportaba el error pero el sintáctico no decía nada y descartaba la línea completa. Así se perdía información: en `Si autos 40` no se veía que faltaba el operador, y con un `FiN` el bloque quedaba abierto y la luz de la línea siguiente se metía en él.

**Decisión:**
- **El léxico propone** qué se quiso escribir (`Token.propuesta`):
  - palabras reservadas por mayúsculas o una letra de diferencia (dos en AMARILLO; SI solo por mayúsculas);
  - palabras pegadas: `SIautos` → `SI autos`;
  - operadores: `=` → `==`, `!` → `!=`;
  - duraciones: `60seg` → `60s`;
  - identificadores: `mi-variable` → `mi_variable`; uno demasiado largo, el mismo.
- **El sintáctico comprueba la propuesta con la matriz**, junto con el token que sigue (una palabra reservada basta con que encaje ella sola). Si encaja:
  - reporta un **TR-E201** en el mismo lugar, con categoría «Palabra reservada mal escrita», «Operador mal escrito», «Duración mal escrita» o «Identificador inválido» y la línea corregida;
  - **continúa con el token corregido**, así que el resto de la línea se analiza y los bloques no se rompen.
- **Sin corrección no hay error nuevo:**
  - si el texto no cambia (identificador largo), se continúa sin un error sintáctico, porque el token sí es un identificador;
  - si no hay propuesta o no encaja (`@`, `Hola`, `=>`), se hace lo de antes: no se reporta y se descarta la línea.
- **Anticascada:** la regla «misma línea» de DI-02 ya no quita los errores sintácticos de una línea cuyos errores léxicos se corrigieron todos, porque esa línea sí se analizó completa.

**Verificación:** en 30 000 programas al azar, los que no tienen tokens corregidos dan exactamente los mismos diagnósticos y AST que la versión 0.7.1, y los errores léxicos nunca cambian.

*Código:* `compiler/lexer.py` (`propuesta_palabra`, `propuesta_numero`, `propuesta_identificador`), `compiler/parser.py` (`_se_puede_corregir`, `_corregir`, `TokenCorregido`), `compiler/pipeline.py` (`_sin_cascada`)
