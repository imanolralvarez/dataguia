# 0008 — Lo que buscan las pymes: datos propios, respaldo e inventario

- **Estado:** aceptada
- **Fecha:** 2026-12-04
- **Pidió:** Imanol («deja esto a nivel profesional, investiga a tu público objetivo»)

## Lo que encontramos

- **Madurez baja en datos:** según el BID, el 70 % de las empresas de América Latina que hicieron su Chequeo Digital está en la etapa inicial de datos y analítica; recomienda empezar con Excel y Power BI. ([BID](https://blogs.iadb.org/innovacion/es/el-poder-de-los-datos-impulsando-la-transformacion-digital-de-las-pymes-de-america-latina))
- **El flujo de caja es la primera preocupación** del 47 % de los dueños. ([vcita](https://intandem.vcita.com/blog/smb-insights/what-do-smbs-want-in-2025/))
- **Las herramientas no se hablan:** el 37 % tiene problemas porque sus herramientas no se integran. ([QuickBooks](https://quickbooks.intuit.com/r/small-business-data/small-business-insights))
- **Hasta 10 horas a la semana** se van en análisis de datos a mano. ([Mailchimp](https://mailchimp.com/business-owners-ai-survey/))
- **Entre 20 % y 50 %** de las empresas de la región tuvo un incidente de ciberseguridad. ([Microsoft](https://news.microsoft.com/source/latam/features/noticias-de-microsoft/encuesta-anual-a-pymes-como-perciben-la-transformacion-digital-el-trabajo-hibrido-y-la-ciberseguridad))

Son encuestas de empresas que venden software: sirven como señal, no como medida exacta.

## Decisiones

| Decisión | Por qué |
| --- | --- |
| **Respaldo completo en un `.zip`** (originales, tablas limpias, modelo, bitácora, manifiesto con sha256, LEEME en dos idiomas) | Responde a «¿dónde quedan mis datos?» y al riesgo de perderlos. Los formatos son abiertos: nadie queda atado a DataGuía. |
| **Modelo en Parquet además de CSV** | Power BI y Excel son la puerta de entrada que recomienda el BID. Parquet conserva fechas y números; CSV abre en cualquier lado. Ambos los escribe Polars, ya instalado. |
| **En los CSV, un texto que empieza con `= + - @` lleva un apóstrofo** | Excel lo ejecutaría como fórmula. Parquet guarda el dato exacto. |
| **El respaldo queda en la bitácora** | Regla 6: todo queda anotado, también quién se llevó los datos. |
| **«Por agotarse»:** días de inventario al ritmo de los últimos 30 días | Quedarse sin lo que más se vende es plata perdida. La ventana termina en la última venta que ya pasó, para que un año mal escrito no la mueva. |
| **«Dinero quieto»:** costo del inventario que no se vendió en 30 días | Ataca la primera preocupación, el flujo de caja: muestra dónde está la plata parada. |
| **Adelanta otra parte de la fase 5** | Las dos gráficas son análisis de inventario. Se hacen con el mismo catálogo fijo que las demás, con su prueba. |

## Lo que no se hizo, y por qué

- **Varios usuarios con contraseña:** sigue en la fase 6. Postgres ya está (ver abajo).

## Agregado después: Postgres (aprobado por Imanol el 2026-12-04)

| Decisión | Por qué |
| --- | --- |
| **`psycopg` como driver** | Es el driver oficial de Postgres para Python y SQLAlchemy lo usa directo. |
| **Metadatos en Postgres** (`DATAGUIA_METADATA_URL`) | Decisiones y bitácora en una base compartida: el primer paso para varios usuarios. Las tablas de cada empresa siguen en su DuckDB. |
| **Enviar el modelo a la base del negocio** (`DATAGUIA_WAREHOUSE_URL`) | Es lo que pide quien ya tiene un servidor: que Power BI o su sistema lean datos limpios sin pasar por archivos. |
| **Un esquema por empresa y reemplazo en una sola transacción** | Nunca medio modelo ni filas repetidas, y ninguna empresa pisa a otra. |
| **Solo Postgres para el envío** | Es la base más común en servidores pequeños y la que se puede probar en CI. Otras (SQL Server, MySQL) se agregan cuando un negocio real las pida. |
| **Las direcciones son secretas** (`SecretStr`) | Llevan la contraseña: nunca van a la pantalla, la bitácora ni los errores. |
| **Pruebas contra un Postgres real en GitHub Actions** | Las que no necesitan servidor corren en todos lados. |
- **Conectar con sistemas contables (QuickBooks, Alegra, Siigo):** cada uno tiene su propia API y su costo. Primero conviene saber cuál usan los negocios reales.
- **Restaurar un respaldo:** hoy el `.zip` sirve para guardar y para llevar los datos a otra herramienta. Restaurarlo en la app es un paso aparte, con su propia prueba.
