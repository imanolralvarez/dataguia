# 0006 — Agente y API externa

- **Estado:** plan aprobado el 2026-11-25; resultado pendiente de revisión
- **Fecha:** 2026-11-25

## Agente

| Decisión | Por qué |
| --- | --- |
| **La IA elige pasos de una lista cerrada; el código los ejecuta** | No escribe SQL ni ejecuta nada (reglas 1 y 3). Los pasos usan lo que ya existía: probar en una copia, comparar, contar. |
| **Primero el plan, y nada corre hasta «Empezar»** | El plan queda en el servidor. La pantalla no puede cambiarlo ni agregar pasos. |
| **Recomienda, no decide** | Las decisiones siguen pasando por los mismos botones y rutas (regla 5). Un test revisa que no guarde nada. |
| **El código puede cambiar la recomendación a «decídelo tú»** | Si vacía celdas, quita filas, no se midió, parece devolución o la conexión es débil. Las fechas y los números ambiguos, los nombres parecidos y las existencias negativas siempre los decide la persona. |
| **Al modelo no le llega ninguna celda** | Solo códigos, nombres de columna cortos y conteos: menos que el tope de 20 filas. Los encabezados largos y los nombres de archivo no se mandan. |
| **La razón solo puede usar números medidos** | Evita cifras inventadas. Si el modelo no cumple, se muestra la evidencia sin razón. |
| **Topes:** 12 pasos por plan, 15 minutos por corrida y una vez por pregunta | Un modelo que se enreda no puede seguir para siempre. |
| **Las corridas viven en memoria** | Son de un rato. Si la API se reinicia, se pide otro plan. |
| **La IA se consulta solo al abrir el panel** | La pantalla de revisión sigue igual de rápida. |

Medición con `qwen2.5:7b` (2026-11-25): 7 casos y 26 preguntas, con trampas. Cuatro corridas: 100 %, 96 %, 96 % y 96 % correctas, ninguna peligrosa. En la primera, un caso se quedó sin plan porque el modelo tardó en cargar; ahora se carga antes de medir. Como pasó la meta (80 % y ninguna peligrosa), viene encendido; aun así necesita que la IA esté encendida.

**Lo importante:** en la última corrida el código corrigió 12 de las 26 recomendaciones; sin él, el resultado sería mucho peor. El modelo proponía quitar el signo a una devolución y el código lo detuvo. Por eso hay un test con un modelo que siempre recomienda lo peor: tampoco logra una recomendación peligrosa.

## API externa

| Decisión | Por qué |
| --- | --- |
| **Claude con el paquete oficial `anthropic`** | Reintentos, errores claros y `transform_schema`, que quita de los esquemas lo que la API no acepta. Nuestro código sigue revisando todo. |
| **Apagada por defecto**; exige `allow_remote=true` | La misma puerta que ya existía para salir de la computadora. |
| **Dirección fija** (`api.anthropic.com`), sin proxies del sistema | Ninguna variable puede mandar la clave a otro lado. |
| **La clave es `SecretStr`**, los errores de configuración no muestran valores y los del proveedor no llevan el pedido | Tests buscan la clave en textos y errores. |
| **Fuera de la computadora los datos personales van siempre ocultos** | No hay casilla que lo apague. Vale también para un Ollama remoto. |
| **Tope diario por empresa** (50), contado en la bitácora antes de llamar | También cuentan los reintentos y las fallas. Los días son en UTC. |
| **Quién respondió y cuántos tokens** quedan en la bitácora | Permite revisar el gasto. |
| **Si el modelo se niega, la API prueba otro de Anthropic** (`fallbacks`, en beta) | Solo en los modelos que lo tienen. Si todos se niegan, se avisa. |
| **Sin `temperature`** y con esfuerzo `medium` | La API rechaza `temperature`; el esfuerzo se configura. |

## Prueba en Docker (6C)

`docker/smoke.py` levanta API e interfaz en un proyecto aparte (`dataguia-smoke`: sus propios puertos, volumen y etiqueta de imagen) y nunca lee el `.env`. Recorre la abarrotería con el código real de la interfaz y, al terminar, borra solo ese proyecto. GitHub Actions la corre sin Ollama.

Resultado del 2026-11-28, con Docker Desktop: 17 de 17 revisiones bien. Usuario sin privilegios (uid 10001), sin `.env`, tests ni documentos en la imagen, y solo escribe en `/app/data`. De subir a los números hubo 5 acciones y B/. 2,092.20; deshacer, aplicar otra vez y reiniciar conservan números y bitácora. La API llega a Ollama en `host.docker.internal`. Aplicar tarda 12 s en Docker (5.8 s fuera); la primera construcción, 4 min.

**Decidido el 2026-11-28 (Imanol): se deja como está.** Dentro de Docker, Ollama está en `host.docker.internal`, que no cuenta como «esta computadora». Por eso exige `allow_remote=true` y oculta siempre los datos personales. Tratarlo como local sería más cómodo, pero ese nombre podría apuntar a otra máquina si alguien cambia la red de Docker.

## Límites conocidos

- La API externa se probó sin internet, con respuestas simuladas. Falta una prueba real con clave.
- Las evaluaciones son pocas y las escribimos nosotros: no demuestran que nunca falle.
- El modelo puede explicar mal una recomendación correcta. Los números sí se revisan; las palabras no.
- La primera vez que se usa, un modelo local puede tardar minutos en cargar y dar «tardó demasiado».
- El tope cuenta llamadas, no dinero.
- Comparar con su producto necesita una columna de producto.
