# Siguiente trabajo: un flujo más fluido

Escrito el 2026-11-24, sobre la rama `phase-2-gold`. Los bloques 1 a 5 están hechos en la rama `smooth-flow`.
Se basa en lo que se vio al usar la app. La investigación y la medición están abajo.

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

## Investigación (2026-11-25)

| Qué dice la fuente | Qué cambia en el plan |
| --- | --- |
| [NN/g, asistentes por pasos](https://www.nngroup.com/articles/wizards/): sirven a quien los usa poco; mostrar la lista de pasos, botones con nombre propio (no «Siguiente») y poder salir y volver | Las tres pantallas se confirman. El botón dice lo que hace («Revisar», «Aplicar»). Al volver, la app abre donde quedó: las respuestas ya se guardan |
| [NN/g, revelación progresiva](https://www.nngroup.com/articles/progressive-disclosure/): más de dos niveles confunde | En «Revisa» solo hay dos: la pregunta y «ver detalle». El SQL a mano pasa al segundo |
| [W3C, formularios de varias páginas](https://www.w3.org/WAI/tutorials/forms/multi-page/): decir «Paso X de N» en el título y dejar volver a los pasos hechos | El título dice «Paso 2 de 3». Sin límites de tiempo |
| [WCAG 2.2, 3.3.4](https://www.w3.org/WAI/WCAG22/Understanding/error-prevention-legal-financial-data.html): un cambio de datos debe poder deshacerse, revisarse o confirmarse | «Aplicar» cumple las tres: resumen, confirmación y deshacer |
| [WCAG 2.2, 3.3.7](https://www.w3.org/WAI/WCAG22/Understanding/redundant-entry.html): no pedir dos veces lo mismo | La conexión y la fecha del inventario se preguntan una vez y se recuerdan para esa tabla |
| [OpenRefine](https://openrefine.org/docs/manual/cellediting): agrupa valores parecidos y la persona aprueba cada unión | Igual que hoy. «Se parece a» sigue siendo una pregunta, nunca automático |
| [Power Query](https://learn.microsoft.com/en-us/power-query/applied-steps): lista de pasos que se pueden ver y quitar | El resumen de «Aplicar» es esa lista, en palabras simples |
| [Flatfile](https://flatfile.com/docs/): subir, preparar, conectar, validar, exportar. Su conexión automática acepta solo lo muy seguro | Mismo orden. Aquí una conexión siempre se pregunta, por segura que parezca |
| [Streamlit 1.67](https://docs.streamlit.io/develop/quick-reference/release-notes/2026) (ya instalado): `st.tabs(on_change="rerun")` corre solo la pestaña abierta; `st.navigation` da una dirección a cada pantalla | Bloque 1 con pestañas; bloque 2 con `st.navigation`. Se comprobó en la versión instalada |
| [Selector de archivos de Streamlit](https://docs.streamlit.io/develop/api-reference/widgets/st.file_uploader): no se puede traducir | El problema 10 no tiene arreglo limpio. Una instrucción propia queda junto al botón |
| Comparaciones con React: solo blogs y foros, sin mediciones | Seguir en Streamlit: medido, el problema es cargar de más, no Streamlit. Se vuelve a ver al terminar el bloque 2 |

No se encontró una fuente de Airtable útil; no cambia nada.

## Medición de antes (2026-11-25)

`abarroteria_realista.xlsx`, interfaz sin navegador contra la API real, IA apagada. Son 12 acciones:

| # | Acción | Segundos |
| --- | --- | --- |
| 1–2 | Elegir archivo y «Subir» | 1.27 (solo la API) |
| 3 | Inventario: aceptar lo seguro | 0.42 |
| 4 | Inventario: crear versión limpia | 1.12 |
| 5 | Elegir la tabla de ventas | 0.35 |
| 6 | Ventas: aceptar lo seguro | 0.67 |
| 7–8 | Abrir «Fecha» y aceptar | 0.50 |
| 9 | Ventas: crear versión limpia | 2.95 |
| 10 | Pestaña Modelo | 0 (ya estaba cargada) |
| 11 | Confirmar la conexión | 0.70 |
| 12 | Crear el modelo | 1.63 |

Un clic que no hace nada tarda 0.3 s porque se dibujan las 5 pestañas. Con la IA encendida se suman unos 0.28 s. Venta neta: B/. 2,092.20.
Quedan 7 preguntas sin responder; son opcionales y sin respuesta no cambian nada.

**Ajuste a la meta (aprobado):** «menos de 0.5 s» vale para cada clic, salvo los dos que trabajan sobre el archivo (subir y «Aplicar»), que muestran su avance.

## Medición de después (2026-11-25)

Mismo archivo y misma forma de medir. Son **5 acciones** y la venta neta sigue en B/. 2,092.20.

| # | Acción | Segundos |
| --- | --- | --- |
| 1 | Soltar el archivo | 1.02 |
| 2 | Aceptar los 11 arreglos | 0.30 |
| 3 | Confirmar la conexión | 0.36 |
| 4 | Decir de qué día es el inventario | 0.26 |
| 5 | «Aplicar» | 5.8 |

Un clic que no hace nada baja de 0.3 s a entre 0.05 y 0.2 s. La primera carga de la app tarda unos 2 s. Abrir otra pantalla tarda 0.3 s o menos.
Las decisiones de diseño están en `docs/decisions/0005-flujo-fluido.md`.

## Orden de trabajo

Cada bloque termina con tests, commit y algo que se puede probar.

1. ✅ **Rapidez.** Cargar solo lo que se mira. Guardar respuestas que no cambian, siempre separadas por empresa.
2. ✅ **Tres pantallas** en Streamlit, en los dos idiomas.
3. ✅ **Agrupar tarjetas** y resolver dependencias (totales antes que tipos).
4. ✅ **«Aplicar» único** para varias tablas, con resumen previo y deshacer.
5. ✅ **Menos ruido:** valores atípicos por producto y preguntas de la IA que la tabla sí responda.
6. **Completar la fase 2:** API externa como segundo proveedor, agente (planear, actuar, verificar) y prueba en Docker. Plan en `docs/PLAN-BLOQUE-6.md`, 6A (agente), 6B (API externa) y 6C (Docker) hechas; falta probar la API con una clave real.
7. **Pulido de uso (2026-11-29):** ✅ fechas en la zona del negocio, cada pantalla empieza arriba, tablas y columnas con los nombres del Excel, singular y plural, no se pregunta por valores que otra respuesta ya reemplaza, bitácora legible. Cómo verlo: `docs/COMO-PROBAR.md`. Quedan: textos del botón de subir en inglés (Streamlit) y frases de la IA que no vienen al caso.
8. **Producto para presentar (2026-11-29):** ✅ licencia MIT, marca y tema claro, bienvenida con ejemplo, tablero con gráficas y CSV, errores claros, README con capturas, CONTRIBUTING, CHANGELOG y plantillas. Versión 0.2.0. Decisión: `decisions/0007-producto-y-diseno.md`.
9. **Fase 3:** huella por fuente, cambios entre cargas y juntar varios meses.
10. Después, las fases 4 a 7 de `docs/PLAN.md`, una a la vez.

## Lo que solo puede decidir Imanol

| Decisión | Recomendación | Bloquea |
| --- | --- | --- |
| Unir `phase-2-gold` a `main` | Sí, después de probar | Nada |
| Excel real de un negocio | Cuanto antes | Confiar en el diagnóstico |
| Seguir en Streamlit o pasar a React | Streamlit ahora; decidir con la medición | Bloque 2 si se elige React |
| Proveedor y clave de la API externa | Esperar; Ollama alcanza | Parte del bloque 6 |
| Dependencia `pytest-xdist` | Sí: la suite tarda 7 minutos | Nada |

## Reglas para gastar menos tokens

- Empezar en una sesión nueva: este archivo, `CLAUDE.md` y `docs/decisions/` bastan.
- Correr solo los tests del módulo que cambia. La suite completa, una vez por bloque.
- Archivos largos con la herramienta de escritura, no con Bash (se corta cerca de 100 líneas).
- Capturas solo al final de cada bloque.
- Si algo depende de una decisión de la tabla, seguir con otro bloque y dejarlo anotado.
