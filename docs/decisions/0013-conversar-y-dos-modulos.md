# 0013 — Conversar con la app, un «Revisa» más simple y dos módulos

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Decidió:** Imanol pidió un «Revisa» más intuitivo, poder hablar con la IA en lenguaje natural, cumplir con la protección de datos y separar lo suyo de lo del cliente. El cómo lo decidió Claude

## Qué fallaba

| Lo que encontramos al usarla | Qué se hizo |
| --- | --- |
| «Revisa» tenía varios botones principales compitiendo, listas repetidas y preguntas dobles | Una pregunta a la vez, con un «No sé, sigue», y al final una sola aprobación |
| La ayuda de la IA estaba en un panel aparte y solo recomendaba | Se puede contestar escribiendo, y hay un chat para preguntar por el negocio |
| Al aprobar, la app saltaba a **otro cliente** (Streamlit olvida los campos al cambiar de pantalla) | Se guardan y se devuelven. Hay un test que falla sin el arreglo |
| El cliente y el operador veían lo mismo | Dos módulos |

## El chat

**La IA no escribe SQL ni cifras.** Solo llena un formulario con listas cerradas: tema, medida, período, producto. El código lo valida con Pydantic, arma la consulta, la pasa por el Guardián SQL y responde con textos fijos de `locales/`.

- **Por qué no texto a SQL:** un modelo de 7B que corre en una computadora normal se equivoca de columna sin avisar, y quien pregunta no puede notarlo. Con el formulario, lo peor que pasa es que conteste otra pregunta, y la respuesta dice qué buscó y en qué días.
- **Contra:** solo contesta lo que está en el formulario. Para lo demás dice que no sabe.
- **Los botones de sugerencia no usan IA**, así que funcionan con la IA apagada.
- **En «Revisa»,** la IA interpreta lo que la persona escribió y la persona confirma con un botón. Entender no es decidir.

Medido con `qwen2.5:7b`: entendió 39 de 40 preguntas, unos 2 segundos cada una. **El número es optimista:** el prompt se ajustó mirando esas mismas 40. Se repite con `python -m dataguia.agent.chat_evals`.

## Dos módulos, una app

| Módulo | Qué tiene |
| --- | --- |
| **Operador** | Clientes, subir, revisar, números, asesor, tablas, reglas, bitácora, protección de datos |
| **Cliente** | Una pantalla de solo lectura: sus números, qué hacer, preguntar y su informe |

**La vista del cliente todavía no es una barrera de seguridad.** Es una pantalla para enseñar o compartir en una reunión: quien tiene la sesión del operador puede volver a las herramientas. Para que cada tienda entre desde su casa hace falta una cuenta por tienda, con permisos que revise la API. Es un cambio de seguridad y espera la aprobación de Imanol.

## Lo que queda

- El agente anterior (`/agent/runs`) ya no lo usa la interfaz. Se quita cuando Imanol lo apruebe.
- No se puede borrar un solo archivo ni una sola persona, solo la empresa completa.
- No se detectan días que faltan en medio de un mes.
- Los metadatos no tienen migraciones: se pueden agregar tablas, no cambiar columnas.
