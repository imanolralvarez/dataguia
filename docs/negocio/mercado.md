# Mercado: BI y datos para tiendas pequeñas en Panamá y Latinoamérica

Investigación de escritorio hecha el 11 de diciembre de 2026. Son fuentes públicas, muchas de prensa y algunas antiguas: sirven para dimensionar, no como censo. Donde una cifra es dudosa, lo digo.

> Nota de moneda: en Panamá el balboa (B/.) vale lo mismo que el dólar, así que uso B/. y USD como equivalentes.

## Resumen en 5 líneas

1. **Hay muchas tiendas.** Las estimaciones van de unos 16,000 minisúper a unas 49,000 tiendas de barrio (minisúper y abarroterías) en todo el país. No hay censo exacto.
2. **Venden mucho en conjunto, cada una poco.** Un estudio de Mastercard citado por La Prensa habla de B/. 3,400 millones al año en ese canal: en promedio, unos B/. 5,800 al mes por tienda. El promedio esconde mucha diferencia entre un kiosco y un minisúper con tres cajas.
3. **Las herramientas existen, pero nadie las arma.** Power BI cuesta USD 14 por usuario, Looker Studio es gratis y los POS traen reportes. Lo que falta es alguien que junte los archivos, los limpie y diga qué hacer. Eso cobra un consultor por hora.
4. **La factura electrónica está creando datos.** Desde enero de 2026 los negocios con más de B/. 36,000 al año o más de 100 facturas al mes ya no pueden usar el facturador gratuito de la DGI y pasan a un proveedor (PAC) o sistema propio. Más tiendas tienen sus ventas en digital, aunque no las usen para decidir.
5. **El hueco para DataGuía:** un servicio barato que convierte lo que la tienda ya exporta en un informe de una página con qué reponer y dónde hay dinero quieto, sin que sus datos salgan a la nube.

## 1. Cuántas tiendas hay en Panamá

| Dato | Cifra | Fuente | Qué tan confiable |
| --- | --- | --- | --- |
| Minisúper y abarroterías en el país | ~49,000 tiendas, B/. 3,400 millones al año, menos del 1 % aceptaba pago electrónico | Estudio de Mastercard citado por [La Prensa](https://www.prensa.com/economia/Mastercard-minisuper-abarroterias-Panama-millones_0_4744025563.html) y [Revista E&N](https://www.revistaeyn.com/centroamericaymundo/panama-minisuper-y-abarroterias-con-ventas-de-3400-millones-al-ano-LVEN1067396) | Media. Nota sin fecha clara y probablemente de hace varios años; el dato de pagos ya cambió mucho |
| Minisúper | ~16,000, de ellos ~10,500 en el área metropolitana | Columna de opinión en [La Prensa](https://www.prensa.com/opinion/Comercio-chino-Panama_0_5223977598.html) | Baja a media. Estimación de un columnista |
| Comercios de dueños de origen chino | 13,500 a 18,000 | [La Prensa](https://www.prensa.com/impresa/economia/Cierre-parcial-comercios-chinos_0_2671232937.html) y [La Estrella](https://www.laestrella.com.pa/panama/nacional/amarillas-pinceladas-OJLE229272) | Media. Varias fuentes coinciden en el rango |
| Abarroterías solo en San Miguelito | Más de 5,000 de dueños de la comunidad china | Sergio Lay, presidente de la Asociación Chino-Panameña, en [La Estrella](https://www.laestrella.com.pa/panama/nacional/amarillas-pinceladas-OJLE229272) | Media. Declaración de un gremio |
| Locales de comercio (mayor y menor) en el directorio del INEC | 31,969 de 96,397 locales | [INEC](https://www.inec.gob.pa/archivos/P07055475202411221003425_Comentario.pdf) | Alta, pero no separa abarroterías ni cuenta todo lo informal |
| Clasificación oficial | 47111 abarrotes, 47112 supermercados, 47113 minisúper | [INEC, categoría G](https://www.inec.gob.pa/Archivos/P2811Categoria_G.pdf) | Alta. Útil para pedir al INEC el conteo exacto |

**Para el plan uso este supuesto:** entre 16,000 y 49,000 tiendas; de ellas, unas **3,000 a 8,000** tienen caja registradora, POS o factura electrónica que exporta a Excel o CSV, que es lo que DataGuía puede leer hoy. Este último rango es mío, no de una fuente: sale de suponer que entre el 10 % y el 20 % de las tiendas ya tiene datos digitales. Hay que validarlo en la calle.

## 2. Pymes en Panamá

- Las mipymes son el **97 % de las empresas** y aportan el **17 % del PIB**, según un estudio de Mastercard publicado en [La Estrella](https://www.laestrella.com.pa/contenido-patrocinado/digitalizacion-y-acceso-a-capital-el-nuevo-motor-de-crecimiento-de-las-mipymes-panamenas-segun-estudio-de-mastercard-KG17771902).
- El **70 % de las microempresas opera en la informalidad**, según el administrador de AMPYME en [La Estrella](https://www.laestrella.com.pa/economia/ampyme-el-70-de-las-microempresas-en-panama-operan-bajo-la-informalidad-DI8390126). Para DataGuía eso significa que muchas tiendas no tienen datos que analizar.
- Las cifras de cuántas mipymes hay cambian mucho según la definición: 25,000 registradas en AMPYME desde 2020 ([Panamá América](https://www.panamaamerica.com.pa/economia/panama-cuenta-con-25-mil-mipymes-una-muestra-de-la-capacidad-de-emprender-de-los-panamenos/amp)) o más de 600,000 en la base de emprendedores ([La Estrella](https://www.laestrella.com.pa/economia/ecosistema-de-emprendedores-en-panama-crece-a-mas-de-600000-DM18362405)).
- **Factura electrónica:** la Resolución 201-6299 de la DGI, vigente desde el 1 de enero de 2026, saca del facturador gratuito a quien factura más de B/. 36,000 al año o más de 100 facturas al mes ([La Estrella](https://www.laestrella.com.pa/economia/dgi-retirara-facturador-gratuito-a-contribuyentes-con-ingresos-superiores-a-36000-EH15651261), [Alegra](https://blog.alegra.com/panama/facturador-gratuito-dgi/)). Más de 18,000 contribuyentes ya pasaron a un sistema privado. Hay que confirmar los umbrales en el texto oficial.

## 3. Latinoamérica

- Hay del orden de **10 millones de tienditas** en la región, según un fundador citado por [Bloomberg Línea](https://www.bloomberglinea.com/2022/12/07/inversionistas-ven-retornos-en-startups-que-digitalizan-tienditas-en-latam/). Varias startups levantaron capital para digitalizarlas, sobre todo para abastecerlas y darles crédito, no para analizar sus datos.
- El **40 % de los tenderos** prefiere abastecerse por plataformas digitales, según McKinsey citado por [Forbes Colombia](https://forbes.co/actualidad/los-tenderos-se-modernizan-el-40-prefiere-abastecer-su-negocio-a-traves-de-plataformas-digitales). El tendero sí adopta tecnología cuando le ahorra plata o tiempo.
- En Chile, almacenes que digitalizaron su inventario dicen que ahora ven ventas e inventario y evitan sobrestock ([La Tercera](https://www.latercera.com/transformadores/noticia/las-herramientas-digitales-que-hacen-crecer-a-los-almacenes-de-barrio/BDYIB5TEIBHY3GFO4VEZFUJJJ4)).
- Las tiendas de barrio en Colombia bajaron 1.9 % sus ventas en el primer semestre de 2025 ([América Retail](https://americaretail-malls.com/paises/colombia/tenderos-en-colombia-tradicion-resiliencia-y-transformacion-digital/)): presión de márgenes y de competencia.

## 4. Competidores y precios

DataGuía no compite con la herramienta, compite con **«alguien que me arme y me explique los números»**.

| Alternativa | Precio | Lo bueno | Por qué no le resuelve a una abarrotería | Fuente |
| --- | --- | --- | --- | --- |
| **Power BI Pro** | USD 14 por usuario al mes (Desktop gratis) | Potente, estándar de empresa | Alguien tiene que limpiar los datos y armar el modelo. El dueño no lo va a hacer | [Microsoft](https://www.microsoft.com/es-mx/power-platform/products/power-bi/pricing) |
| **Looker Studio** (ahora también «Data Studio») | Gratis; Pro ~USD 9 por usuario y proyecto | Gratis, se comparte fácil | Mismo problema: los datos tienen que llegar limpios a Google Sheets. Los datos se suben a la nube de Google | [TrustRadius](https://www.trustradius.com/products/looker-studio/pricing), [Google](https://docs.cloud.google.com/looker/docs/studio/looker-studio-pro-subscription-overview) |
| **Excel + consultor o freelancer** | USD 20 a 100 por hora; un proyecto de dashboard USD 400 a 600 | Hecho a la medida | Caro para una tienda que vende B/. 6,000 al mes, y casi nunca es mensual | [Fiverr](https://es.fiverr.com/pablogonmo), [Freelancer](https://Freelancer.mx/hire/microsoft-powerbi) |
| **POS con reportes** (Loyverse, Wolk, Softland y otros) | Loyverse gratis; inventario avanzado USD 25 por tienda al mes. Paquetes retail en Centroamérica USD 74.50 a 145.50 al mes | Los datos se capturan en la caja. Reportes al día | Reportes genéricos: dicen cuánto vendiste, no qué hacer. Muchos tenderos no los abren. Y quien no tiene POS no tiene nada | [Loyverse](https://loyverse.com/pricing), [Tarifario BAC Credomatic](https://www.baccredomatic.com/sites/default/files/2024-04/Tarifario_Final_Sistemas_de_Punto_de_Venta_CA_Actualizacion_05_04_24_VF_Aprobado_WEB.pdf), [Softland](https://softland.com/pa/?p=1337) |
| **Proveedor de factura electrónica (PAC)** | Varía por plan | Tiene todas las ventas facturadas | Su negocio es cumplir con la DGI, no analizar | [Edicom](https://edicomgroup.com/es/blog/estado-factura-electronica-panama) |
| **Hacerlo uno mismo en Excel** | «Gratis» | Ya lo tienen | Fechas en tres formatos, filas de totales, nombres mal escritos. Nadie tiene tiempo | Experiencia de las demos de DataGuía |

**Dónde se ubica DataGuía:** más barato y más constante que un consultor, más útil que el reporte genérico del POS, y sin pedirle al dueño que aprenda Power BI. Además, si el cliente crece, se lleva su modelo limpio a Power BI o Excel (Parquet y CSV), así que el POS y Power BI pueden ser **complementos**, no enemigos.

## 5. Qué les duele (y qué de eso resuelve la app hoy)

Lo que dice la prensa sobre abarroterías en Panamá: ganan clientes por **cercanía, horario y fiado**, aunque sus precios son más altos que los del supermercado ([La Prensa](https://www.prensa.com/economia/Abarroterias-ganan-terreno-ventas_0_4420807990.html)); compran caro a intermediarios frente a las cadenas ([America Retail](https://americaretail-malls.com/paises/centroamerica/canasta-basica-en-panama-la-brecha-de-costos-al-descubierto/)); y viven en guerra de precios ([Panamá América](https://www.panamaamerica.com.pa/economia/comerciantes-desatan-guerra-de-precios-para-poder-subsistir-1104215)). No encontré estudios sobre pérdidas por fiado o merma en Panamá: hay que preguntarlo en el piloto.

| Dolor | ¿DataGuía lo resuelve hoy? |
| --- | --- |
| «Se me acabó lo que más vendo y no me di cuenta» | **Sí.** «Por agotarse»: días de inventario al ritmo de los últimos 30 días |
| «Tengo plata parada en mercancía que no se mueve» | **Sí.** Dinero quieto: inventario que no se movió en 30 días |
| «No sé si este mes me fue mejor o peor» | **Sí.** Venta neta contra el mes anterior, en el informe de una página |
| «No sé cuánto le gano a cada producto» | **Sí, si hay costo** en el archivo (margen bruto) |
| «Mis archivos están hechos un desastre» | **Sí.** Limpieza con aprobación, una pregunta a la vez |
| «No sé cuánto me deben de fiado» | **No.** La app no lleva cuentas por cobrar |
| «Me roban / tengo merma» | **No directamente.** Solo si el cliente registra conteos de inventario comparables |
| «Quiero saber cuánto voy a vender en diciembre» | **No.** No hace pronósticos todavía |
| «No tengo nada en digital, todo en cuaderno» | **No.** La app no captura ventas |

## 6. Lo que falta averiguar (en la calle, no en Google)

- Qué porcentaje de tiendas de tu zona tiene POS o factura electrónica que exporta a Excel.
- Cuánto pagan hoy por su POS o PAC, y si ya les da reportes que no usan.
- Si el dueño toma decisiones con números o «a ojo», y quién lleva las cuentas (el dueño, un hijo, un contador).
- Cuánto pagarían al mes por el informe. Usa las preguntas de [PILOTO.md](../PILOTO.md).
- El conteo oficial: pedir al INEC los establecimientos de las clases 47111 y 47113 por provincia.
