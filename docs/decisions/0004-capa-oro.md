# 0004 — Capa oro

- **Estado:** propuesta, pendiente de revisión
- **Fecha:** 2026-11-24

## Decisiones

| Decisión | Por qué |
| --- | --- |
| **Modelo estrella:** hechos (`fact_sales`, `fact_stock`, `fact_expenses`) y dimensiones (`dim_product`, `dim_customer`, `dim_seller`, `dim_branch`, `dim_date`) | Lo que pasó se guarda una vez, y lo que lo describe también. El nombre del producto no se repite en cada venta. |
| **Solo se juntan tablas con una conexión confirmada** | Una conexión equivocada mezcla productos. Sin confirmar, el inventario queda fuera y se avisa. |
| **`dim_product` une los códigos de todas las tablas** | Una venta con un código que no está en inventario conserva su nombre, y ninguna venta se pierde. `?` es solo para ventas sin código. |
| **Los ceros se ignoran solo si el usuario lo confirma y no mezclan códigos** | `123` y `00123` son el mismo código si Excel perdió los ceros. Si en una misma tabla existen `012` y `0012`, no se juntan. |
| **Se construye aparte, se prueba y después reemplaza** | Si falla una prueba importante, el modelo anterior sigue igual. |
| **Pruebas que bloquean:** repetidos, conexiones, mismas filas y misma suma que plata | Son las que harían mentir a un número. Las demás avisan. |
| **El dinero se guarda como decimal exacto** | Sumar miles de centavos con decimales binarios se desvía. |
| **Cada métrica se define una sola vez** (`modeling/metrics.py`) | Dos pantallas no pueden dar dos ventas distintas. |
| **El margen dice qué parte de las ventas cubre** | Sin el costo de algunos productos, el margen es parcial y hay que saberlo. |
| **El Guardián tiene un contexto nuevo** (`check_model`) | Acepta solo `CREATE TABLE gold.x AS SELECT` sobre tablas limpias aprobadas. Ese SQL lo escribe el código, nunca el usuario ni la IA. El chat y la limpieza siguen sin poder crear tablas. |

## Valores elegidos

Las devoluciones restan de la venta neta y se muestran aparte. El inventario es del día que diga el usuario o, si no lo dice, del día de carga. Los clientes se pueden unir por nombre, con aviso.

## Límites conocidos

- Se usa el archivo limpio más reciente de cada tipo. Juntar enero y febrero es parte de la fase 3.
- Las compras a proveedores todavía no entran al modelo.
- Una fecha con el año mal escrito (2062) alarga el calendario. Se avisa con `date_range`.
- Las tablas limpiadas antes de esta versión piden crear otra vez su versión limpia.
- Las consultas de las pruebas y las métricas las escribe el código con `sqlglot`; no pasan por el Guardián porque nadie más puede cambiarlas.
