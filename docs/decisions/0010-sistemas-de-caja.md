# 0010 — Archivos de la caja y de la factura electrónica

- **Estado:** aceptada
- **Fecha:** 2026-12-13
- **Decidió:** Claude, con libertad dada por Imanol; pendiente de confirmar con exportaciones reales

## Contexto

Las tiendas que van a pagar el servicio no arman sus archivos a mano: los exporta la caja (Loyverse u otro POS) o el sistema de factura electrónica (el facturador gratuito de la DGI o un PAC). Esos archivos traen cosas que la app no entendía:

- **El ITBMS aparte**, y a veces un total que ya lo incluye.
- **El descuento ya restado** en una columna («Ventas netas», «Precio del ítem») y además mostrado en otra.
- Columnas cuyo nombre tiene una palabra conocida pero significan otra cosa: «Costo de los bienes» (costo de la línea), «Tasa ITBMS», «Low stock», «Track stock», «Nombre del cajero».

## Decisiones

| Decisión | Por qué |
| --- | --- |
| **Todo va en el diccionario de conceptos que ya existía** (`dictionaries/concepts.json`), no en un detector por sistema | Una sola forma de entender columnas. Si mañana llega otro POS con nombres parecidos, ya funciona. Agregar un sistema es agregar palabras y una línea de prueba |
| **La venta es el monto sin ITBMS.** «Ventas netas», «Precio del ítem» y `dPrItem` son el concepto `total` | El ITBMS es plata de la DGI, no de la tienda. Así lo hace la ficha técnica (`dPrItem` no lo incluye) y así lo reporta Loyverse |
| **Concepto nuevo `total_with_tax`** para «Total del ítem», «Total cobrado» y `dValTotItem`. Solo se usa si el archivo no trae otra columna de venta, y entonces se le resta el ITBMS: `total_with_tax − COALESCE(tax, 0)` | Si hay las dos columnas, la sin impuesto gana sin preguntar. Si solo hay la con impuesto, no se pierde la venta. La resta vive en el SQL del modelo (`star.fact_sales`), pasa por el Guardián y queda en el linaje |
| **Un «Total» a secas se deja como está**, aunque el archivo traiga ITBMS | Sin el nombre del sistema no se sabe si lo incluye. Restar por las dudas cambiaría los números de clientes que ya usan la app. La prueba `test_a_plain_total_is_kept_until_someone_answers` lo fija. **Desde la [0016](0016-total-con-itbms.md)**, si las filas demuestran que lo incluye, «Revisa» pregunta |
| **Conceptos que el modelo no usa a propósito:** `line_cost`, `gross_sales`, `gross_profit`, `tax_rate`, `document_type`, `min_stock` | Si «Costo de los bienes» fuera `cost`, el margen restaría cantidad × costo de la línea: un error del tamaño de la cantidad. Si «Tasa ITBMS» fuera `tax`, la tasa se sumaría como plata. Si «Low stock» fuera `stock`, podría ganar a la existencia real. Con su propio nombre, el modelo los ignora y nadie pregunta por ellos |
| **«Track stock», «Sold by weight» y `Tax - "ITBMS"` son sí/no** (`flag`) | En la exportación de artículos de Loyverse valen Y/N. Antes, la columna del impuesto pedía decidir un tipo («¿es un número?»): una pregunta innecesaria |
| **Nombres compuestos ganan a la palabra suelta:** «Nombre del cajero» → vendedor, «Nombre del cliente» → cliente, «Contactos del cliente» → teléfono | La regla de siempre (gana la frase más larga) ya lo permitía; faltaban las frases |
| **Las etiquetas técnicas de la ficha** (`dPrItem`, `dFechaEm`…) se reconocen tal cual | Algunos PAC exportan con esos nombres. Son 11 palabras y salen de un documento oficial |
| **El descuento por línea no cambia la venta** | En los cuatro formatos el descuento ya viene restado en la columna de venta. Restarlo otra vez lo contaría dos veces. Un archivo con precio, cantidad y descuento pero **sin** total sigue calculando cantidad × precio (anotado abajo) |

## Lo que no se hizo

- **Restar el descuento cuando no hay total.** Ninguno de los formatos estudiados lo necesita, y el descuento puede venir por unidad (`dPrUnitDesc`, en balboas), por línea o en porcentaje: sin un archivo real sería adivinar. Si aparece, la regla va en `star.fact_sales` junto a la del ITBMS.
- **Reembolsos de Loyverse por «Tipo de recibo».** Se reconoce la columna (`document_type`), pero una devolución sigue siendo la que tiene cantidad o monto negativo. Falta ver un archivo real.
- **Un detector «esto es Loyverse»** que cambie reglas según el sistema. No hace falta mientras los nombres alcancen, y evita dos caminos que mantener.
- **`Name` de Loyverse como producto.** En otros archivos «Nombre» es una persona; cambiarlo para todos rompería la privacidad de esos archivos. Con ventas al lado, el nombre del producto sale de las ventas.
