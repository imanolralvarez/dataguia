# Piloto con negocios reales

DataGuía se probó con archivos creados a imagen de los reales ([EVALUACION.md](EVALUACION.md)). Los de verdad siempre traen sorpresas. Este kit sirve para probarla con **2 o 3 negocios reales** y aprender lo más posible de cada uno.

**La meta del piloto** no es vender: es ver dónde se traba un dueño y qué número no le cuadra. Cada traba es una mejora.

## 1. Cómo pedir los archivos

Un mensaje corto, por WhatsApp o en persona:

> Estoy probando una herramienta que ordena las ventas de un negocio y dice cómo le fue cada mes. ¿Me prestarías tu archivo de ventas de los últimos 2 o 3 meses, tal como lo tienes? No lo arregles: quiero ver cómo viene de verdad. A cambio te doy tu informe gratis.

Qué pedir:

- **Ventas** de 2 o 3 meses (Excel, CSV o lo que exporte su sistema).
- **Inventario o lista de productos**, si lo tiene.
- **Tal como lo tiene.** Si el dueño «lo limpia» antes, se pierde justo lo que queremos ver.

Qué negocios buscar: distintos entre sí, por ejemplo uno de productos (minisúper, ferretería), uno de servicios (salón, taller) y uno que venda en línea.

## 2. Antes de recibirlos: datos personales

Los archivos pueden traer datos de **sus** clientes. Lee primero [Datos personales y confidencialidad](VENDER.md#datos-personales-y-confidencialidad-panamá).

Para el piloto:

- [ ] Un acuerdo corto por escrito: para qué usas el archivo, que no lo compartes y que lo borras al terminar.
- [ ] Pide que quiten o tapen **cédulas, teléfonos, correos y direcciones**. Los nombres de productos y los montos se quedan.
- [ ] Si los nombres de clientes hacen falta (para ver quién compra más), que los cambien por un código («Cliente 1»).
- [ ] Guarda los archivos solo en tu computadora, no en carpetas compartidas.
- [ ] Al terminar: entrega el informe, borra la empresa en «Tus datos» y borra los archivos.

## 3. La sesión: mirar sin ayudar

Lo ideal es que **el dueño use la app solo** (en tu computadora o con la demo) mientras tú miras. Unos 30 minutos.

**Antes de empezar, dile:**

> No estoy probándote a ti, estoy probando la herramienta. Si algo no se entiende, la culpa es de ella. Piensa en voz alta: dime qué estás buscando y qué esperas que pase.

**Durante la sesión:**

- **No ayudes.** Si pregunta «¿y ahora qué?», responde «¿qué harías tú?». Ayuda solo si lleva más de 2 minutos trabado, y anota en qué.
- **Anota sus palabras exactas.** «No sé qué es esto» vale más que tu resumen.
- **Mira dónde se detiene, dónde duda y dónde hace clic sin leer.**

**Las preguntas que hay que vigilar** (son nuevas y nadie real las ha contestado):

- **Filas iguales sin número de factura:** ¿entiende que pueden ser dos ventas iguales el mismo día? ¿Contesta lo que es verdad en su negocio o lo primero que ve?
- **Total del pedido repetido en cada línea** (en exportaciones de tiendas en línea): ¿entiende por qué se pregunta?
- **Fechas dudosas** (03/04: ¿marzo o abril?).

**Al final, pregunta:**

1. ¿Cuánto vendiste el mes pasado? ¿Coincide con lo que muestra la app? Si no, ¿por qué crees?
2. ¿Qué fue lo más útil? ¿Y lo que menos entendiste?
3. ¿Qué harías distinto en tu negocio con lo que viste?
4. ¿Pagarías por recibir esto cada mes? ¿Cuánto te parece justo?

## 4. Plantilla de hallazgos

Copia esta tabla por cada negocio. Guárdala fuera del repo, porque trae datos del negocio.

**Negocio:** (tipo, no el nombre) · **Archivos:** (formato, filas, meses) · **Fecha:**

| Paso | Qué pasó | Sus palabras | ¿Grave? | Idea de arreglo |
| --- | --- | --- | --- | --- |
| Subir | | | | |
| Revisar (preguntas) | | | | |
| Tus números | | | | |
| Informe | | | | |

**¿Los números cuadran?** Venta del mes según el dueño: ____ · según DataGuía: ____ · diferencia y por qué: ____

**¿Lo pagaría?** Sí / No / Tal vez, y cuánto: ____

## 5. Después del piloto

- Junta los hallazgos de todos los negocios y ordénalos por cuántos dueños se trabaron en lo mismo.
- Un número que no cuadra va primero: si los números no son confiables, nada más importa.
- Los problemas que se repitan se arreglan en la app, con un archivo de prueba **anónimo** en `tests/fixtures/` que reproduzca el caso, nunca con el archivo real.
