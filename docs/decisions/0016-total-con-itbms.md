# 0016 · Cuando el «Total» ya trae el ITBMS

**Fecha:** 2026-12-26

**Decidió:** Imanol aprobó que la app pregunte. El cómo lo decidió Claude.

## Problema

Hay cajas que exportan el ITBMS en una columna y un «Total» que ya lo incluye, sin subtotal. La app tomaba ese «Total» como la venta, y el informe salía hasta un 7 % más alto de lo que el negocio vendió. No avisaba: solo se notaba al escribir el número de la caja ([0015](0015-cuadra-con-la-caja.md)).

La [0010](0010-sistemas-de-caja.md) dejó el «Total» como está, porque el nombre de la columna no dice si lo incluye. Las filas sí: 2 sodas a 1.95 son 3.90, y con un «Total» de 4.17 y un ITBMS de 0.27, el impuesto está dentro.

## Decisión

1. **La app pregunta, no resta sola.** Si las filas lo demuestran, «Revisa» pregunta «¿«Total» ya incluye «ITBMS»?», con algunas de esas ventas y cuánto quedaría sin el impuesto. Sin respuesta, o con «No», los números quedan como estaban, también para quien ya usaba la app.
2. **Cuándo lo demuestra una fila** (`validation/rules_rows.py`):
   - con precio, si el total menos el impuesto es cantidad × precio, al centavo;
   - si no, cuando el impuesto es el 7, el 10 o el 15 % de lo que queda y no del total entero. Son las [tasas del ITBMS](https://dgi.mef.gob.pa/itbms/Generalidades.php) según la DGI.

   En un restaurante se prueba también sin la propina. Un impuesto de más del doble de la tasa más alta no puede ser de esa venta, y cuenta en contra: quizás es el de toda la factura, repetido en cada línea.
3. **Cuántas filas hacen falta:** el 20 % de las ventas con impuesto, y como mucho una que diga lo contrario por cada cinco que lo demuestran. Una factura que mezcla productos con y sin impuesto no demuestra nada, por eso no se piden todas. Si la columna solo trae valores como 7 o 0.07, puede ser la tasa y no lo cobrado: entonces hace falta el 90 %. Las tasas y los porcentajes se cambian en `ValidationConfig`.
4. **Una respuesta para todos los meses.** Lo que significa una columna no cambia de un mes a otro. La pregunta sale una vez, en el mes más reciente que lo demuestra, y la respuesta se guarda como regla de la empresa («Reglas guardadas»). Vale también para un mes con tan pocas ventas que solo no lo demuestra. Si las filas de un mes dicen lo contrario, porque cambió la caja o el reporte, ese mes se queda como vino. Con «Cambiar» se borra la regla y la pregunta vuelve.
5. **Restar es una corrección como las demás:** va en la capa plata, con aprobación, antes y después, bitácora y deshacer. Corre al final, cuando los dos montos ya se leen como números. Un monto que no se puede leer se queda como vino.

## Medido con ventas inventadas

Son 30 archivos por caso, de 8, 30 y 150 ventas.

| Caso | ¿Pregunta? | ¿Resta, si la tienda ya dijo que sí? |
| --- | --- | --- |
| El impuesto no está dentro (10 casos) | Nunca | Nunca con 30 ventas o más; con 8, en 2 de 300 archivos |
| La columna trae la tasa, o el impuesto de toda la factura en cada línea (6 casos) | Nunca | Nunca |
| Está dentro, una venta por fila | Siempre | Siempre |
| Está dentro, facturas que mezclan productos con y sin impuesto | Del 83 al 100 % de los archivos; con 150 ventas, siempre | Del 97 al 100 % |
| Está dentro, productos de centavos, sin precio y con el impuesto redondeado por unidad | En la mitad | El 80 % con 8 ventas; con 30 o más, siempre |

## Lo que se arregló de paso

- **Una propina vacía dejaba al restaurante sin números.** Ahora cuenta como venta sin propina.
- **La propina dentro de «Total cobrado» contaba como venta.** Ahora se muestra aparte, igual que con un «Total» a secas. Un restaurante que exporta esa columna verá bajar su venta por lo que sumaban las propinas.
- **«Cambiar» no cambiaba una respuesta recordada:** la regla volvía a contestar lo mismo. Ahora la regla se borra con ella.
- **«Ver qué cambiaría» decía que nada** si antes había que leer los números («B/. 10.70»). Ahora cuenta con las correcciones que la app recomienda, que se aprueban juntas.

## Lo que se descartó

- **Restar sola cuando las filas lo demuestran.** Cambiaría el número más importante del informe sin que nadie lo apruebe, y movería los meses que el cliente ya recibió.
- **Preguntar en cada archivo.** Es la misma pregunta doce veces al año.
- **Preguntar siempre que haya una columna de impuesto.** La mayoría trae un subtotal o un total sin impuesto, y la pregunta sobraría.

## Lo que queda

- **Hace falta el monto del impuesto en su propia columna.** Un «Total» solo, o con la tasa al lado (7), no se puede probar. Ahí sigue avisando la comparación con la caja.
- **Si el primer mes trae muy pocas ventas, la pregunta puede tardar.** Sale cuando otro mes lo demuestre, y la respuesta corrige también el primero.
- **Con dos columnas de impuesto solo cuenta la primera.**
- **Falta verlo con el archivo real de una caja.**
