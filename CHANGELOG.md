# Cambios · Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Las versiones siguen [SemVer](https://semver.org/lang/es/).

## [Sin publicar]

### Nuevo

- **«Revisa» pregunta si el «Total» ya incluye el ITBMS** cuando las filas del archivo lo demuestran. Hasta ahora ese informe salía hasta un 7 % más alto sin avisar. Se pregunta una vez y la respuesta vale para todos los meses. Sin respuesta, los números quedan como estaban. El porqué está en `docs/decisions/0016-total-con-itbms.md`.

### Corregido

- **Una propina vacía ya no deja al restaurante sin números.**
- **La propina dentro de «Total cobrado» ya no cuenta como venta:** se muestra aparte, igual que con un «Total» a secas.
- **«Cambiar» también cambia una respuesta recordada:** antes la regla guardada volvía a contestar lo mismo.
- **«Ver qué cambiaría» ya no dice que nada** cuando los montos vienen con símbolo («B/. 10.70») y todavía no se aprobó leerlos como números.
- **La demo pública toma cada versión nueva en la siguiente visita:** antes seguía con la vieja hasta que se dormía o alguien la reiniciaba a mano.

## [0.8.0] · 2026-12-26

Dice si el mes cuadra con la caja, guarda menos datos de personas y abre más rápido.

### Nuevo

- **¿Cuadra con la caja?** Escribe cuánto vendió el negocio en el mes según su caja, al «Cerrar mes» o en «Tus números», y la app dice si coincide con el informe. Si no, dice cuánto falta o sobra y dónde buscar primero: devoluciones sin restar, ITBMS incluido, días sin ventas o venta repetida. Un mes que no cuadra sale en «Clientes» y no entra en la descarga de todos los informes. El informe del cliente y el Excel lo dicen. Decisión en `docs/decisions/0015-cuadra-con-la-caja.md`.
- **Avisa de los días sin ventas en medio del mes** cuando la tienda suele vender ese día de la semana: puede que al archivo le falte una parte.
- **No guardar columnas de personas:** al subir un archivo y en «Cerrar mes», una casilla marcada al empezar quita las columnas de cliente, cajero o vendedor, teléfono, cédula, correo y dirección antes de guardar nada. Si quita alguna, el archivo que se conserva queda como Excel con el resto de las columnas, y la pantalla siguiente y la bitácora dicen cuáles se quitaron. No revisa lo escrito dentro de una nota. Cambia la regla 5; decisión en `docs/decisions/0014-no-guardar-datos-de-personas.md`.
- **«Clientes» avisa cuando toca borrar datos:** si el último archivo de un cliente tiene más de 31 días, recuerda borrarlos si el servicio terminó y da la fecha límite; pasados otros 15 días, avisa que el plazo venció. Los plazos se cambian con `DATAGUIA_PRIVACY__STALE_DAYS` y `DATAGUIA_PRIVACY__DELETE_DAYS`.
- **Guía con fotos** para quien llega por primera vez: `docs/GUIA-CON-FOTOS.md`.

### Mejor

- **Abre más rápido y avisa que está cargando:** en la misma computadora, la primera pantalla después de encender pasó de unos 34 segundos a unos 7, y la de la demo de unos 33 a unos 12. Antes la página quedaba en blanco todo ese tiempo. El paquete de la IA externa ya no se carga si no la usas.
- **El informe del cliente se imprime en una hoja:** una cara si el negocio solo manda ventas; con inventario y hasta 30 productos por pedir, por los dos lados. Antes salían 3 hojas o más. Sirve para papel carta y A4. Las barras y los colores salen en el papel aunque el navegador tenga apagado «Gráficos de fondo»: antes las gráficas se imprimían sin barras.
- **El informe del cliente dice qué compara el porcentaje:** la tarjeta suma todo el período, y el porcentaje es solo del último mes contra el anterior.
- **La ventana «Cerrar mes» se cierra sola** al terminar: en el teléfono tapaba el resultado. En una laptop pequeña el botón queda a la vista.
- **El respaldo avisa que el .zip no tiene contraseña** y explica cómo cifrarlo con 7-Zip antes de sacarlo de la computadora.
- **Recibir archivos y guardar respaldos:** `docs/VENDER.md` ya no propone correo ni WhatsApp, sino una carpeta compartida del cliente o un 7z cifrado. `docs/DESPLIEGUE.md` guarda los respaldos en `C:\DataGuia\respaldos`, fuera de OneDrive.

### Corregido

- **Al venir de la 0.6.0 o antes, la app pide aplicar otra vez en «Revisa»:** esas versiones no guardaban los números de cada mes. Sin este aviso no aparecían ni «Qué pedir» ni la comparación con la caja, y «Clientes» decía que faltaba el archivo del mes.
- **«Cerrar mes» se queda en su cliente:** al elegir el archivo, la ventana abierta pasaba a ser la del cliente siguiente, y el archivo se podía cargar en la empresa equivocada. Ahora no se mueve y dice de quién es. Al terminar, el campo del archivo queda vacío, para no leerlo dos veces.
- **Una existencia vacía ya no deja a la app sin números:** pasaba si en el inventario faltaba la de un producto que sí se vende (una celda vacía, o la respuesta «Déjalo vacío hasta contarlo»). Ahora ese producto queda fuera de «Qué pedir» y de «Por agotarse», porque vacío significa que nadie lo contó y no que se agotó. El chat tampoco dice que alcanza.
- **Dos personas pueden abrir «Tus números» a la vez** en un servidor recién encendido: antes, una veía «Algo salió mal en esta pantalla».
- **La API ya no se cae al recibir un número que no existe** (`NaN` o infinito): lo rechaza como cualquier dato inválido.

### Mantenimiento

- anthropic 2.21.0, fastapi 0.168.1 y uvicorn 0.57.0.
- **Un aviso conocido, sin arreglo todavía:** CVE-2026-137940, de Pillow 13.0.0, el paquete de imágenes que trae Streamlit. DataGuía no usa la función que falla (`ImageMath`). La revisión de dependencias deja pasar solo ese aviso, hasta que salga la versión corregida.

## [0.7.0] · 2026-12-16

### Nuevo

- **Pregunta con tus palabras:** «¿cuánto arroz vendí en octubre?», «¿y en noviembre?». La IA local solo llena un formulario cerrado; el código arma la consulta, la pasa por el Guardián SQL y responde con textos fijos. Los botones de sugerencia funcionan sin IA. Decisión en `docs/decisions/0013-conversar-y-dos-modulos.md`.
- **Vista del cliente:** una pantalla de solo lectura para el dueño del negocio, separada de las herramientas de quien presta el servicio.
- **Protección de datos:** aviso de privacidad dentro de la app, aviso cuando un archivo trae datos de personas, y ficha técnica con procedimientos en `docs/PROTECCION-DE-DATOS.md`. Quién responde por los datos se pone en `DATAGUIA_PRIVACY__RESPONSIBLE` y `DATAGUIA_PRIVACY__CONTACT`.
- **Licencias de terceros** en `THIRD-PARTY-NOTICES.md`.
- **Archivos de la caja y de la factura electrónica:** la app reconoce sin preguntar lo que exportan Loyverse («Recibos por artículo» y la lista de artículos con existencias), el Excel de documentos emitidos del facturador gratuito de la DGI o de un PAC, y los reportes de PAC con los nombres de la ficha técnica (`dPrItem`, `dValITBMS`…). La venta se cuenta **sin ITBMS**: si el archivo solo trae el total con impuesto, se le resta. Columnas que parecen costo, impuesto o existencia y no lo son («Costo de los bienes», «Tasa ITBMS», «Low stock») ya no se confunden. Archivos de prueba en `tests/fixtures/pos/`; decisión en `docs/decisions/0010-sistemas-de-caja.md`.
- **En tu propio servidor, con login:** `deploy/servidor/` arranca DataGuía con HTTPS automático (Caddy), la API escondida en la red interna, respaldos diarios de cada empresa en una carpeta (14 días) y Ollama opcional. Una sola cuenta de operador: la contraseña se guarda como huella scrypt, la sesión vence a las 8 horas y cinco intentos malos bloquean 15 minutos. Sin sesión la API responde 401, salvo la salud y la demo. La bitácora guarda el usuario real. En producción no arranca sin contraseña. En tu computadora todo sigue igual, sin login. Paso a paso en `docs/DESPLIEGUE.md`; decisión y costos en `docs/decisions/0012-servidor-y-login.md`.
- **Mes a mes (fase 3):** subir el archivo de febrero ya no borra enero de «Tus números». Las ventas y los gastos de varias cargas se juntan; el inventario sigue siendo el más reciente. Si un archivo trae días que ya estaban (un febrero corregido, otra sucursal), la app pregunta si reemplaza esos días o se suman, y mientras tanto usa el más nuevo. Avisa si el formato cambió (una columna que falta o que llega) y no junta un mes cuyas columnas significan otra cosa. Una conexión confirmada vale para el mes siguiente. Si subes varios meses juntos, «Revisa» muestra todos, no solo el último. Archivos de prueba en `tests/fixtures/meses/`; decisión en `docs/decisions/0009-mes-a-mes.md`.
- **Informe mensual con la marca del cliente:** en «Tus datos» se guarda el nombre del negocio y uno de 6 colores; el informe sale con sus iniciales en ese color (sin subir imágenes). Arriba va «Lo que hay que hacer», y una tabla nueva compara este mes con el anterior: venta neta, facturas, unidades y ticket promedio, con el mismo cuidado para un mes sin terminar. Se imprime en A4 y dice cómo guardarlo en PDF.
- **Qué pedir y cuánto:** con inventario y ventas, «Tus números» dice qué productos no alcanzan 2 semanas al ritmo de los últimos 30 días, cuántas unidades pedir y cuánto cuesta el pedido. Primero lo que ya se agotó, luego los productos A. En el teléfono, «Pedir» y «Costo» se ven sin deslizar. El informe trae la lista con el total del pedido, y el Excel la pone en la segunda hoja, lista para el proveedor. Las 2 semanas se cambian con `DATAGUIA_GOLD__ORDER_DAYS`.
- **Productos A (clasificación ABC):** los pocos productos que hacen el 80 % de la venta, para que nunca falten.
- **Venta esperada del próximo mes:** promedio de 3 meses o el mismo mes del año pasado, el que se equivocó menos al probarlo con los meses pasados; el rango es lo que se equivocó en promedio. Con menos de 4 meses terminados no da número. Sin IA ni dependencias nuevas.
- **Pantalla «Clientes» para quien atiende varias empresas:** cada cliente en una fila con su estado (sin datos, hay que revisar, tiene preguntas, cambios sin aplicar, al día), cuántos archivos tiene y cuándo subió el último, la venta neta de su último mes y su último respaldo. «Abrir» lleva a la pantalla donde hay trabajo y «Respaldo» lo descarga. Si hay dos o más clientes, la app empieza ahí. Un cliente creado ahí aparece en la lista de inmediato, aunque no tenga archivos. Solo muestra fechas y estados, nunca el contenido de los archivos. No existe en la demo pública (la API responde 404).
- **Portada y pantallas vacías más claras:** la primera pantalla dice en una frase qué hace la app y pone el botón de datos de ejemplo antes de subir. «Revisa» y «Tus números» sin datos explican qué van a mostrar y llevan con un botón a subir el primer archivo (antes «Tus números» mostraba un error rojo). Capturas del README nuevas, con la pantalla «Clientes».
- **Los respaldos de la versión anterior se pueden restaurar** aunque no tengan las tablas nuevas.
- **Propuestas para vender el servicio** en `docs/MEJORAS.md`: competencia, ideas de otros proyectos y qué hacer primero.

- **Demo pública** para probar DataGuía en el navegador, sin instalar nada (Hugging Face Spaces). Cada visitante tiene su propia empresa temporal, que se borra sola después de 2 horas sin uso; la IA y el envío a bases de datos no se pueden encender en modo demo. Un flujo de GitHub construye la imagen, la prueba y la publica en cada versión. Ver `docs/DEMO.md`.
- **Lista para Streamlit Community Cloud** (gratis): `streamlit_app.py` arranca la API dentro de la misma app, con el modo demo forzado.
- **Más seguridad**, revisada con las listas de [everything-claude-code](https://github.com/affaan-m/everything-claude-code): todas las empresas de la demo comparten un límite de espacio; la API responde con cabeceras de seguridad (sin caché, sin marcos, CSP); el informe para el cliente no puede ejecutar código.
- **Restaurar un respaldo** («Tus datos» → «Restaurar un respaldo»): el `.zip` trae ahora una carpeta `restaurar/` con todo lo que la app sabe de la empresa, y la devuelve completa en una empresa vacía, en la misma computadora o en otra. Nunca sobrescribe, revisa la huella de cada parte, rechaza zips demasiado grandes o de otra versión, y no se abre ningún archivo de base de datos que venga de afuera. Apagado en la demo pública.
- **Kit para el piloto con negocios reales** en `docs/PILOTO.md`: cómo pedir los archivos, cuidar los datos personales, observar sin ayudar y anotar lo que pasa.
- **Registro de la API**: una línea por pedido (método, ruta, resultado y tiempo; nunca el contenido ni los parámetros), al nivel de `DATAGUIA_LOG_LEVEL`, que antes no hacía nada.
- **Si la demo se cae en Windows** (error 0xC0000005), deja escrito en el registro dónde estaba cada hilo, para poder encontrar la causa.

### Mejor

- **«Revisa» más simple:** una pregunta a la vez, con «No sé, sigue», y una sola aprobación al final. También se puede contestar escribiendo: la app dice qué entendió y se confirma con un botón.
- **Corregido:** al aprobar, la app podía saltar a otro cliente.
- **«Tus números» dice qué suma cada tarjeta:** el monto es de todo lo que subiste y la flecha compara solo los dos últimos meses. Antes parecía que el total entero había bajado.
- **En el celular se encuentran «Pregunta» y la «Vista del cliente»:** hay un botón para cada una debajo de los números.
- **La demo pública** ya no muestra un código al azar como nombre del negocio y explica por qué ahí no se puede escribir.
- **Preguntas más claras** para las filas repetidas sin número de factura («¿Son copias o ventas distintas?») y para el total que parece del pedido entero, con un ejemplo de cada caso.

### Corregido

- **Un archivo cortado a mitad de mes ya no aparece como «Mes cerrado»:** si faltan más de 3 días al final, «Clientes» avisa con la fecha de la última venta y no incluye ese informe en la descarga de todos. Si la tienda de verdad cerró esos días, el informe se baja al abrir el cliente.
- **La venta esperada ya no es de un mes que pasó:** si la tienda cierra el último día (el 31 de enero de 2027 es domingo), ese mes igual cuenta como terminado. Si le faltan más de 3 días al final, se toma como un archivo incompleto y no cuenta.
- **La app dice la verdad sobre dónde están los datos:** en un servidor con contraseña ya no dice «Tus datos se quedan en esta computadora».
- **Un Excel antiguo (`.xls`) recibe una explicación** de cómo guardarlo para poder subirlo, en vez de un rechazo en inglés.
- **Casilla para subir archivos en el idioma elegido**, con su límite de tamaño; tarjetas del mismo tamaño en cualquier pantalla; puntos completos en la gráfica de ventas, y montos legibles sobre la barra naranja.
- **«Tus números» en teléfono y laptop:** en el teléfono las tarjetas van de dos en dos y la que queda sola ya no ocupa toda la fila con un número el doble de grande. En una laptop con el menú abierto, las gráficas que iban de dos en dos quedaban tan angostas que cortaban los nombres de los productos; ahora pasan una debajo de otra antes de que eso pase.
- **Las tarjetas de números ya no se aplastan** en pantallas medianas con la barra lateral abierta (quedaban de 95 px, con «Vent…» y sin la comparación): pasan a la fila siguiente, y «vs feb 2026» puede ocupar dos líneas.

### Corregido (probado con 10 tipos de negocio)

Se pasaron por todo el flujo los archivos de 10 negocios distintos: restaurante, tienda de ropa, distribuidora (CSV con `;` y coma decimal), salón de belleza, tienda en línea (exportación en inglés), panadería, minisúper con dos sucursales, farmacia (JSON), ferretería y farmacia de ejemplo. Antes, 2 de los 10 no llegaban a ver sus números; ahora llegan todos.

- **Ya no se borran ventas reales como si fueran copias.** Si el archivo no tiene número de factura, dos filas iguales pueden ser dos ventas iguales el mismo día: ahora se pregunta en vez de quitarlas solas. En la prueba, una farmacia perdía 37 de 160 ventas.
- **Negocios de servicios sin columna «Total»** (salón, barbería): cada fila cuenta como una venta a su precio. Antes no había modelo.
- **Exportaciones de tiendas en línea:** se reconocen columnas como «Lineitem name» y «Created at», y si el total del pedido se repite en cada línea, se pregunta antes de sumarlo (se contaría varias veces).
- **Más nombres de columnas:** servicio, plato, mesero, estilista, barbero, pedido, orden.
- **Las tallas no son errores al escribir:** «Camisa M» y «Camisa L» ya no se ofrecen para unir.
- **Las propinas no son venta:** si el archivo tiene «Propina» y el total la incluye (precio + ITBMS + propina), se saca de la venta y se muestra aparte, en «Propinas». Si una fila no lo prueba, no se toca.
- **La venta neta ya no se corta** («B/. 2,0…») en laptops de unos 1,100 px: los números se achican para caber en su tarjeta.
- **Números de pedido como `#1001`** se reconocen como factura aunque la columna se llame «Name»: ya no se toman por clientes, y aparecen el número de facturas y el ticket promedio.

## [0.6.0] · 2026-12-04

Lista para venderse como servicio de datos. Ver `docs/VENDER.md`.

### Nuevo

- **Informe para el cliente:** una página con el nombre del negocio, sus números y «Lo que hay que hacer» (qué reponer, dinero quieto, si vendió más o menos, su producto estrella). Las recomendaciones salen de reglas fijas, no de IA. Se abre en cualquier teléfono y se imprime a PDF. Ejemplo en `ejemplos/informe_de_ejemplo.html`.
- **Borrar todos los datos de una empresa**, después de escribir su nombre. En la bitácora queda solo una línea que lo dice.
- **Guía para vender el servicio** (`docs/VENDER.md`): qué se entrega, el trabajo de cada mes, cómo cobrar y la ley de datos personales de Panamá.

### Mejor

- **Las devoluciones se reconocen solas:** una venta con cantidad y total negativos ya no se pregunta dos veces ni se ofrece «quitar el signo»; se avisa y se resta de la venta. Menos preguntas para el dueño.
- **Un mes que no terminó se compara por su ritmo** (venta por día), y la pantalla y el informe dicen hasta qué día hay datos. Antes, un mes a medias siempre parecía una caída.
- El rango usual de un total ya no incluye devoluciones, y «Convertir a su tipo» ahora dice «Leer bien fechas y números».

## [0.5.0] · 2026-12-04

### Nuevo

- **Tu base de datos:** desde «Tus datos», un botón envía el modelo limpio a la base Postgres de tu negocio (`DATAGUIA_WAREHOUSE_URL`), en su propio esquema y reemplazando el anterior en una sola transacción. Queda en la bitácora.
- **Metadatos en Postgres:** decisiones y bitácora pueden vivir en Postgres (`DATAGUIA_METADATA_URL`) en vez de SQLite.
- **Postgres opcional en Docker:** `docker compose --profile postgres up`.
- Pruebas contra un Postgres real en GitHub Actions.

### Seguridad

- Las direcciones de las bases son secretas: la contraseña nunca aparece en la pantalla, la bitácora ni los errores.

## [0.4.0] · 2026-12-04

Pensada a partir de lo que buscan las pymes: tener sus datos, no perderlos y saber dónde está su plata. Ver `docs/decisions/0008-lo-que-buscan-las-pymes.md`.

### Nuevo

- **«Tus datos» y respaldo completo:** un `.zip` con los originales, las tablas limpias, el modelo, la bitácora, un manifiesto con la huella de cada original y un LEEME en dos idiomas.
- **Listo para Power BI y Excel:** el modelo viene en Parquet (conserva los tipos) y en CSV.
- **«Por agotarse»:** días de inventario de cada producto al ritmo de los últimos 30 días.
- **«Dinero quieto en inventario»:** costo de lo que no se vendió en 30 días.

### Corregido

- Una columna con `00123` y `123` del mismo producto ya no deja el inventario fuera del modelo.
- Una gráfica que no se puede calcular ya no impide publicar los números: se omite y queda en el log.

### Seguridad

- En los CSV del respaldo, un texto que empieza con `= + - @` no se ejecuta como fórmula en Excel.

## [0.3.1] · 2026-12-04

### Corregido

- La integración continua quedó en rojo con la 0.3.0 por un `assert` en el reporte de Excel. Ya pasa entera.
- Las tarjetas de una misma fila tienen la misma altura, también la que compara con el mes anterior.

### Mantenimiento

- Dependencias al día: `anthropic`, `httpx`, `plotly` y otras, más las acciones de GitHub (checkout 7, setup-uv 7, CodeQL 4).
- La imagen de Docker se queda en Python 3.12, la versión del proyecto.

## [0.3.0] · 2026-12-03

### Nuevo

- **Reporte en Excel** con resumen, una hoja y una gráfica de Excel por cada gráfica, calidad, diccionario y fórmulas. Reemplaza la descarga en CSV.
- **Venta neta contra el mes anterior** en la tarjeta («−26 % vs feb 2026»), y meses por nombre en las gráficas.
- **Dos negocios de ejemplo más** en `ejemplos/`: una ferretería y una farmacia, con el script que los crea y un reporte de muestra.
- **Pie de la app** con la versión, la licencia, el enlace al código y adónde van tus datos.
- **API documentada** en `/docs`, con descripción, licencia y cada sección explicada.
- «Cajero», «cajera» y «cashier» cuentan como vendedor.
- Dependabot, análisis de seguridad con CodeQL y código de conducta.

### Seguridad

- Un texto del archivo que empieza con `=` (por ejemplo `=HYPERLINK(...)`) nunca se vuelve fórmula en el reporte de Excel.

## [0.2.0] · 2026-11-29

La fase 2 completa, con cara de producto.

### Nuevo

- **Pantalla de bienvenida** con los tres pasos y **«Probar con datos de ejemplo»**: una abarrotería inventada para probar sin un archivo propio.
- **«Tus números» como tablero:** tarjetas de indicadores, gráficas (ventas por mes, productos que más venden, existencias, vendedores), descarga en CSV y el detalle en pestañas (calidad, fórmulas, diccionario, qué cambió).
- **Marca:** tema claro con un color propio, logo e íconos en cada sección.
- **Agente «Ayúdame a responder»:** planea, prueba cada arreglo en una copia y recomienda con evidencia. No decide nada.
- **Claude como segundo proveedor de IA**, apagado por defecto, con datos personales siempre ocultos y tope diario.
- **Prueba en Docker** (`docker/smoke.py`), también en GitHub Actions.
- **`?lang=en`** para abrir la app en inglés desde un enlace.
- **Zona horaria del negocio** (`DATAGUIA_VALIDATION__TIMEZONE`, Panamá por defecto).
- Licencia MIT, guía para contribuir y plantillas de issues y pull requests.

### Mejor

- Las tablas y columnas se llaman como en tu Excel («Ventas», «Cód. Art.»), no por su nombre interno.
- Singular y plural de verdad en todos los textos («Queda 1 pregunta»).
- La bitácora muestra la hora de tu negocio y el detalle en palabras.
- Cada pantalla empieza arriba; el resumen de cambios tiene «Deshacer» en la misma fila.
- Un error inesperado muestra un mensaje claro en tu idioma, sin traceback.

### Corregido

- «El día en que lo subí» quedaba un día adelantado después de las 7 p. m. (usaba UTC).
- Se preguntaba por un total «fuera de lo normal» que otra respuesta ya recalculaba.
- «9 valores parecidos» era en realidad un solo nombre repetido en 9 filas.
- La bitácora se caía con una conversión de tipo.
- El asesor pedía revisar conexiones que ya habías confirmado.
- Una venta con año mal escrito (2062) estiraba la gráfica de ventas por mes.

## [0.1.0] · 2026-11

- Fase 1: carga de Excel, CSV y JSON; diagnóstico, validaciones y tarjetas de confirmación; puntaje de calidad; español e inglés.
- Fase 2, primera parte: asesor de bases complementarias, conexiones entre tablas, capas bronce/plata/oro, modelo estrella, pruebas de calidad, diccionario e IA local con Ollama.
