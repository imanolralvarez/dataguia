# Siguiente trabajo: un flujo más fluido

Escrito el 2026-11-24, sobre la rama `phase-2-gold`. Es una reflexión, no una decisión tomada.
Se basa en lo que se vio al usar la app. **La investigación en internet está pendiente.**

## Qué estorba hoy

| # | Problema | Qué se vio |
| --- | --- | --- |
| 1 | Una página larga con 5 pasos y 5 pestañas | No se sabe qué sigue ni cuánto falta |
| 2 | Se repite todo por cada tabla | La abarrotería tiene 2 tablas: unas 12 acciones desde subir hasta ver los números |
| 3 | 15 tarjetas sueltas en ventas | 4 son «esta columna es un número o una fecha» y podrían ser una sola |
| 4 | Las preguntas están repartidas | Las conexiones y la fecha del inventario están en otra pestaña |
| 5 | Lo valioso va al final | Los números salen en la pestaña Modelo, después de todo lo demás |
| 6 | Cada clic recalcula las 5 pestañas | Modelo 0.20 s, asesor 0.18 s, IA 0.28 s, aunque no se miren |
| 7 | Una tarjeta depende de otra y no lo sabe | «Fecha» avisa que perdería `TOTAL GENERAL`, aunque esa fila ya se va a quitar |
| 8 | Avisos de más | Una venta normal de 12 cafés sale como rara |
| 9 | La IA sugiere preguntas que la tabla no responde | «¿Cuántas unidades debo reordenar?» |
| 10 | Textos de Streamlit en inglés | «Upload», «25MB per file» |

## El flujo propuesto: tres pantallas

1. **Sube.** Se suelta el archivo completo. La app lee todas las hojas y muestra el avance.
2. **Revisa.** Todas las tablas juntas, en tres grupos:
   - *Listo para arreglar:* lo que no pierde datos. Un botón, con la lista a la vista.
   - *Necesito tu respuesta:* una pregunta a la vez, incluidas conexiones y fecha del inventario.
   - *Para que sepas:* avisos que no piden nada.
   Al final, un resumen de lo que va a cambiar y un solo botón, «Aplicar», que crea plata y oro.
3. **Tus números.** Es la pantalla de inicio cuando ya hay modelo. Asesor, reglas y bitácora quedan en el menú.

La regla 5 se mantiene: «Aplicar» es la aprobación, y antes muestra qué cambia y qué se pierde.

**Cómo saber si mejoró** (medir antes y después con la abarrotería):

- Acciones desde subir hasta ver los números: de unas 12 a 6 o menos.
- Respuesta de cada clic: menos de 0.5 s.
- Venta neta: sigue en B/. 2,092.20.

## Qué investigar antes de diseñar

1. Cómo guían la importación y limpieza otras herramientas (OpenRefine, Flatfile, Power Query, Airtable), solo como referencia.
2. Formularios por pasos y revelación progresiva (Nielsen Norman Group), y accesibilidad (WCAG).
3. Streamlit actual: `st.fragment`, `st.navigation`, `st.cache_data`, `st.status`, `st.toast`.
4. Si conviene seguir en Streamlit o pasar a React. El plan dice «React después» y la API ya está separada.

## Orden de trabajo

Cada bloque termina con tests, commit y algo que se puede probar.

1. **Rapidez.** Cargar solo lo que se mira. Guardar respuestas que no cambian, siempre separadas por empresa.
2. **Tres pantallas** en Streamlit, en los dos idiomas.
3. **Agrupar tarjetas** y resolver dependencias (totales antes que tipos).
4. **«Aplicar» único** para varias tablas, con resumen previo y deshacer.
5. **Menos ruido:** valores atípicos por producto y preguntas de la IA que la tabla sí responda.
6. **Completar la fase 2:** API externa como segundo proveedor, agente (planear, actuar, verificar) y prueba en Docker.
7. **Fase 3:** huella por fuente, cambios entre cargas y juntar varios meses.
8. Después, las fases 4 a 7 de `docs/PLAN.md`, una a la vez.

## Lo que solo puede decidir Imanol

| Decisión | Recomendación | Bloquea |
| --- | --- | --- |
| Licencia | MIT | Publicar |
| Unir `phase-2-gold` a `main` | Sí, después de probar | Nada |
| Excel real de un negocio | Cuanto antes | Confiar en el diagnóstico |
| Seguir en Streamlit o pasar a React | Streamlit ahora; decidir con la medición | Bloque 2 si se elige React |
| Proveedor y clave de la API externa | Esperar; Ollama alcanza | Parte del bloque 6 |
| Dependencia `pytest-xdist` | Sí: la suite tarda 7 minutos | Nada |
| Encender Docker Desktop | Cuando toque | Prueba en Docker |

## Reglas para gastar menos tokens

- Empezar en una sesión nueva: este archivo, `CLAUDE.md` y `docs/decisions/` bastan.
- Correr solo los tests del módulo que cambia. La suite completa, una vez por bloque.
- Archivos largos con la herramienta de escritura, no con Bash (se corta cerca de 100 líneas).
- Capturas solo al final de cada bloque.
- Si algo depende de una decisión de la tabla, seguir con otro bloque y dejarlo anotado.
