# DataGuía — Plan del proyecto

Nov 22, 2026 · @imanol

## Visión

DataGuía es una app de código abierto donde una empresa pequeña sube sus archivos, y la IA los diagnostica, los limpia, los analiza y le explica qué otros datos le conviene juntar. Todo queda a la vista: cada consulta SQL que se ejecutó se puede ver, aprobar y exportar.

La app trabaja como un equipo de datos completo en tres roles: **ingeniero de datos** (ordena, limpia, modela y prueba), **científico de datos** (analiza, pronostica y encuentra patrones) y **analista de BI** (convierte todo en indicadores, dashboards y reportes para decidir).

**El problema.** Muchas pymes tienen ventas en un Excel, inventario en otro y clientes en un cuaderno. No saben qué datos tienen, cómo se relacionan ni qué preguntas pueden responder con ellos. Contratar a un analista o una herramienta de BI les queda grande.

**Para quién es.** Dueños y encargados de negocios pequeños y medianos con cero conocimiento técnico: tiendas, distribuidoras, restaurantes, productores locales.

**Qué la hace distinta.**

- **Es un asesor, no solo una herramienta.** Explica en lenguaje simple qué tiene el usuario y qué le falta. Si sube ventas, le recomienda subir inventario y le explica cómo se conectan.
- **Es transparente.** La IA nunca toca los datos directamente: propone SQL y el motor lo ejecuta. El usuario ve cada paso.
- **Es privada.** La IA solo ve el esquema y unas filas de muestra, nunca la base completa. También funciona con un modelo local.
- **Es abierta y gratuita**, sostenida por donaciones.

## Funcionalidades

La app tiene siete módulos. Los tres primeros funcionan sin IA y son la base de todo.

1. **Carga de datos.** CSV, Excel (varias hojas) y JSON. Más adelante, conexión a Postgres, MySQL y Google Sheets. Cada archivo se convierte en una tabla dentro de un espacio de trabajo por empresa.
2. **Diagnóstico automático.** Por columna: tipo detectado, % de nulos, valores únicos, mínimo y máximo, ejemplos. Por tabla: filas duplicadas, columnas candidatas a clave, fechas en formatos mezclados, números guardados como texto. Termina con un puntaje de calidad de 0 a 100.
3. **Detección del tipo de datos.** Reconoce si una tabla parece de ventas, inventario, clientes, productos, compras o gastos, según sus columnas.
4. **Asesor de datos (IA).** Explica en lenguaje simple qué tiene la tabla, qué preguntas puede responder y qué otras bases le conviene subir, con la columna por la que se conectan. Cuando hay dos tablas, propone la relación y la valida: calcula qué porcentaje de los valores coincide en ambas.
5. **Limpieza asistida.** La IA propone un plan, paso por paso, en SQL: quitar duplicados, unificar fechas, recortar espacios, convertir tipos, rellenar o marcar nulos. Cada paso muestra cuántas filas cambia antes de aprobarlo y se puede deshacer.
6. **Preguntas en español.** El usuario pregunta "¿qué producto se vende más en diciembre?" y recibe la consulta SQL, la tabla de resultados, una gráfica y una explicación de dos líneas.
7. **Dashboard automático y reportes.** Según el tipo de datos arma los KPIs típicos (ventas por mes, top productos, rotación de inventario, productos sin stock). Se exporta a PDF y el historial completo de consultas se exporta como script `.sql`.

### Qué recomienda el asesor

Estas son las reglas base del asesor. La IA las usa como guía y las explica con las columnas reales del usuario.

| Si subes | Te recomienda subir | Se conectan por | Lo que puedes responder juntando ambas |
| --- | --- | --- | --- |
| Ventas | Inventario | Código de producto (SKU) | Qué se agota, qué está parado, días de inventario que te quedan |
| Ventas | Productos (catálogo con costo) | Código de producto | Margen real por producto y categoría |
| Ventas | Clientes | ID o nombre de cliente | Quién compra más, quién dejó de comprar, ticket promedio |
| Inventario | Compras a proveedores | Código de producto | Cuánto tarda cada proveedor, cuándo reordenar |
| Ventas | Gastos | Fecha (mes) | Utilidad mensual aproximada |
| Ventas | Sucursales o vendedores | ID de tienda o vendedor | Desempeño por punto de venta |

Si la columna de unión no existe o se llama distinto ("Cod\_Art" en una y "SKU" en otra), el asesor lo detecta y explica cómo arreglarlo.

## Idiomas: español e inglés

La app funciona completa en español o en inglés, y el usuario cambia el idioma en cualquier momento desde los ajustes. El idioma de la interfaz y el idioma de los datos son independientes: alguien puede usar la app en inglés y subir un Excel con columnas en español.

**Qué cambia con el idioma**

- Interfaz completa: menús, botones, tarjetas de validación, mensajes de error y ayuda.
- Explicaciones de la IA en los tres roles, resúmenes de dashboards y avisos de cambios de formato.
- Reportes PDF, correos programados, plantillas de estandarización y el mensaje para proveedores. Cada uno puede generarse en el otro idioma si el destinatario lo necesita.
- Diccionario de datos y bitácora, con nombres de métricas traducidos de forma consistente.

**Qué entiende en ambos idiomas, sin importar el idioma elegido**

- Nombres de columnas: "Fecha" o "Date", "Precio" o "Price", "Cliente" o "Customer", para deducir el tipo esperado y recomendar bases complementarias.
- Valores: "Sí/No" y "Yes/No", nombres de meses como "marzo" o "March", abreviaturas de días.
- Preguntas en el chat, escritas en cualquiera de los dos idiomas.

**Formato regional aparte del idioma.** El orden de las fechas, los separadores de miles y decimales y la moneda se configuran por separado. Un usuario en inglés puede trabajar con fechas día/mes y balboas sin problema.

**Cómo se construye**

- Ningún texto va escrito directamente en el código: todo vive en archivos de traducción (por ejemplo `es.json` y `en.json`), desde la fase 1.
- Un test automático revisa que cada texto exista en ambos idiomas.
- La IA recibe el idioma como parámetro y un glosario fijo de términos (capa oro = gold layer, huella = schema fingerprint), para que no traduzca lo mismo de formas distintas.
- Las reglas de detección (sinónimos de columnas, catálogos, palabras clave) se guardan en diccionarios bilingües que se pueden ampliar.
- El README y la documentación del repo también van en los dos idiomas, lo que ayuda a atraer contribuidores de otros países.

## Validaciones y confirmación del usuario

Cada validación se explica en lenguaje simple, muestra la evidencia y espera que el usuario confirme. Nada se cambia sin su aprobación, y el archivo original siempre se conserva.

### Tipo de dato por mayoría y por tipo esperado

La app no confía en el tipo que trae el Excel. Prueba cada valor de la columna contra los tipos posibles (entero, decimal, moneda, porcentaje, fecha, sí/no, código, texto) y cuenta cuántos encajan en cada uno.

1. **Tipo por mayoría:** gana el tipo que cumple un umbral, por ejemplo 90 % de los valores no vacíos (configurable). Los que no encajan se listan como excepciones.
2. **Tipo esperado:** el nombre de la columna sugiere qué debería ser. "Fecha\_venta" debería ser fecha, "Precio" un decimal, "Teléfono" o "SKU" texto aunque solo tengan dígitos, porque los ceros a la izquierda importan.
3. **Si coinciden,** se propone el tipo con confianza alta. **Si no coinciden o ningún tipo llega al umbral,** se le pregunta al usuario.

Ejemplo de mensaje: *"La columna Precio parece numérica: 1,180 de 1,200 valores son números. Hay 20 que no lo son, por ejemplo 'N/A', '12,50 $' y 'gratis'. ¿La convierto a número y dejo esos 20 como vacíos para que los revises?"*

### Validaciones por tipo

| Validación | Qué revisa | Cómo lo resuelve |
| --- | --- | --- |
| Fechas | Formatos mezclados (15/03/2026, 2026-03-15, 15-mar-26), números de serie de Excel (46096), fechas imposibles (31/02), futuras o muy antiguas | Si hay valores con día mayor a 12 deduce si es día/mes o mes/día; si sigue ambiguo, pregunta. Por defecto asume día/mes, como se usa en Panamá |
| Números y moneda | Separadores (1.234,56 contra 1,234.56), símbolos (B/., $), negativos en ventas, ceros sospechosos, valores atípicos | Detecta el formato dominante y marca los atípicos sin borrarlos |
| Nombres de columnas | Espacios, tildes, símbolos, nombres repetidos o vacíos | Propone un nombre técnico limpio (fecha\_venta) y guarda el original para mostrarlo |
| Nombres en los datos | Variantes del mismo valor: "Panamá", "panama", "PANAMA ", "Pnamá" | Agrupa por similitud y propone unificar, pero nunca fusiona sin confirmación |
| Catálogos conocidos | Provincias, países, monedas, sí/no | Compara contra listas de referencia y señala lo que no aparece |
| Claves y duplicados | Filas idénticas, IDs repetidos, códigos vacíos | Muestra los duplicados lado a lado antes de quitar nada |
| Coherencia entre columnas | Total distinto de cantidad × precio, fecha de entrega antes del pedido, stock negativo | Lo reporta como posible error de captura y pregunta qué valor es el correcto |

### Cómo confirma el usuario

1. La app agrupa lo encontrado en tarjetas, ordenadas de lo más grave a lo menos grave.
2. Cada tarjeta dice qué encontró, cuántas filas afecta con ejemplos reales, por qué importa y qué propone hacer.
3. El usuario elige **Correcto**, **Corregir así** (puede editar la propuesta) o **Ignorar**.
4. Las respuestas se guardan como reglas de la empresa. La próxima vez que suba un archivo parecido, se aplican solas y solo se pregunta lo nuevo.
5. Al final, la app muestra un resumen antes/después: puntaje de calidad, filas cambiadas y el SQL de cada paso.

Estas validaciones van en la fase 1 y funcionan sin IA. La IA se suma en la fase 2 para explicar los hallazgos con más contexto y sugerir el tipo esperado cuando el nombre de la columna no es claro.

## Detección de cambios de formato entre cargas

Cuando una fuente se sube cada semana o cada mes, la app aprende cómo es y avisa en cuanto llega distinta. Después la normaliza sola o pide confirmación, según lo que el usuario elija en los ajustes, y sugiere un formato estándar para que el problema no se repita.

### La huella de cada fuente

Con las primeras cargas confirmadas, la app guarda una huella de la fuente, que funciona como un contrato de datos:

- Nombres, orden y tipo de cada columna
- Formato de fechas, números y moneda
- Rangos normales de valores y categorías conocidas (sucursales, productos, códigos)
- Granularidad (una fila por factura, por día o por producto)
- Volumen normal de filas por carga

Cada archivo nuevo se compara contra esa huella antes de entrar a la capa plata. Cada cambio aceptado crea una nueva versión de la huella, así queda el historial de cómo ha evolucionado la fuente.

### Qué cambios detecta

| Cambio | Ejemplo | Cómo lo detecta |
| --- | --- | --- |
| Columna renombrada | "Cod\_Art" ahora llega como "SKU" | Compara el parecido del nombre, el tipo y, sobre todo, si los valores coinciden con los de la columna anterior |
| Columna nueva o eliminada | Aparece "Descuento" o desaparece "Vendedor" | Diferencia contra la huella |
| Orden distinto | Las mismas columnas en otro orden | Empareja por nombre y contenido, no por posición |
| Tipo o formato distinto | Fechas que pasan de 15/03/2026 a 2026-03-15, o decimales con coma | Valida por mayoría contra el formato de la huella |
| Unidades distintas | Precios que llegan en centavos en vez de dólares | Los valores se mueven en bloque, por ejemplo 100 veces más grandes |
| Categorías recodificadas | "PTY" en lugar de "Panamá", o códigos de producto nuevos | Compara contra el catálogo conocido y busca equivalencias |
| Granularidad distinta | Llegan totales por semana en vez de ventas por día | Cambia la relación entre filas, fechas y claves |
| Estructura del archivo | Encabezado en otra fila, otra hoja, otro separador o codificación | Revisa la estructura antes de leer los datos |
| Volumen raro | Llega la mitad de las filas de siempre | Compara contra el rango normal de la fuente |

### Qué hace cuando encuentra un cambio

Cada cambio recibe un nivel de confianza y la respuesta depende de ese nivel y de los ajustes:

1. **Cambio ya conocido:** si existe una regla guardada ("SKU = Cod\_Art"), la aplica sola y lo anota en la bitácora.
2. **Cambio claro, confianza alta:** si el usuario activó la normalización automática, la IA lo corrige, avisa qué hizo y deja la opción de deshacer. Si no la activó, lo propone y espera.
3. **Cambio dudoso:** pausa la carga de esa columna y pregunta, mostrando ejemplos del antes y el después.
4. **Cambio que rompe algo:** si falta una columna clave o cambia la granularidad, bloquea el paso a plata y explica por qué, para que no se dañen los dashboards.

Ejemplo de aviso: *"El archivo de ventas de esta semana trae la columna 'SKU' en lugar de 'Cod\_Art'. El 98 % de los códigos coincide con los de semanas anteriores, así que parece la misma columna con otro nombre. ¿La trato igual de ahora en adelante?"*

### Ajustes por fuente

- **Modo:** solo avisar, sugerir y esperar aprobación, o normalizar automáticamente.
- **Umbral de confianza** para actuar sola, por ejemplo 95 %.
- **Qué puede corregir sola:** renombres, formatos de fecha y número, orden de columnas. Lo demás siempre pregunta.
- **Avisos:** en la app, por correo o ambos.

Todas las correcciones se guardan como reglas de normalización visibles y editables. Nunca son cambios escondidos: el SQL de cada una aparece en la bitácora.

### Sugerencias de estandarización

Además de corregir, la app ayuda a que los datos lleguen bien desde el origen:

- **Formato recomendado:** propone nombres de columna fijos, fechas en formato año-mes-día, un solo formato de moneda y catálogos de códigos.
- **Plantilla descargable:** genera un Excel con las columnas correctas y listas desplegables para que quien envía los datos no pueda escribir variantes.
- **Mensaje para el proveedor o cliente:** redacta una explicación simple del formato que se espera, lista para enviar a quien manda el archivo.
- **Puntaje de estabilidad:** cada fuente muestra cuántas veces cambió de formato en el tiempo. Así el usuario ve cuáles fuentes le dan más trabajo y con quién hablar primero.

## Cómo piensa: el método de un ingeniero de datos

La app no responde pregunta por pregunta: sigue el mismo método que usaría un ingeniero de datos con experiencia, y explica cada decisión como si estuviera enseñándole al dueño del negocio.

### El método, paso a paso

1. **Entender el negocio antes que los datos.** Pregunta qué vende la empresa, qué decisiones quiere tomar y cada cuánto actualiza sus archivos. De ahí salen las preguntas clave que guían todo lo demás.
2. **Inventario de fuentes.** Para cada archivo define qué es, qué período cubre, cada cuánto llega y su granularidad: "una fila = una línea de factura" o "una fila = un producto por día".
3. **Perfilar y validar.** Aplica las validaciones de la sección anterior y confirma con el usuario.
4. **Modelar.** Separa hechos (ventas, movimientos de inventario) de dimensiones (productos, clientes, tiendas, fechas). Define claves y relaciones con su cardinalidad, por ejemplo "un producto tiene muchas ventas", y las comprueba con los datos.
5. **Definir métricas una sola vez.** Venta neta, margen, ticket promedio o rotación tienen una fórmula visible y única. Todo dashboard usa esa misma definición.
6. **Escribir pruebas de calidad.** Por cada tabla: columnas que no pueden venir vacías, valores únicos, relaciones válidas, rangos lógicos, volumen esperado de filas y fecha más reciente.
7. **Hacerlo repetible.** El archivo del próximo mes entra por el mismo camino, con carga incremental. Si cambia el esquema (una columna nueva o renombrada), lo detecta y pregunta antes de seguir.
8. **Documentar.** Genera un diccionario de datos, el linaje de cada métrica (de qué columnas sale) y una bitácora de decisiones.
9. **Monitorear.** Avisa si llegan menos filas de lo normal, fechas fuera de rango o un producto que nunca se había visto.

### Las capas de datos

&#91;embedded content: capas de datos · bronce, plata, oro\]

Es la arquitectura de medallón que se usa en la industria. El usuario siempre puede ver en qué capa está cada tabla y por qué todavía no avanza.

### Cómo se construye la IA para que piense así

- **Un agente con herramientas, no un chat.** La IA no escribe respuestas sueltas: usa herramientas concretas como perfilar tabla, proponer modelo, ejecutar consulta, correr pruebas y registrar decisión.
- **Ciclo planear, actuar, verificar.** Primero muestra su plan. Luego ejecuta un paso, revisa el resultado con una prueba y solo entonces sigue. Si una prueba falla, explica qué pasó en vez de continuar.
- **Pregunta cuando no está segura.** Si la confianza es baja (una relación que solo coincide en 60 % de los valores, una fecha ambigua), consulta al usuario en lugar de adivinar.
- **Explica el porqué.** Cada paso trae una línea como "separo productos de ventas para no repetir el nombre del producto en cada venta". Hay un modo "aprender" que profundiza más.
- **Reglas fijas que la IA no puede saltarse.** Las pruebas, el Guardián SQL y la aprobación del usuario son código, no instrucciones en el prompt.

Un límite honesto: la app cubre los casos comunes de una pyme. Para integraciones complejas (varios sistemas, millones de registros diarios), debe recomendar apoyo de un profesional.

## Cómo piensa: el método de un científico de datos

Cuando los datos llegan a la capa oro, la app cambia de rol: deja de ordenar datos y empieza a responder preguntas del negocio con evidencia. El ingeniero prepara el terreno y el científico solo trabaja sobre tablas que ya pasaron sus pruebas.

### El método, paso a paso

1. **Partir de una pregunta del negocio.** "¿Por qué bajaron las ventas en marzo?" o "¿cuánto debo pedir para diciembre?", nunca "hagamos un modelo".
2. **Explorar primero.** Distribuciones, tendencias, estacionalidad y comparaciones por segmento, con gráficas explicadas.
3. **Plantear hipótesis.** Por ejemplo, "la caída viene de una sola sucursal" o "es un producto que se agotó". Luego las revisa una por una.
4. **Elegir la técnica más simple que funcione.** Un promedio móvil bien explicado vale más que un modelo complejo que nadie entiende.
5. **Validar contra una línea base.** Todo pronóstico se compara con uno ingenuo, como "igual que el mismo mes del año pasado", y se prueba con datos que el modelo no vio. Si no le gana, lo dice.
6. **Comunicar con incertidumbre.** Da rangos y no números exactos: "entre 180 y 220 unidades". También dice qué tan confiable es el resultado y por qué.
7. **Terminar en una acción.** Cada análisis cierra con qué haría el negocio con ese resultado y qué dato faltaría para estar más seguro.

### Análisis que ofrece

| Análisis | Pregunta que responde | Datos que necesita | Técnica base |
| --- | --- | --- | --- |
| Pronóstico de demanda | ¿Cuánto voy a vender el próximo mes? | Ventas con fecha, idealmente 12 meses o más | Series de tiempo clásicas, comparadas contra la línea base |
| Reorden de inventario | ¿Qué debo pedir y cuándo? | Ventas, inventario y tiempos de proveedor | Pronóstico más punto de reorden y stock de seguridad |
| Segmentación de clientes | ¿Quiénes son mis mejores clientes y quiénes se están yendo? | Ventas con ID de cliente | RFM (recencia, frecuencia, monto) y agrupamiento |
| Productos que se compran juntos | ¿Qué combos o promociones armo? | Ventas a nivel de factura | Reglas de asociación |
| Clasificación ABC | ¿Qué productos sostienen el negocio? | Ventas y productos | Pareto por venta o margen |
| Detección de anomalías | ¿Pasó algo raro esta semana? | Ventas o inventario con fecha | Desviaciones contra lo esperado por día y temporada |
| Explicar un cambio | ¿Por qué subió o bajó un indicador? | Cualquier métrica con segmentos | Descomposición por sucursal, producto, precio y volumen |

### Reglas que lo mantienen honesto

- **Verifica que haya datos suficientes antes de empezar.** Si no alcanzan, lo dice y explica qué falta, en lugar de forzar un resultado.
- **Correlación no es causa.** Cuando encuentra una relación, la presenta como pista que hay que confirmar, no como explicación definitiva.
- **Sin cajas negras.** Cada resultado muestra qué datos usó, qué técnica aplicó y cómo se validó.
- **La IA no ejecuta código libre.** Elige de un catálogo de análisis ya programados y probados, y solo decide los parámetros. Eso protege el servidor y hace los resultados reproducibles.

## Cómo piensa: el método de un analista de BI

El rol de BI convierte el trabajo de los otros dos en algo que el dueño revisa en cinco minutos y le dice qué hacer. Su pregunta guía es: ¿qué necesita ver esta persona para decidir?

### El método, paso a paso

1. **Conocer al público.** No es lo mismo el dueño (visión general), el encargado de bodega (inventario) o el vendedor (sus metas). Cada uno recibe su vista.
2. **Elegir pocos indicadores que importen.** De 3 a 6 KPIs por dashboard, tomados de las métricas que definió el ingeniero, para que todos los números cuadren.
3. **Dar contexto a cada número.** Un indicador solo no dice nada: siempre se compara contra el mes anterior, el mismo mes del año pasado o una meta que el usuario define.
4. **Diseñar para leer rápido.** Lo más importante arriba, el gráfico correcto para cada caso, filtros por fecha, sucursal y categoría, y la opción de bajar al detalle.
5. **Contar la historia.** Cada dashboard trae un resumen en lenguaje simple: qué pasó, por qué y qué revisar. Por ejemplo: "Las ventas subieron 12 % por la sucursal de David; el producto X está por agotarse".
6. **Llevar la información a la persona.** Reportes programados por correo (semanal o mensual) y alertas cuando un indicador se sale de su rango.

### Qué entrega

- **Dashboards por tipo de negocio:** plantillas para tienda, distribuidora, restaurante y servicios, que se ajustan a los datos reales.
- **Metas y semáforos:** el usuario define metas y cada indicador muestra si va bien, en riesgo o mal.
- **Reportes automáticos:** PDF con resumen ejecutivo y envío por correo.
- **Exportación para crecer:** cuando la empresa madure, puede conectar la capa oro a Power BI o Tableau sin rehacer nada, porque el modelo ya está limpio y documentado.

### Cómo trabajan juntos los tres roles

El ingeniero entrega datos confiables en la capa oro, con métricas definidas una sola vez. El científico los usa para explicar y predecir. BI toma ambos y los presenta para decidir: los pronósticos aparecen en el dashboard de inventario y las anomalías llegan como alertas. Si cualquiera de los tres detecta un problema en los datos, lo devuelve al ingeniero en vez de seguir, y todo queda en la misma bitácora.

## Arquitectura y stack

La regla central: la IA nunca toca los datos. Propone SQL, un módulo guardián lo valida y DuckDB lo ejecuta, así cada paso queda registrado y se puede deshacer.

&#91;embedded content: arquitectura · 4 capas\]

Cada empresa tiene su propia base DuckDB; Postgres guarda solo usuarios, permisos y el historial de consultas que el usuario puede ver y exportar.

| Capa | Herramienta | Por qué |
| --- | --- | --- |
| Interfaz | Streamlit en el MVP, React después | Streamlit te deja validar la idea en semanas; React da una experiencia más pulida para usuarios reales |
| API | FastAPI | Ya la conoces, documentación automática, validación con Pydantic |
| Motor analítico | DuckDB | SQL muy rápido sobre CSV y Excel, sin servidor aparte |
| Metadatos | Postgres | Usuarios, empresas, permisos e historial de consultas |
| Validación de SQL | sqlglot | Lee la consulta como árbol y bloquea todo lo que no esté permitido |
| Perfilado | pandas o Polars | Cálculo de nulos, tipos, duplicados y distribuciones |
| IA | LLM por API u Ollama local | Salidas en JSON validadas con Pydantic; proveedor intercambiable |
| Gráficas | Plotly | Interactivas y exportables |
| Tareas largas | Cola de trabajos con Redis (RQ o Celery) | Para archivos grandes sin bloquear la app |
| Infraestructura | Docker, GitHub Actions | Mismo entorno en tu PC y en el servidor, tests y escaneos en cada push |
| Calidad | pytest, ruff, Bandit, pip-audit | Tests, estilo y seguridad automáticos |

## Fases

Cada fase termina con algo que funciona y se puede mostrar. No pases a la siguiente sin tests y sin actualizar el README.

1. **Fase 1: Carga y diagnóstico (sin IA).** Subida de CSV y Excel, tablas en DuckDB, perfil y validaciones de cada columna, tarjetas de confirmación para el usuario, puntaje de calidad, detección del tipo de tabla, interfaz en español e inglés con archivos de traducción. Es lo primero que se programa cuando el plan esté cerrado.
2. **Fase 2: Asesor de datos.** Capa de IA con proveedor intercambiable (API externa u Ollama local). Explicación de la tabla, recomendaciones de bases complementarias, detección y validación de relaciones entre tablas, capas bronce, plata y oro, modelo estrella, pruebas de calidad y diccionario de datos.
3. **Fase 3: Limpieza asistida.** Plan de limpieza en SQL, vista previa del impacto, aprobación paso por paso, deshacer y registro de todo lo ejecutado. Huella por fuente, detección de cambios de formato entre cargas, normalización automática configurable y plantillas de estandarización.
4. **Fase 4: Preguntas en español.** Texto a SQL con validación (solo `SELECT`), resultados, gráfica automática y explicación.
5. **Fase 5: BI y ciencia de datos.** KPIs por tipo de datos, dashboard guardado, exportación a PDF y a script `.sql`, metas con semáforos, reportes programados por correo y alertas. Catálogo de análisis: pronóstico de demanda, reorden, segmentación RFM, clasificación ABC y anomalías.
6. **Fase 6: Cuentas y multiempresa.** Registro, inicio de sesión, espacios de trabajo aislados por empresa, Postgres para metadatos.
7. **Fase 7: Seguridad y lanzamiento.** Pasar el checklist de seguridad completo, despliegue, dominio, página de donaciones, documentación para usuarios.

Para probarlo de verdad, consigue desde la fase 2 un negocio real que te preste su Excel de ventas e inventario. Sus dudas te van a decir qué explicar mejor. Cómo hacerlo: [PILOTO.md](PILOTO.md).

## Seguridad y privacidad

Antes de abrirlo a empresas reales, todos estos puntos deben estar marcados. La guía de referencia es el OWASP Top 10 y, para la parte de IA, el OWASP Top 10 para aplicaciones con LLM.

**Archivos subidos**

- [ ] Límite de tamaño por archivo y por empresa
- [ ] Solo extensiones permitidas, verificando el contenido real del archivo y no solo el nombre
- [ ] Nombres de archivo y de tabla saneados (nada de rutas ni caracteres raros)
- [ ] Archivos guardados fuera de la carpeta pública, cada empresa en su propio espacio
- [ ] Protección contra fórmulas en Excel/CSV exportados (celdas que empiezan con `=`, `+`, `-`, `@`)

**SQL generado por la IA**

- [ ] Las preguntas del chat solo pueden ejecutar `SELECT`, validado con un parser de SQL (sqlglot), no con texto
- [ ] Los pasos de limpieza corren sobre una copia de la tabla y requieren aprobación
- [ ] DuckDB sin acceso a archivos del servidor ni a internet (`enable_external_access = false`)
- [ ] Límite de tiempo y de filas por consulta
- [ ] Cada consulta queda registrada con usuario, fecha y resultado

**IA y privacidad**

- [ ] Al modelo solo se le envía el esquema y como máximo 20 filas de muestra
- [ ] Opción de enmascarar columnas sensibles (cédula, teléfono, correo) antes de mandar la muestra
- [ ] Defensa contra inyección de prompts: el contenido de las celdas se trata como datos, nunca como instrucciones
- [ ] Modo local con Ollama para quien no quiera mandar nada fuera

**Cuentas y acceso**

- [ ] Contraseñas con hash (argon2 o bcrypt), sesiones con expiración
- [ ] Aislamiento entre empresas probado con tests: una empresa nunca ve datos de otra
- [ ] Límite de peticiones por usuario (rate limiting)
- [ ] HTTPS obligatorio, cabeceras de seguridad y CORS restringido

**Operación y código**

- [ ] Ningún secreto en el repo: variables de entorno y `.env` en `.gitignore`
- [ ] Escaneo automático en GitHub: Dependabot, CodeQL y secret scanning
- [ ] Análisis estático con Bandit y pip-audit en cada push
- [ ] Contenedor Docker sin usuario root
- [ ] Respaldos cifrados y opción de que la empresa borre todos sus datos
- [ ] Política de privacidad y términos de uso escritos en lenguaje simple
- [ ] Archivo `SECURITY.md` explicando cómo reportar vulnerabilidades

Panamá tiene la Ley 81 de 2019 de protección de datos personales. Revísala antes de lanzar, sobre todo si las empresas suben datos de sus clientes.

## Donaciones

Las donaciones se reciben por plataformas externas, así la app nunca maneja tarjetas ni datos de pago. Eso te ahorra un riesgo de seguridad enorme.

- **En GitHub:** un archivo `.github/FUNDING.yml` hace aparecer el botón "Sponsor" en el repo. Ahí enlazas GitHub Sponsors y Ko-fi o Buy Me a Coffee.
- **En la app:** una página "Apoya el proyecto" con los mismos enlaces, en qué se usa el dinero (servidor, costo de la IA, dominio) y un agradecimiento a quienes donan.
- **Transparencia:** si crece, Open Collective muestra públicamente cuánto entra y en qué se gasta. Eso da confianza a empresas que quieran apoyar.

Antes de elegir, verifica cuáles plataformas pagan a cuentas en Panamá y qué comisión cobran.

## Limitaciones, oportunidades y riesgos

### Limitaciones

- **La IA se equivoca.** Puede escribir SQL que corre pero responde otra cosa. Por eso siempre se muestra la consulta y una explicación, y el usuario aprueba los cambios.
- **Datos muy desordenados.** Excels con celdas combinadas, varios encabezados o totales en medio de la tabla van a requerir trabajo manual al principio.
- **Tamaño.** DuckDB maneja millones de filas sin problema, pero un servidor barato limita cuántas empresas trabajan al mismo tiempo.
- **Eres una sola persona.** El alcance tiene que ir por fases; intentar todo a la vez es la forma más común de no terminar.
- **Costo de la IA.** Cada pregunta cuesta dinero si usas una API externa. Sin límites por usuario, la cuenta puede crecer rápido.

### Oportunidades

- **Mercado desatendido.** Las herramientas de BI asumen que ya sabes qué es una tabla o un join. Casi ninguna enseña desde cero, y menos en español.
- **El asesor es el diferenciador.** Recomendar qué datos juntar y explicar por qué es algo que ni Power BI ni ChatGPT hacen de forma guiada.
- **Portafolio fuerte.** Cubre ingeniería de datos, análisis, IA aplicada, seguridad y producto. Es una historia muy buena para entrevistas.
- **Comunidad.** Al ser código abierto pueden llegar contribuidores, y universidades o gremios de pymes pueden usarlo para capacitar.
- **Ruta a futuro.** Si funciona, puede tener una versión alojada con plan pagado para empresas, manteniendo la versión abierta.

### Riesgos

| Riesgo | Impacto | Cómo mitigarlo |
| --- | --- | --- |
| Fuga de datos de una empresa | Muy alto: se pierde toda la confianza | Checklist de seguridad, aislamiento por empresa probado, muestras mínimas a la IA |
| La IA da un análisis equivocado y la empresa decide mal | Alto | Mostrar SQL y supuestos, advertir que es apoyo y no asesoría, validar con datos de prueba |
| Abandono por falta de tiempo | Alto | Fases cortas con entregables, un tablero de tareas en GitHub Projects |
| Costos de IA y servidor sin control | Medio | Límites por usuario, caché de respuestas, modo local con Ollama |
| Nadie lo usa | Medio | Probar desde temprano con 2 o 3 negocios reales y ajustar según lo que no entienden |
| Inyección de prompts desde los datos | Medio | Tratar celdas como datos, validar todo SQL con parser, permisos mínimos |

## Necesidades

**Conocimientos que vas a reforzar:** SQL analítico y DuckDB, diseño de APIs con FastAPI, prompts con salida estructurada (JSON), testing con pytest, autenticación y seguridad web, Docker y CI/CD con GitHub Actions.

**Herramientas (casi todas gratis):** GitHub con Actions, Projects y escaneos de seguridad; Python; DuckDB; Postgres; Ollama para el modelo local; una API de LLM para la versión en la nube.

**Costos estimados al lanzar:** dominio (unos USD 10–15 al año), servidor pequeño (de gratis a unos USD 5–20 al mes según el proveedor) y la API de IA según uso. Son rangos aproximados; confirma precios al momento de elegir.

**Datos de prueba:** datasets públicos de retail "sucios" para tests y, sobre todo, uno o dos negocios reales que acepten probarlo.

**Tiempo:** si le dedicas unas 8–10 horas por semana, cuenta con varios meses para llegar a la fase 7. Mejor un MVP sólido en la fase 4 que todo a medias.
