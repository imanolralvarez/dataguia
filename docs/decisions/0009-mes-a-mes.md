# 0009 — Mes a mes: juntar las cargas de una misma fuente

- **Estado:** aceptada
- **Fecha:** 2026-12-10
- **Decidió:** Imanol (preguntar cuando los días se pisan)

## Contexto

DataGuía se vende como servicio mensual: cada mes el cliente manda su archivo nuevo. Hasta ahora el modelo oro usaba solo la tabla limpia **más reciente** de cada tipo, así que subir febrero hacía desaparecer enero de «Tus números». Era la falla más grande para vender el servicio.

## Decisiones

| Decisión | Por qué |
| --- | --- |
| **Ventas y gastos se juntan**: todas las tablas limpias del mismo tipo se apilan con `UNION ALL BY NAME` dentro del SQL del modelo | Son hechos que se suman mes a mes. `BY NAME` deja vacía una columna que un mes no trae (el vendedor que empezó a venir en marzo) |
| **El inventario no se junta**: se usa el más reciente | Es una foto de un día; sumar fotos daría existencias falsas |
| **Solo se junta lo que significa lo mismo** (`schema_drift/months.compatible`): mismo concepto en la misma columna y mismo tipo (entero y decimal cuentan como número) | Si «Total» pasó a llamarse «Importe», sumar por nombre dejaría la mitad vacía. Esa tabla no se junta y se dice por qué (`month_not_joined`) |
| **Cambio de formato** (`schema_drift/drift.compare`): se comparan las columnas del archivo nuevo con las del anterior y se avisa de columnas que faltan o que llegan, con el nombre que escribió el usuario | Un aviso, no un bloqueo: casi siempre es una columna más del sistema del cliente |
| **Días que se pisan se preguntan** («¿Reemplaza esos días o se suman?»). Hasta responder, el archivo más nuevo reemplaza esos días | Un febrero corregido no debe contar dos veces; dos sucursales sí. Solo el dueño lo sabe (regla 5). Reemplazar mientras tanto es lo que hacía la app antes, así que no sorprende |
| **La respuesta se guarda** (`month_decisions`) y entra en la firma del modelo, la bitácora y el respaldo | Cambiarla deja el modelo desactualizado y pide aplicar de nuevo, igual que una conexión |
| **Una conexión confirmada vale para el mes siguiente** si es la misma columna en una tabla del mismo tipo | Desde el segundo mes casi no hay que responder nada. Una respuesta para la tabla exacta siempre gana |
| **El linaje nombra cada archivo** de donde sale una columna | «¿De dónde sale este número?» tiene que mostrar enero y febrero, no solo febrero |
| El SQL lo escribe el código con `sqlglot` y pasa por el Guardián | Nada cambia en la regla 1 |

## Lo que no se hizo

- **Juntar por rango de fechas dentro de un mismo archivo** (un archivo con enero completo y medio febrero): se trata igual que cualquier otro; si se pisa con otro, se pregunta.
- **Mostrar otra vez los meses viejos** en «Revisa»: ya se aplicaron. Si alguien cambia una decisión de un mes viejo desde «Detalle de tablas», «Aplicar» vuelve a limpiar ese mes junto con lo demás.
- **Una vista o tabla `silver.ventas_meses`**: no hace falta guardar nada nuevo; la unión vive en el SQL del modelo y en la bitácora.
