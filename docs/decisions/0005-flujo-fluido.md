# 0005 — Flujo en tres pantallas

- **Estado:** plan aprobado el 2026-11-25; resultado pendiente de revisión
- **Fecha:** 2026-11-25

## Decisiones

| Decisión | Por qué |
| --- | --- |
| **Tres pantallas (`st.navigation`)**, y el resto en el menú «Más» | Cada pantalla pide solo sus datos. Antes se dibujaban las 5 pestañas en cada clic. |
| **El archivo se lee al soltarlo**, sin botón «Subir» | Un clic menos. Cargar no cambia nada: bronce es una copia fiel. |
| **Se revisa la tabla más reciente de cada tipo, más todo el último archivo** | Es lo que entra al modelo. Las tablas viejas siguen en «Detalle de tablas». |
| **Las conexiones se preguntan antes de limpiar** | Se buscan en bronce, así todo se responde en un solo lugar. Si la limpieza revela otra, se pregunta en «Tus números». |
| **«Aplicar» exige la huella de lo que se vio** (`token`) | Si cambia una decisión, una conexión o un archivo en otra ventana, se niega. Aprobar es aprobar lo que está en pantalla (regla 5). |
| **«Aplicar» es todo o nada** | Antes de empezar se copia plata y oro al esquema `previous`. Si algo falla, o la app se cierra a la mitad, se vuelve a esa copia. |
| **Deshacer usa esa misma copia** | Es exacta aunque cambien los umbrales. Se guarda solo una, y no deshace si después pasó algo más nuevo. Las decisiones se conservan. |
| **Las filas de totales van primero** | Cada conversión sabe qué perdería con y sin esas filas. El aviso se calla solo si quitarlas ya está aceptado, o se acepta en el mismo clic. |
| **Las tarjetas iguales se agrupan al mostrarlas**, no al guardarlas | En la bitácora cada decisión sigue separada. |
| **Varias decisiones se guardan juntas** (`PUT /decisions`) | Todas o ninguna, y un clic en vez de once llamadas. |
| **Un total que es cantidad por precio no es raro** | Si hay un error está en la cantidad o el precio, que se revisan aparte. |
| **Un número raro se compara con su producto** | Una nevera de B/. 450 no es rara si todas cuestan eso. Hasta 3 veces lo usual, con 2 ventas más del producto; ambos se configuran. |
| **Las preguntas de la IA se filtran con código** | «¿Cuánto debo reordenar?» no se responde con una tabla de ventas. Los temas están en `question_topics.json`. Si no se sabe qué es la tabla, no se filtra. |

## Límites conocidos

- «Aplicar» tarda unos 6 s con la abarrotería: casi todo es el Guardián revisando cada corrección. No se tocó porque es seguridad.
- El día del inventario que no se ha aplicado se guarda en la sesión: si se cierra la página, se pregunta otra vez.
- Dos tablas del mismo tipo (enero y febrero): solo entra la más reciente, y se avisa. Juntarlas es la fase 3.
- El filtro de preguntas busca palabras: puede dejar pasar o quitar alguna.
- No se buscan precios raros que solo se notan dentro de un producto (arroz a B/. 15): sería una regla nueva.
- Los textos «Upload» y «25MB per file» son de Streamlit y no se pueden traducir.
- Las tablas copiadas en `previous` duplican el espacio de plata y oro.
- En la pantalla de revisión, las filas que se van a quitar siguen contando para otros hallazgos.
