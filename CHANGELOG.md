# Cambios · Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Las versiones siguen [SemVer](https://semver.org/lang/es/).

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
