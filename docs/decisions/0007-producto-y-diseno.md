# 0007 — Producto y diseño para presentarlo

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Decidió:** Imanol (licencia MIT, gráficas en «Tus números», estilo claro)

## Contexto

La app funcionaba, pero se veía como un prototipo: tema oscuro por defecto, sin marca, números sin gráficas, y quien abría el repositorio necesitaba su propio Excel para probarla. Para presentarla en GitHub hacía falta que se viera y se sintiera como un producto. Revisamos cómo lo resuelven productos parecidos (Metabase, Rows, Julius): una primera pantalla que explica qué pasa, un ejemplo listo para probar, tarjetas de indicadores arriba y gráficas debajo, y el detalle técnico a un clic.

## Decisiones

| Decisión | Por qué |
| --- | --- |
| **Licencia MIT** | La más usada y simple. Sin licencia, nadie podía usar el código legalmente. |
| **Tema claro con un color de marca** (azul petróleo `#0B6E79`), bordes suaves, sin fuentes de internet | Se ve sobrio y profesional. Sin fuentes externas, la página no le pide nada a otro servidor. |
| **Logo propio en SVG** (`ui/assets/`) | Barras que suben y un punto que guía. Pesa menos de 1 KB. |
| **«Probar con datos de ejemplo»** en la primera visita | Cualquiera puede probarla en un clic. Usa la abarrotería de prueba, que es inventada. |
| **Gráficas en «Tus números»** (ventas por mes, productos, existencias, vendedores) | **Adelanta una parte pequeña de la fase 5**, aprobada por Imanol. Cada gráfica se define una vez con SQL fijo (`modeling/charts.py`), como las métricas, se calcula al publicar el modelo y se guarda con él. La pantalla solo la dibuja. |
| **Las ventas con fecha en el futuro no entran en «Ventas por mes»**, y la pantalla dice cuánto quedó fuera | Un año mal escrito (2062) estiraba la gráfica décadas y escondía la tendencia real. No se ocultan: se dicen. |
| **Detalle en pestañas** (calidad, fórmulas, diccionario, qué cambió) | Arriba lo que importa para decidir; lo técnico, a un clic. |
| **Descargar en CSV** | Para abrir los números en Excel sin otra dependencia. |
| **Un error inesperado muestra un mensaje claro** en el idioma de la persona | Nadie debe ver un traceback. El detalle queda en el log y en una caja cerrada. Los tests fallan igual si aparece. |
| **`?lang=en`** en la dirección | Para compartir un enlace que abre en inglés. |
| **Capturas del README con `docs/img/capture.py`** | Edge o Chrome sin ventana, manejado por su protocolo con la biblioteca estándar. Sin dependencias nuevas. |

## Lo que no se hizo, y por qué

- **Fuentes propias (por ejemplo, Inter):** habría que descargarlas o pedirlas a Google. Se queda la de Streamlit.
- **Textos del botón de subir en inglés** («Upload», «25MB per file»): son de Streamlit y no se pueden traducir.
- **Tablero guardado, metas y alertas:** siguen en la fase 5.
