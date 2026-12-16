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
