# Textos para LinkedIn y para escribirle a una tienda

Borradores para que los edites y decidas si y cuándo publicarlos. Nada de esto se ha publicado.

Reglas que seguí, para que las mantengas al editar:

- Que suene a persona: primera persona, frases cortas, sin «revolucionario» ni «potencia tu negocio».
- Solo lo que la app hace hoy. No dice que pronostica, que se conecta sola al POS, que lleva el fiado ni que el cliente entra con su propia cuenta.
- Los números de ejemplo son de la **abarrotería de ejemplo**, que es inventada. Se dice cada vez.
- Antes de publicar, cambia `[enlace a la demo]` y `[enlace al repositorio]` por los enlaces reales y revisa que funcionen.

Imágenes que ya tienes: `docs/img/numbers.png` (tus números), `docs/img/review.png` (revisión), `docs/img/welcome.png` (inicio) y el informe `ejemplos/informe_de_ejemplo.html` (sácale una captura).

---

## Post de lanzamiento

> Durante meses estuve construyendo algo para un problema que vi muchas veces: negocios pequeños que tienen sus ventas en Excel y aun así no saben cuánto vendieron el mes pasado.
>
> No es falta de datos. Es que el Excel trae fechas escritas de tres formas, filas de «TOTAL» en medio, el mismo cliente escrito de cuatro maneras y códigos que perdieron sus ceros. Sacar un número confiable de ahí es trabajo de un analista, y una abarrotería no tiene uno.
>
> Así que hice DataGuía. Subes tus archivos tal como están, la app te dice qué encontró y te pregunta una cosa a la vez: «Fila 193: 6 × 1.05 no da 63. ¿Calculo el total de nuevo?». Nada cambia sin que digas que sí, y todo se puede deshacer.
>
> Al final ves tu venta del mes contra la anterior, tu margen, qué productos se te van a acabar primero y cuánto dinero tienes quieto en mercancía que no se mueve. Y un informe de una página para el dueño, con lo que conviene hacer.
>
> Dos cosas que me importaban:
> • Los datos se quedan en la computadora. La IA que uso corre ahí mismo, no en la nube.
> • Cada número muestra cómo se calculó. Si no cuadra, se puede ver por qué.
>
> Es de código abierto. Por ahora la estoy usando yo con los archivos de cada negocio y les entrego su informe cada mes, porque así aprendo qué les sirve de verdad.
>
> Si tienes una tienda, un minisúper o una abarrotería en Panamá (o conoces a alguien), estoy buscando 3 negocios para probarlo gratis con sus propios datos. Escríbeme.
>
> Demo con una abarrotería de ejemplo: [enlace a la demo]
> Código: [enlace al repositorio]

**Imagen:** `docs/img/numbers.png` o la captura del informe de una página.

---

## «Acerca de» / sección de proyecto en el perfil

**Título del proyecto:** DataGuía: los números de tu negocio, sin saber de datos

**Descripción (para la sección de Proyectos o Destacados):**

> App de código abierto que ordena los archivos de ventas e inventario de una pyme y los convierte en números claros y en un informe de una página. Lee Excel, CSV y JSON tal como vienen, encuentra errores (fechas mezcladas, totales que no cuadran, nombres repetidos) y pide permiso antes de corregir cada uno. Calcula venta neta, margen, ticket promedio, productos por agotarse y dinero quieto en inventario, y muestra la consulta exacta de cada número. Todo corre en la computadora, con IA local opcional.
>
> Hoy la ofrezco como servicio a tiendas, abarroterías y minisúper en Panamá: trabajo sus archivos y les entrego su informe mensual.
>
> Python · FastAPI · DuckDB · Streamlit · Ollama · más de 1,340 pruebas automáticas.

**Párrafo para agregar a tu «Acerca de»:**

> Construyo DataGuía, una herramienta de código abierto para que negocios pequeños entiendan sus ventas e inventario sin contratar a un analista. Me interesa el trabajo de datos que nadie ve: limpiar, revisar y explicar, para que el número final sea confiable. Si tienes una tienda en Panamá y quieres saber qué se te va a acabar antes de que se acabe, hablemos.

---

## Post de seguimiento 1: caso de uso con la abarrotería de ejemplo

> Les muestro qué sale de DataGuía con un caso concreto. Es una abarrotería inventada que uso para probar la app, con tres meses de ventas, pero los problemas del archivo son los de siempre.
>
> El archivo traía de todo: una fila donde 6 unidades a B/. 1.05 sumaban B/. 63 (alguien se comió el punto), el mismo cliente escrito de tres formas y filas de subtotal metidas entre las ventas. La app los encontró y preguntó antes de tocar nada.
>
> Con los datos ordenados, esto fue lo que dijo el informe de marzo:
>
> • Venta neta: B/. 2,092.20, un 26 % menos que en febrero.
> • El azúcar de 2 lb y el jabón de lavar estaban agotados. Si no hay, no se vende.
> • El arroz de 5 lb es el 24 % de toda la venta. Ese no puede faltar nunca.
> • El aceite alcanza para unos 12 días al ritmo de venta del último mes.
>
> Nada de esto es ciencia espacial. Es lo que un dueño sabría si tuviera tiempo de sentarse con su Excel una tarde entera. La idea es que no tenga que hacerlo.
>
> Un detalle que me gusta: si en la pregunta de la fila 193 contestas «sí, calcula el total de nuevo», la venta del mes baja a B/. 2,035.50. Una sola fila mal escrita movía el número en B/. 56.70. Por eso la app pregunta en vez de adivinar.
>
> Puedes ver este mismo ejemplo en la demo, en cinco clics: [enlace a la demo]

**Imagen:** captura del informe de ejemplo (`ejemplos/informe_de_ejemplo.html`).

---

## Post de seguimiento 2: privacidad e IA local

> Una pregunta que me hacen cuando cuento que DataGuía usa IA: «¿y mis ventas se van a internet?».
>
> No. La decisión fue de las primeras que tomé.
>
> Los archivos de una tienda traen datos de sus clientes y de cuánto vende. Eso no tiene por qué salir de la computadora para que alguien le diga qué se le va a acabar. Por eso:
>
> • Todo se guarda en la computadora, con una base separada para cada negocio.
> • La IA que uso (Ollama) corre ahí mismo. No hay pago por consulta ni datos viajando.
> • La IA no toca los datos. Solo propone; el código revisa cada consulta antes de ejecutarla y el dueño aprueba cada cambio.
> • La app funciona completa sin IA. La IA ayuda a explicar, no es la que calcula.
> • Cada carga, decisión y cálculo queda en una bitácora con fecha.
> • El archivo original nunca se modifica, y al terminar el servicio el negocio se lleva todos sus datos en formatos abiertos.
>
> No es magia ni es perfecto: la IA local es más lenta y menos lista que las grandes de la nube, y por eso no le dejo decidir nada. Para una pyme, prefiero eso a tener que explicarle dónde quedaron sus ventas.
>
> Si quieres ver cómo está hecho, el código es abierto: [enlace al repositorio]

**Imagen:** `docs/img/review.png` (muestra que nada cambia sin aprobación).

---

## Post de seguimiento 3: antes y después

> Antes y después, con el mismo archivo.
>
> Antes: un Excel de ventas con filas de SUBTOTAL en medio de la hoja que, si sumas la columna, te inflan la venta. «ROSA» y «Rosa» como si fueran dos vendedoras. «Fonda Doña Mary», «FONDA DOÑA MARY» y «fonda dona mary » como tres clientes. Códigos de producto que en ventas dicen 00123 y en inventario 123. Un total de B/. 63 donde debía decir B/. 6.30.
>
> Después: una página que dice cuánto vendiste, contra el mes pasado, qué tienes que reponer ya, qué producto no puede faltar y cuánto dinero tienes parado en mercancía.
>
> En medio no pasa nada misterioso: la app propone cada arreglo, enseña las filas que cambia y espera a que digas que sí. Lo que es seguro se acepta con un botón; lo dudoso se pregunta. El archivo original queda igual.
>
> Lo que todavía no hace, para que nadie se lleve una sorpresa: no se conecta sola a tu caja (hay que exportar a Excel), no hace pronósticos y no lleva cuentas de fiado.
>
> Si tienes un Excel así en tu negocio, me sirve para seguir mejorando la app. Tú recibes tu informe gratis.

**Imagen:** dos capturas lado a lado, el Excel desordenado (puedes abrir `tests/fixtures/abarroteria_realista.xlsx`) y el informe de una página.

---

## Mensaje corto para una tienda

Para mandar por WhatsApp **después** de haber pasado por la tienda y hablado con el dueño o su encargado. No para mensajes en frío.

> Hola, [nombre], soy Imanol, el que pasó [día] por [nombre de la tienda]. Como le comenté, estoy probando una herramienta que ordena las ventas del negocio y dice cómo le fue en el mes, qué se le va a acabar primero y dónde tiene plata parada en mercancía.
>
> Le mando la foto de cómo se ve el informe (es de una tienda de ejemplo). Si me presta el Excel de ventas de los últimos 2 o 3 meses, tal como lo saca su caja, le preparo el suyo gratis. Puede tapar cédulas y teléfonos de clientes, no los necesito. Sus archivos se quedan en mi computadora, no los comparto y los borro al terminar.
>
> ¿Le parece si se lo llevo la otra semana?

**Adjuntar:** captura del informe de ejemplo. Antes de recibir archivos, firma el acuerdo corto de datos descrito en [PILOTO.md](../PILOTO.md#2-antes-de-recibirlos-datos-personales).

**Versión aún más corta, para dejar en un papel o tarjeta en la tienda:**

> ¿Sabe qué se le va a acabar esta semana? Con el Excel de su caja le preparo un informe de una página con sus ventas del mes, lo que hay que reponer y la mercancía que no se mueve. El primero es gratis. Imanol · [teléfono]
