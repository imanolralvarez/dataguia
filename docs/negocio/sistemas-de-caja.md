# Sistemas de caja y facturación en Panamá: qué exportan

Investigación de escritorio hecha el 13 de diciembre de 2026, para que el archivo que exporta la caja de una tienda entre a DataGuía sin preguntas de más. Completa [mercado.md](mercado.md). **No tuve en la mano ninguna exportación real**: los nombres de columna salen de la documentación pública de cada sistema y hay que confirmarlos con el primer cliente piloto (ver «Lo que falta» al final).

## Resumen en 4 líneas

1. **Factura electrónica:** desde enero de 2026 casi toda tienda con caja factura en electrónico, con el facturador gratuito de la DGI (las pequeñas) o con un PAC (las demás). Todos siguen la misma **ficha técnica de la DGI**, así que los campos de cada artículo son los mismos en cualquier sistema.
2. **El ITBMS viene aparte** en la factura electrónica (tasa y monto por artículo) y el «total del ítem» lo incluye. La app ahora lo saca de la venta: el ITBMS es plata de la DGI, no venta de la tienda.
3. **Loyverse** es el POS gratis más usado por tiendas pequeñas en la región. Exporta «Recibos por artículo» (ventas) y la lista de artículos (con existencias por tienda).
4. Quedan **4 formatos soportados**, probados de punta a punta con archivos inventados en `tests/fixtures/pos/`.

## Formatos soportados

| Sistema | Archivo | Qué es | Columnas que usa la app | Separador y fechas | Prueba |
| --- | --- | --- | --- | --- | --- |
| **Loyverse** | Recibos → Exportar → «Recibos por artículo» | Ventas, una fila por artículo vendido | Fecha, Número de recibo, REF, Artículo, Categoría, Cantidad, **Ventas netas** (sin ITBMS, después del descuento), Impuestos, Tienda, Nombre del cajero | Coma, punto decimal. Fecha `dd/mm/aaaa hh:mm` (supuesto: depende de la configuración de la cuenta) | `loyverse_recibos_por_articulo.csv` |
| **Loyverse** | Artículos → Exportar | Catálogo con costo, precio y **existencias** | SKU, Category, Cost, Price [tienda], **In stock [tienda]** | Coma, punto decimal (documentado). Los nombres quedan en inglés, con el nombre de la tienda entre corchetes | `loyverse_articulos.csv` |
| **Facturador gratuito de la DGI** o portal de un PAC | Documentos emitidos → Exportar a Excel | Ventas facturadas, una fila por ítem | Fecha de emisión, No. de factura, CUFE, Código, Descripción, Cantidad, Precio unitario, Descuento unitario, **Precio del ítem** (sin ITBMS), Tasa ITBMS, ITBMS, Total del ítem | Excel con títulos arriba y una fila «Total» abajo (las dos cosas ya las maneja la app) | `dgi_documentos_emitidos.xlsx` |
| **PAC** con los nombres técnicos de la ficha | Reporte de ítems en CSV | Lo mismo, con los nombres de las etiquetas XML | `dFechaEm`, `dNroDF`, `dCodProd`, `dDescProd`, `dCantCodInt`, `dPrUnit`, `dPrUnitDesc`, **`dPrItem`**, `dTasaITBMS`, `dValITBMS`, `dValTotItem` | Punto y coma. Fecha ISO con hora y zona (`2026-11-02T07:41:00-05:00`) | `pac_items_ficha_tecnica.csv` |

Cualquier combinación sirve: por ejemplo, ventas de la factura electrónica y existencias de Loyverse. La app conecta las dos por el código del producto y pregunta una vez si la conexión es correcta.

## 1. Facturador gratuito de la DGI

- Es el portal de la DGI para quien factura poco. Desde el 1 de enero de 2026 no lo puede usar quien tenga más de **B/. 36,000 al año** o emita más de **100 documentos al mes** ([DGI](https://dgi.mef.gob.pa/_7FacturaElectronica/F-Gratuito), [Alegra](https://blog.alegra.com/panama/facturador-gratuito-dgi/), [La Estrella](https://www.laestrella.com.pa/economia/dgi-retirara-facturador-gratuito-a-contribuyentes-con-ingresos-superiores-a-36000-EH15651261)).
- Según la DGI, permite **exportar a Excel** los documentos emitidos, los recibidos y la facturación del mes actual o del anterior, e importar artículos desde Excel ([DGI](https://dgi.mef.gob.pa/_7FacturaElectronica/F-Gratuito)).
- **No encontré publicada la lista de columnas** de ese Excel. Armé el ejemplo con los campos de la ficha técnica (punto 2), escritos como los describe la DGI. Esto es lo primero que hay que confirmar con un archivo real.

## 2. Factura electrónica: la ficha técnica y los PAC

- Todos los documentos electrónicos siguen la **Ficha Técnica de la Factura Electrónica** de la DGI ([versión de abril de 2025, PDF](https://dgi.mef.gob.pa/_7FacturaElectronica/source/F-T%C3%A9cnica%20de%20Factura%20Electr%C3%B3nica%20para%20los%20Proveedores%20de%20Autorizaci%C3%B3n%20Calificados%20V1.00-Abril2025.pdf)). Para cada ítem define, entre otros:

  | Campo | Qué dice la ficha |
  | --- | --- |
  | `dDescProd` | Descripción del producto o servicio |
  | `dCodProd` | Código interno del ítem (opcional) |
  | `dCantCodInt` | Cantidad, en la unidad del código interno |
  | `dPrUnit` | Precio unitario |
  | `dPrUnitDesc` | Descuento en el precio del ítem, **en balboas por unidad**, no en porcentaje |
  | `dPrItem` | Precio del ítem = cantidad × (precio unitario − descuento) |
  | `dTasaITBMS` | Tasa del ITBMS: `00` = 0 % (exento), `01` = 7 %, `02` = 10 %, `03` = 15 % |
  | `dValITBMS` | Monto del ITBMS del ítem (tasa × precio del ítem) |
  | `dValTotItem` | Precio del ítem **más** los impuestos (ITBMS, ISC y otros) y, si hay, acarreo y seguro |
  | `dFechaEm` | Fecha de emisión, con hora y zona: `AAAA-MM-DDThh:mm:ss-05:00` |

- **Consecuencia para la app:** la venta de la tienda es `dPrItem` (ya trae restado el descuento y no trae ITBMS). Si un archivo solo trae el total con impuestos, la venta es ese total menos el ITBMS.
- **PAC autorizados** (18 en la [lista de la DGI](https://dgi.mef.gob.pa/_7FacturaElectronica/Proveedorespac) al 13 de diciembre de 2026): STK Panamá, The Factory HKA, Soluciones de Punto de Venta, Electronic Business Intelligence (EBI), Hypernova Labs, Satcomla, Gurusoft, Emagic, Infile, Digifact, TopManage, Ideati, Alanube, Gosocket, Edicom, Panamá PAC Solutions and Services, AVD Tec International y Factura Fácil. Toda empresa que factura en electrónico contrata al menos un PAC ([DGI, preguntas frecuentes](https://dgi.mef.gob.pa/_7FacturaElectronica/fpreguntas.php)).
- Cada PAC tiene su propio portal y su propio reporte; ninguno publica las columnas de su exportación. Como todos guardan los mismos campos de la ficha, la app reconoce **los dos estilos de nombre**: en palabras («Precio del ítem», «Total del ítem», «Tasa ITBMS») y con la etiqueta técnica (`dPrItem`, `dValTotItem`, `dTasaITBMS`).

## 3. Loyverse

- POS gratis para celular o tableta; el inventario avanzado cuesta USD 25 por tienda al mes ([Loyverse](https://loyverse.com/pricing)). Es el que más aparece para tiendas pequeñas.
- Desde el back office se exportan en CSV los artículos, los clientes, los recibos y los reportes. Los recibos salen como «Recibos» o «**Recibos por artículo**», que trae el precio, los descuentos y los impuestos de cada artículo ([Loyverse](https://help.loyverse.com/help/exporting-data-from-loyverse-account), [recibos](https://help.loyverse.com/help/receipts-section-reports-back)).
- En sus reportes, **Ventas netas = Ventas brutas − Descuentos − Reembolsos**, y los impuestos van en otra columna ([Loyverse, ventas por artículo](https://help.loyverse.com/help/sales-item-report-back-office)). Por eso la venta que usa la app es «Ventas netas», no «Ventas brutas».
- La exportación de artículos usa comas y punto decimal, con columnas como `Handle`, `SKU`, `Name`, `Category`, `Cost`, `Price`, `Track stock`, `In stock`, `Low stock` y una columna `Tax - "nombre del impuesto"` con Y/N. Con varias tiendas, las columnas de precio y existencias llevan el nombre de la tienda entre corchetes: `In stock [Tienda]` ([Loyverse](https://help.loyverse.com/help/importing-and-exporting)).
- **Ojo:** exportar reportes de ventas no está en la versión gratis; los recibos sí ([Loyverse](https://help.loyverse.com/help/sales-item-report-back-office)).
- La página de ayuda está en inglés. **Los encabezados en español de «Recibos por artículo» son un supuesto mío** (traducción de la interfaz): la app reconoce los dos idiomas.

## 4. Alegra y otros

- **Alegra** (facturación y PAC vía Alanube) tiene reportes de «Ventas generales», «**Ventas por ítem**», «Ventas por cliente» y «Ventas por vendedor» ([Alegra](https://ayuda.alegra.com/genera-reportes-desde-af-pan)). No encontré las columnas de su exportación, así que no tiene archivo de prueba propio. Sus nombres probables («Ítem», «Referencia», «Cantidad», «Precio», «Descuento», «Impuesto», «Total») ya los reconocía la app.
- Otros que aparecen en Panamá: los paquetes de POS de los bancos (BAC Credomatic los vende de USD 74.50 a 145.50 al mes, ver [mercado.md](mercado.md)), Softland y sistemas hechos a la medida. Sin columnas publicadas.

## Reglas que agregó la app

Detalle y razones en [docs/decisions/0010-sistemas-de-caja.md](../decisions/0010-sistemas-de-caja.md).

- **ITBMS fuera de la venta.** «Ventas netas», «Precio del ítem» y `dPrItem` son la venta. «Total del ítem», «Total cobrado» y `dValTotItem` traen el ITBMS: solo se usan si no hay otra columna, y entonces se les resta el ITBMS.
- **Columnas que parecen otra cosa y no lo son:** «Costo de los bienes» es el costo de la línea, no el costo unitario (el margen usaría un costo multiplicado por la cantidad dos veces); «Tasa ITBMS» es una tasa, no plata; «Low stock» es el mínimo para avisar, no la existencia; «Track stock» y `Tax - "ITBMS"` son sí/no. Cada una tiene su propio significado y el modelo no la usa como venta, costo ni existencia.
- **Nombres de persona:** «Nombre del cajero» es el vendedor y «Nombre del cliente» es el cliente (antes caían en «nombre de persona»). «Contactos del cliente» se trata como teléfono: un dato sensible que se enmascara si el usuario lo pide.

## Lo que falta (con el primer piloto)

- Pedirle al cliente **una exportación real** de su caja o de su PAC, y comparar los encabezados con esta tabla. Si cambian, se agregan al diccionario `src/dataguia/dictionaries/concepts.json` y a la prueba `tests/profiling/test_pos_columns.py`.
- Ver **cómo marca Loyverse los reembolsos** en «Recibos por artículo» (¿cantidades negativas o solo «Tipo de recibo = Reembolso»?). Hoy la app reconoce una devolución por el signo negativo.
- En la exportación de artículos de Loyverse, la columna `Name` es el nombre del producto, pero la app la lee como «nombre de persona», porque en otros archivos lo es. Con las ventas al lado no importa (el nombre sale de las ventas); sola, el inventario se ve por código.
- Confirmar el formato de fecha de Loyverse en una cuenta configurada para Panamá.
