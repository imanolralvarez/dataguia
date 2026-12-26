# Cómo vender DataGuía como servicio de datos

Una guía práctica para ofrecer DataGuía a pymes como **servicio mensual**: tú haces el trabajo de datos con la app y el negocio recibe sus números y qué hacer. No necesitas servidor ni que el cliente instale nada.

> No es asesoría legal ni fiscal. Antes de firmar con el primer cliente, revisa el contrato y la parte de datos personales con un abogado de Panamá.

## Qué vendes

No vendes «una app»: vendes **saber cómo va el negocio cada mes sin perder horas en Excel**. Un dueño de pyme pasa hasta 10 horas a la semana en datos a mano ([Mailchimp](https://mailchimp.com/business-owners-ai-survey/)), y su primera preocupación es el flujo de caja ([vcita](https://intandem.vcita.com/blog/smb-insights/what-do-smbs-want-in-2025/)).

Lo que recibe cada mes:

| Entregable | De dónde sale en DataGuía |
| --- | --- |
| **Informe de una página** con sus números y «Lo que hay que hacer» (qué reponer, dinero quieto, si vendió más o menos) | «Tus números» → «Informe para el cliente» |
| **El pedido sugerido**: qué comprar, cuántas unidades y cuánto cuesta, con lo agotado primero | «Tus números» → «Qué pedir y qué esperar», el informe y la hoja «Qué pedir» del Excel |
| **Reporte en Excel** con hojas, gráficas y la fórmula de cada número, para su contador | «Tus números» → «Descargar reporte en Excel» |
| **Sus datos limpios**, en un respaldo o directo en su base de datos | «Tus datos» → respaldo `.zip` o «Enviar el modelo a tu base de datos» |
| **Una lista de errores en sus archivos** (fechas, totales que no cuadran, nombres mal escritos) para que su equipo los corrija | «Revisa» y la «Bitácora» |

## Para quién

Empieza por negocios que ya tienen **ventas e inventario en Excel o en un sistema que exporta a Excel**: abarroterías, minisúper, ferreterías, farmacias, distribuidoras pequeñas. Son los casos que la app ya entiende mejor; hay ejemplos en `ejemplos/`.

## Cómo es el mes, paso a paso

1. **Pides dos cosas:** el archivo del mes y **un número**, la venta neta del mes según su caja o su sistema (sin ITBMS y con las devoluciones restadas). Con ese número compruebas el informe antes de mandarlo.
2. **Recibes los archivos** del mes sin WhatsApp ni adjuntos de correo sin cifrar. El cliente los sube a una carpeta de **su** nube (Google Drive u OneDrive) compartida solo contigo, o te manda un `.7z` cifrado con 7-Zip (AES-256) cuya contraseña le das por teléfono. Bájalos a la carpeta de ese cliente, fuera de OneDrive (por ejemplo `C:\DataGuia\clientes\<cliente>\entrada\`), y no los dejes en Descargas.
3. **Creas una empresa por cliente** en la barra izquierda (por ejemplo `ferreteria-el-tornillo`). Cada una queda separada.
4. **Subes, revisas y aplicas.** Deja marcada «No guardar columnas de personas»: los nombres de clientes y cajeros, teléfonos, cédulas, correos y direcciones no se guardan. La app no revisa lo escrito dentro de una nota: si el archivo trae una columna de observaciones con nombres o teléfonos, bórrala antes de subirlo. Las reglas que marcaste con «Recordar para archivos parecidos» se aplican solas el mes siguiente.
5. **Compruebas que cuadre:** en «Tus números» → «¿Cuadra con la caja?», escribe el número que te dieron. Si no coincide, la app dice cuánto falta o sobra y dónde buscar primero. No mandes el informe hasta saber por qué.
6. **Descargas el informe** con el nombre del negocio y el reporte de Excel. Los dos dicen si el mes cuadra con la caja.
7. **Los mandas** con un mensaje corto de 3 líneas: lo más importante de «Lo que hay que hacer».
8. **Guardas el respaldo cifrado.** El `.zip` de «Tus datos» no tiene contraseña: cífralo con 7-Zip (formato 7z, AES-256 y «Cifrar nombres de archivo»), guarda el `.7z` en una memoria USB o un disco, nunca en una carpeta que se sincronice con la nube, y borra el `.zip` de Descargas. Si se pierde la computadora, en una nueva se restaura en «Tus datos» → «Restaurar un respaldo», con la misma versión de DataGuía.

La primera vez toma más tiempo (conocer los archivos del cliente). Desde el segundo mes, la mayor parte es subir y revisar.

### El cierre de mes, desde «Clientes»

Desde el segundo mes no hace falta entrar a cada cliente:

1. En la tarjeta del cliente, **«Cerrar mes»** → subes su archivo nuevo → escribes la venta que dice su caja (opcional) → **«Cerrar el mes»**.
2. Se aplican solas las respuestas que ese cliente dejó recordadas. Si no hay nada nuevo, el mes queda cerrado y el informe listo. Si hay algo nuevo (una pregunta, una conexión, días repetidos entre meses), no se cambia nada y la tarjeta dice exactamente qué falta; «Abrir» te lleva a responderlo.
3. Si el mes no coincide con la caja, la tarjeta dice **«No cuadra con la caja»**, con la diferencia y dónde buscar. Si no escribiste el número, dice que falta comparar. También avisa si hay días sin ventas en los que la tienda suele vender.
4. Arriba ves cuántos clientes tienen el mes cerrado, cuántos esperan su archivo y cuántos tienen preguntas.
5. **«Descargar los informes»** baja un solo `.zip` con el informe de una página y el Excel de todos los que están listos. Los que no cuadran quedan fuera; si ya sabes por qué, bájalos al abrir el cliente.

![Ventana «Cerrar mes»: el archivo, la casilla para no guardar columnas de personas y la venta según su caja](img/clients-close.png)

Un mes que no coincide se ve así:

![Tarjeta de un cliente que no cuadra con la caja: la diferencia, los días sin ventas y qué hacer](img/clients-pending.png)

Cada cierre queda en la bitácora con su inicio y su fin (`month_close_started` y `month_close_finished`, con los minutos). La tarjeta muestra «Último cierre: N min». Con eso compruebas con los pilotos si el mes de cada cliente baja de 2 horas a 1.25 o menos.

## Cómo cobrar

Una estructura común en servicios así:

- **Puesta en marcha** (una vez): entender sus archivos, la primera limpieza, el primer informe.
- **Mensualidad:** informe y reporte de cada mes, más una llamada corta para explicarlo.
- **Extras:** más sucursales o archivos, informe semanal, conexión con su base de datos.

**Los precios se descubren vendiendo, no inventando.** Ofrece el primer mes a 3–5 negocios a precio bajo a cambio de su opinión y de permiso para usarlos como referencia. Pregunta cuánto tiempo y cuánto dinero les ahorró, y pon el precio desde ahí.

## Datos personales y confidencialidad (Panamá)

Los archivos de tus clientes traen datos de **sus** clientes (nombres, a veces teléfonos o cédulas). En Panamá rige la **Ley 81 de 2019** de protección de datos personales, reglamentada por el **Decreto Ejecutivo 285 de 2021** ([ANTAI, guía para el sector privado](https://www.antai.gob.pa/wp-content/uploads/2024/01/GUIA-SECTOR-PRIVADO-1.pdf); [DLA Piper](https://www.dlapiperdataprotection.com/index.html?t=law&c=PA)). Tú tratarías esos datos por encargo del negocio.

Cosas sensatas desde el primer día (confírmalas con un abogado):

- **Un acuerdo por escrito** con cada cliente: para qué usas sus datos, que no los compartes, cuánto tiempo los guardas y que los borras al terminar.
- **Trabaja en tu computadora**, con disco cifrado y contraseña. DataGuía guarda todo localmente y no manda nada a internet si la IA externa está apagada.
- **Si usas la IA externa**, los datos personales van ocultos, pero igual menciónalo en el acuerdo. Lo más simple es dejarla apagada o usar la IA local (Ollama).
- **Borra la empresa** cuando termine el servicio: primero entrega el respaldo completo y después usa «Tus datos» → «Borrar todos los datos de esta empresa». Pide escribir el nombre para confirmar, y en la bitácora solo queda una línea que dice que se borró. La tarjeta del cliente en «Clientes» avisa cuando su último archivo tiene más de 31 días y cuando se vence el plazo para borrar (15 días más); los dos plazos se cambian en `.env` (`DATAGUIA_PRIVACY__STALE_DAYS` y `DATAGUIA_PRIVACY__DELETE_DAYS`).
- **La bitácora** deja constancia de cada carga, decisión, respaldo y envío: úsala si alguien pregunta qué se hizo con los datos.

## Lo que la app todavía no hace

Para no prometer de más:

- **Los clientes no tienen cuenta propia:** en tu servidor solo entras tú, con usuario y contraseña ([DESPLIEGUE.md](DESPLIEGUE.md)), y les mandas los informes. Para que el cliente entre por su cuenta falta la fase 6. En tu computadora, sin servidor, no hay login.
- **Que cuadre no prueba que todo esté bien:** se compara un solo número, la venta neta del mes. Si falta una venta y sobra otra igual, el mes cuadra. El inventario y los gastos no se comparan.
- **No se conecta sola** a sistemas contables ni de punto de venta: el cliente exporta a Excel o CSV.
- **Los pronósticos son simples:** la venta esperada del próximo mes, con su margen de error, desde 4 meses de historia. No predice por producto ni por día.
- **El PDF se guarda desde el navegador** («Imprimir» → «Guardar como PDF», en la computadora o el teléfono); no hay un botón que lo descargue de una vez.

## Para mostrarlo en una reunión

- Abre la app con «Probar con datos de ejemplo» y llega a los números en 5 clics.
- Muestra `ejemplos/informe_de_ejemplo.html`: es lo que el dueño va a recibir.
- Si el negocio te pasa un Excel real antes de la reunión, llévalo ya procesado: nada convence más que sus propios números.
