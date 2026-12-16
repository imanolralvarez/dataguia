# Cómo probar DataGuía

Una guía para revisar la app con tus propios ojos, en unos 15 minutos. Usa el archivo de prueba de la abarrotería, así que no hace falta tener datos propios.

## Antes de empezar

1. **Cierra la app si ya estaba abierta.** `iniciar.bat` deja dos ventanas minimizadas («DataGuia API» y «DataGuia UI»); ciérralas. Si no, seguirás viendo la versión anterior.
2. Haz doble clic en `iniciar.bat`. La primera vez puede tardar uno o dos minutos.
3. En la barra de la izquierda, cambia **Empresa** a `prueba`. Así todo queda separado de tus datos: cada empresa tiene su propia carpeta y su propia base.

Para escribirle a la app con tus palabras, abre Ollama antes. Sin Ollama todo lo demás funciona igual.

## El recorrido

| Paso | Qué haces | Qué deberías ver |
| --- | --- | --- |
| 1. Sube | «Probar con datos de ejemplo» (o suelta `tests/fixtures/abarroteria_realista.xlsx`) | Antes, los tres pasos explicados. Después pasa sola a «Revisa», y las tablas se llaman **Ventas** e **Inventario**, como las hojas del Excel |
| 2. Revisa | Abre «Lo que arreglo por ti (6)» | 6 líneas: el número coincide con lo que ves. Cada una se puede apartar |
| | «Sí, son lo mismo» | La pregunta dice «¿**Cód. Art.** de Ventas y **SKU** de Inventario son lo mismo?», con los nombres de tu Excel. Con Ollama también puedes escribir la respuesta y confirmar lo que entendió |
| | «No sé, sigue» en las demás | Pasa a la siguiente sin cambiar nada |
| | «Del día en que subí el archivo» | En el resumen, la fecha es la de **hoy en Panamá**, también si lo pruebas después de las 7 p. m. |
| | «Aprobar y ver mis números» | Tarda unos segundos y muestra el avance |
| 3. Tus números | Nada | La pantalla abre **arriba**, con la Venta neta a la vista: **B/. 2,092.20**, que suma los tres meses. Debajo, cuatro gráficas y el detalle en pestañas |

Si en vez de dejar preguntas para después contestas «Calcular el total de nuevo» en la fila 193, la venta neta da **B/. 2,035.50**, porque ese total pasa de 63 a 6.30.

## Lo nuevo de la versión 0.2.0

1. **Bienvenida y ejemplo:** con una empresa vacía, la primera pantalla explica los tres pasos y ofrece «Probar con datos de ejemplo».
2. **Gráficas:** ventas por mes, productos que más venden, existencias y vendedores. La de meses dice cuánto dejó fuera por fechas en el futuro (la venta de 2062 del ejemplo).
3. **Descargar en Excel (CSV):** junto a los números. Abre en Excel con las tildes bien.
4. **Pestañas:** calidad, fórmulas (el SQL de cada número y gráfica), diccionario y qué cambió.
5. **Asesor al día:** una conexión que confirmaste en «Revisa» aparece como confirmada.
6. **Errores claros:** si algo falla, un mensaje en tu idioma que dice que no se cambió nada, con el detalle técnico en una caja cerrada.
7. **En inglés por enlace:** http://localhost:8501/?lang=en

## Lo que cambió en el pulido anterior, y cómo verlo

1. **Fechas de tu negocio, no de UTC.** Antes, después de las 7 p. m. la app creía que ya era mañana. Mira el resumen en «Revisa» o la «Bitácora»: la hora es la de Panamá. Se cambia con `DATAGUIA_VALIDATION__TIMEZONE` en `.env`.
2. **Cada pantalla empieza arriba.** Baja hasta «Aprobar y ver mis números» y aprieta: «Tus números» abre en su título, no a media página.
3. **Tablas y columnas con tus nombres.** «Ventas» en vez de `abarroteria_realista_ventas`, y «Cód. Art.» en vez de `cod_art`. Si una hoja se llama «Hoja1», o dos hojas tienen el mismo nombre, se usa el nombre interno para no confundirlas.
4. **Singular y plural de verdad.** «Queda 1 pregunta», «1 fila», «Aceptar este arreglo». Antes decía «1 pregunta(s)».
5. **No pregunta dos veces por lo mismo.** Contesta «Calcular el total de nuevo»: la pregunta «Total tiene valores fuera de lo normal» desaparece, porque era sobre ese mismo total. Si deshaces la respuesta, vuelve.
6. **Nombres parecidos bien contados.** Dice «1 nombre de «Cliente» se parece mucho a otro más usado, en 9 filas». Antes decía «9 valores», aunque era un solo nombre repetido.
7. **Qué se borra, dicho claro.** En una pregunta con riesgo dice «“Dejar esas celdas vacías para revisarlas” borraría: 2062-03-28».
8. **Bitácora legible.** Menú «Más» → «Bitácora»: hora de Panamá y un detalle en palabras, por ejemplo «Archivo: … · Hoja: Ventas · Filas: 189», en vez de código.

## Revisa también

- **Idioma:** cambia a English en la barra izquierda; todo debe quedar en inglés, también los plurales.
- **Celular:** achica la ventana del navegador; los pasos y los números se leen en una columna.
- **Deshacer:** en «Tus números», «Deshacer lo último que apliqué» deja la pantalla sin números, y «Revisar mis decisiones» te lleva de vuelta con todo lo que habías decidido.
- **Pregunta** (con Ollama abierto): escribe «¿cuánto arroz vendí en marzo?» y luego «¿y en febrero?». Sin Ollama, los botones contestan igual.
- **Vista del cliente:** lo mismo que vería el dueño: su último mes, qué hacer y su informe.

## Las pruebas automáticas

```powershell
uv run ruff check . ; uv run ruff format --check . ; uv run mypy src ; uv run pytest
```

Tardan unos 13 minutos. Con Docker Desktop encendido, también:

```powershell
uv run python docker/smoke.py
```

## Lo que todavía no está bien

- El botón para subir dice «Upload» y «25MB per file» en inglés. Es un texto de Streamlit que no se puede traducir desde la app.
- Las capturas del README se rehacen con `uv run python docs/img/capture.py http://localhost:8501` (con el ejemplo ya aplicado).
- La IA a veces explica una recomendación correcta con palabras que no vienen al caso. Los números sí se revisan; las frases no.
