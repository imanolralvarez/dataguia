# 0001 — Reglas de arquitectura

- **Estado:** aceptada
- **Fecha:** 2026-11-23

## Contexto

DataGuía va a recibir archivos de empresas reales (ventas, clientes, inventario) y va a usar un modelo de IA para explicarlos y proponer cambios. Eso trae tres riesgos grandes: que la IA dañe o filtre datos, que una empresa vea datos de otra y que el usuario no entienda ni pueda revisar lo que pasó con sus datos.

Estas diez reglas existen para que esos riesgos se controlen con código y pruebas, no con buenas intenciones. Son las mismas de `CLAUDE.md`; aquí se explica el porqué de cada una.

## Decisión

| # | Regla | Por qué existe |
| --- | --- | --- |
| 1 | **La IA nunca toca los datos.** Propone SQL o elige un análisis; el código lo valida y DuckDB lo ejecuta. | Un modelo puede equivocarse o ser manipulado. Si nunca tiene acceso directo, el peor caso es una propuesta mala que se rechaza, no datos dañados. |
| 2 | **Guardián SQL** con `sqlglot`: se analiza el árbol de la consulta, el chat solo permite `SELECT`, la limpieza corre sobre copias, DuckDB sin acceso externo y con límites de tiempo y filas. | Buscar palabras como `DROP` en el texto se engaña fácil (comentarios, mayúsculas, funciones raras). Leer la consulta como árbol permite saber exactamente qué hace. Sin acceso externo, DuckDB no puede leer archivos del servidor ni conectarse a internet aunque alguien lo intente. |
| 3 | **La IA no ejecuta código libre.** Los análisis son funciones del catálogo, probadas; la IA solo elige función y parámetros validados con Pydantic. | Ejecutar código generado por un modelo es abrirle el servidor a cualquiera que logre manipularlo. Un catálogo además hace los resultados repetibles y revisables. |
| 4 | **Privacidad:** al modelo solo va el esquema y como máximo 20 filas de muestra, con columnas sensibles enmascaradas si se pide. Las celdas son datos, nunca instrucciones. | Reduce lo que se expone a un proveedor externo. Tratar las celdas como datos evita que un Excel con un texto tipo "ignora tus reglas" cambie el comportamiento de la IA (inyección de prompts). |
| 5 | **Nada cambia sin aprobación**, salvo reglas de normalización que el usuario activó. La capa bronce nunca se modifica. | El dueño del negocio es quien conoce sus datos. Guardar siempre el original permite volver atrás ante cualquier error. |
| 6 | **Todo queda en la bitácora** con fecha, usuario y SQL, exportable como `.sql`. | Transparencia y auditoría: cualquier número del dashboard se puede rastrear hasta su origen, y el trabajo se puede reproducir fuera de la app. |
| 7 | **Las reglas críticas viven en código, no en prompts.** | Un prompt es una sugerencia que el modelo puede ignorar. Un test que falla bloquea el cambio. El prompt nunca es la única barrera. |
| 8 | **Proveedor de IA intercambiable** (API externa u Ollama local) y la fase 1 funciona sin IA. | Evita depender de un solo proveedor, permite el modo 100 % local para quien no quiere mandar nada fuera y controla costos. |
| 9 | **Aislamiento por empresa:** una base DuckDB y una carpeta por empresa, probado con tests. | Una fuga entre empresas destruiría la confianza en el proyecto. Separar físicamente los datos hace que un error de permisos no alcance para mezclarlos. |
| 10 | **Bilingüe desde el inicio:** textos en `locales/es.json` y `locales/en.json`, con test de consistencia. Idioma de interfaz independiente del de los datos y del formato regional. | Traducir una app ya construida es caro y deja textos sueltos. Con el test, olvidar una traducción rompe la build en vez de llegar al usuario. |

## Consecuencias

- Cada funcionalidad nueva tarda un poco más, porque necesita pasar por el Guardián, la bitácora y los textos en dos idiomas.
- A cambio, los errores de la IA quedan contenidos y cada decisión se puede revisar.
- Cambiar cualquiera de estas reglas requiere una nueva decisión en `docs/decisions/` y aprobación explícita.

## Notas de implementación (fase 0)

- La interfaz Streamlit importa el paquete `dataguia` solo para textos y configuración; los datos siempre los pide a la API mediante `dataguia.api.client.ApiClient`.
- La traducción falla con un error si falta una clave o un parámetro, en lugar de mostrar texto vacío.
