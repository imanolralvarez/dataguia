# 0003 — Capa de IA con Ollama

- **Estado:** propuesta, probada con `qwen2.5:7b`
- **Fecha:** 2026-11-23

## Decisiones

| Decisión | Por qué |
| --- | --- |
| **La IA viene apagada** | La app funciona sin ella (regla 8). Encenderla es una decisión del usuario. |
| **El tope de 20 filas está en el código** y la configuración solo puede bajarlo | Un límite que se puede subir por error no protege a nadie. |
| **El perfil va sin valores de ejemplo** | Los valores más comunes o los extremos de un texto son celdas: sumarían más de 20 filas. Solo se manda el rango de números y fechas. |
| **Los datos personales se ocultan por defecto**, por nombre de columna y por contenido | Una cédula puede estar en una columna llamada "dato". `CLAUDE.md` lo pide opcional: se puede apagar con una casilla. |
| **"Local" se comprueba** | Solo se aceptan direcciones de esta computadora, sin proxies. Los modelos "cloud" de Ollama cuentan como remotos. Para usar algo remoto hay que pedirlo, y la pantalla lo dice. |
| **Las celdas no pueden cerrar el bloque de datos** | `<` y `>` van escapados dentro del JSON, así que una celda no puede fingir ser una instrucción. |
| **El modelo nunca lee frases** | Con `qwen2.5:7b` real, una celda con una orden cambió el resumen: el bloque de datos no basta. Ahora solo ve valores cortos (3 palabras, 30 letras, sin símbolos raros); lo demás llega como `[text]`. Los encabezados largos llegan como `column_N` y el nombre del archivo no se manda. |
| **El esquema se estrecha para cada tabla** | Ollama obliga a cumplirlo, así que el modelo no puede nombrar columnas inventadas ni recomendar lo que no toca. |
| **Los datos de cada recomendación salen de nuestras reglas** | Sin ellos el modelo inventaba razones que no tenían sentido. |
| **La respuesta se revisa con código** | Solo puede nombrar columnas que existen y recomendar lo que permiten las reglas, sin enlaces ni correos y en el idioma pedido. Si no cumple, se le pide otra vez; si sigue mal, no se muestra. |
| **El texto de la IA se muestra escapado** | Leyó archivos del usuario, así que se trata como dato. |
| **La bitácora guarda qué se mandó, no los valores** | Permite auditar la privacidad sin copiar datos personales a otro lugar. |

## Límites conocidos

- Evaluaciones con `qwen2.5:7b` (2026-11-24): 89 % antes de estos cambios con 6 casos; después, 100 % en tres corridas con 9 casos, más 6 ataques nuevos sin éxito. Es una muestra pequeña: no demuestra que ningún ataque funcione. Si alguno funciona, solo cambia un texto de la pantalla; la IA no puede tocar datos.
- Las evaluaciones revisan palabras y columnas, no si la explicación es cierta. El modelo a veces exagera (por ejemplo, confunde vender con ganar).
- Tarda entre 13 y 25 s por tabla en una RTX 3060 de 6 GB; la primera vez, unos 150 s porque carga el modelo.
- Ocultar datos por patrones no es perfecto: un nombre escrito dentro de una nota no se detecta.
- La segunda implementación de `LLMProvider` que pide la regla 8 está en `0006-agente-y-api-externa.md`.
