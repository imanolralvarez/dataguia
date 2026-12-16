# 0011 · Cierre de mes desde «Clientes»

**Fecha:** 2026-12-13

## Problema

Cada cliente toma unas 2 horas al mes ([rentabilidad.md](../negocio/rentabilidad.md)). Bajarlas a 1.25 horas es lo que más sube la ganancia. La mayor parte de ese tiempo es entrar a cada cliente, subir, revisar y aplicar, aunque el mes se parezca al anterior.

## Decisión

1. **«Cerrar mes»** (`POST /companies/{id}/close`, `modeling/closing.py`) junta la revisión que ya existe con el «aplicar» de siempre:
   - Si nada pide una decisión, aplica y arma el modelo. Solo entra lo ya decidido: las respuestas del dueño y las reglas recordadas. Es la regla 5: nada nuevo cambia sin aprobación.
   - Si algo pide una decisión, no cambia nada y devuelve cuántas hay de cada tipo: arreglos seguros, preguntas, conexiones, días repetidos entre meses o problemas que impiden el modelo. Son las mismas preguntas de la pantalla de revisión.
   - El día del inventario no se pregunta: sin respuesta es el día de la carga, igual que al aplicar.
2. **Tiempo medido en la bitácora** (regla 6). `month_close_started` se escribe al empezar. Un segundo intento conserva el primer inicio. `month_close_finished`, con los minutos, se escribe cuando el modelo queda al día, ya sea en el cierre automático o después, al aplicar o armar el modelo a mano. Hay un solo fin por cada inicio.
3. **Estado nuevo `waiting`** en la lista de clientes: el modelo está al día, pero su último mes es anterior al mes que acaba de terminar (según el día del negocio). Ahora `ready` quiere decir «mes cerrado». Un archivo subido después del último modelo cuenta como trabajo pendiente (`outdated`), no como espera.
   - **Estado `cut`** (agregado el 2026-12-15): el mes está, pero le faltan más de 3 días al final. Puede ser un archivo sacado antes de tiempo o una tienda que cerró, y la app no puede saberlo: avisa, no lo cuenta como cerrado y lo deja fuera de los informes en lote. El informe de ese cliente se baja al abrirlo. Es la misma regla que usa la venta esperada (`month_finished`).
4. **Informes en lote**: la pantalla arma un `.zip` con el informe de una página y el Excel de cada cliente con el mes cerrado. Usa las mismas funciones de siempre y solo llama a la API.

## Consecuencias

- Un mes igual al anterior se cierra en segundos. El tiempo humano queda solo en lo nuevo.
- Los minutos de la bitácora dicen si con los pilotos se baja de 2 h a 1.25 h. Miden desde «Cerrar mes» hasta que los números quedan al día. No miden la llamada ni el mensaje al cliente.
- Sin dependencias nuevas: el `.zip` usa `zipfile` de la biblioteca estándar.
