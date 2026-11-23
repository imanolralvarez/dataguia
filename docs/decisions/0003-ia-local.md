# 0003 — Capa de IA con Ollama

- **Estado:** propuesta, pendiente de probar con un modelo real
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
| **La respuesta se revisa con código** | Solo puede nombrar columnas que existen y recomendar lo que permiten las reglas, sin enlaces ni correos. Si no cumple, se le pide otra vez; si sigue mal, no se muestra. |
| **El texto de la IA se muestra escapado** | Leyó archivos del usuario, así que se trata como dato. |
| **La bitácora guarda qué se mandó, no los valores** | Permite auditar la privacidad sin copiar datos personales a otro lugar. |

## Límites conocidos

- No se ha probado con un modelo real. Las pruebas usan un servidor Ollama simulado.
- Ocultar datos por patrones no es perfecto: un nombre escrito dentro de una nota no se detecta.
- Falta la segunda implementación de `LLMProvider` (API externa) que pide la regla 8.
