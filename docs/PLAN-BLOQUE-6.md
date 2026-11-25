# Plan del bloque 6: completar la fase 2

Escrito el 2026-11-25. **6A y 6B aprobadas y hechas** (ver `decisions/0006-agente-y-api-externa.md`). Falta la prueba real de 6B, que necesita una clave, y 6C.

## 6A. Agente: «Ayúdame a responder»

Hoy la abarrotería deja 7 preguntas sueltas. El agente las estudia y propone una respuesta para cada una, con la prueba al lado. **No decide nada:** tú aprietas el botón de siempre.

Cómo funciona, según el ciclo de `docs/PLAN.md`:

1. **Planear.** La IA elige pasos de una lista cerrada y la app te muestra el plan. No corre nada hasta que aprietes «Empezar».
2. **Actuar.** El código ejecuta un paso a la vez. La IA no escribe SQL.
3. **Verificar.** El código revisa cada resultado. Si no cuadra, el agente se detiene en esa pregunta y lo dice.

| Paso permitido | Qué hace (ya existe en el código) |
| --- | --- |
| `measure_option` | Prueba una corrección en una copia: filas que cambian y celdas que quedan vacías |
| `compare_product` | Compara el valor con lo usual de su producto |
| `check_connection` | Cuánto coinciden dos tablas y si se perdieron ceros |
| `check_quality` | Lee las pruebas del modelo |
| `recommend` | Termina: una opción que existe, «dejar como está» o «esto lo debes decidir tú» |

Reglas en código, no en el prompt:

- Si la opción vacía celdas, o la conexión coincide poco, la recomendación pasa a «decídelo tú».
- Recomendar exige haber medido esa opción antes en la misma corrida.
- Como máximo 12 pasos y un tiempo total. Se puede detener.
- El tope de 20 filas cuenta para toda la corrida. Al modelo le llegan conteos, no tablas.
- Cada paso queda en la bitácora: qué se pidió, qué se midió y qué se envió.

**Archivos:** `src/dataguia/agent/` (modelos, catálogo de pasos, ciclo), `api/agent.py`, `ui/assistant.py`, `locales/`, evaluaciones en `llm/evals.py`.

**Tests primero:** no guarda decisiones; rechaza pasos y opciones inventadas; una celda con órdenes no cambia nada; respeta los topes; si el modelo falla, la pregunta queda igual; una empresa no ve la corrida de otra; todo en la bitácora; español e inglés.

**Riesgo:** `qwen2.5:7b` puede planear mal. Antes de mostrarlo se mide con casos nuevos: los 7 de la abarrotería y otros con trampas. Meta: ninguna recomendación peligrosa y al menos 80 % correctas. Si no llega, el agente queda apagado y se documenta.

## 6B. API externa como segundo proveedor

La regla 8 pide dos. Propuesta: **Claude (Anthropic)**, apagada por defecto. Ollama sigue igual.

| Punto | Propuesta |
| --- | --- |
| Conexión | El paquete oficial `anthropic` (**dependencia nueva**). Trae reintentos, errores claros y adapta los esquemas que la API no acepta completos |
| Encenderla | `provider=anthropic` **y** `allow_remote=true`, como ya se exige hoy para salir de la computadora |
| Clave | Solo en tu `.env`, como `SecretStr`. Nunca en la bitácora, los errores, la API ni la pantalla. La pones tú |
| Privacidad | Al salir de la computadora, los datos personales van siempre ocultos: no se puede apagar. La pantalla dice a quién se manda |
| Gasto | Tope de llamadas por día y empresa, y los tokens de cada una en la bitácora |
| Dirección | Fija. No se puede apuntar la clave a otro servidor |
| Errores nuevos | Clave inválida, límite de uso, respuesta negada y tope diario, en los dos idiomas |
| Si el modelo se niega | Se usa el respaldo automático de la API (otro modelo de Anthropic) y queda en la bitácora qué modelo respondió |

Costo aproximado, con unos 5 000 tokens de entrada y 3 000 de salida por llamada (estimado, no medido):

| Modelo | Explicar una tabla | Una corrida del agente (6 llamadas) |
| --- | --- | --- |
| `claude-opus-5-5` (el mejor del grupo) | unos USD 0.08 | unos USD 0.48 |
| `claude-haiku-5-5` (el más barato) | unos USD 0.002 | unos USD 0.012 |

Según Anthropic, lo enviado por la API se guarda 30 días por defecto y no se usa para entrenar sin permiso expreso ([retención](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention)). La respuesta con forma fija usa [salidas estructuradas](https://platform.claude.com/docs/en/build-with-claude/structured-outputs).

**Archivos:** `llm/anthropic.py`, `llm/config.py`, `llm/__init__.py`, `settings.py`, `.env.example`, `SECURITY.md`, `locales/`, textos del asesor.

**Tests primero, sin internet ni clave real:** la clave no aparece en ningún texto; sin `allow_remote` no arranca; siempre oculta datos personales; tope diario; cada error con su código; el mismo contrato que Ollama.

## 6C. Prueba en Docker

Nunca se ha probado esta fase en Docker. Desde esta app no se enciende Docker Desktop: lo enciendes tú.

1. Construir la imagen y levantar API e interfaz con datos de prueba, sin tocar los tuyos.
2. Recorrido completo: abarrotería, 5 acciones, B/. 2,092.20, deshacer, reiniciar y que todo siga ahí.
3. Revisar usuario sin privilegios, que Ollama se alcance desde el contenedor y que `.env` no quede en la imagen.
4. Dejarlo como un script (`docker/smoke.py`) y correrlo también en GitHub Actions.

## Orden y lo que termina cada parte

1. **6A** con Ollama: no necesita nada tuyo.
2. **6B:** se puede programar sin clave; la prueba real necesita una.
3. **6C** al final, para probar todo junto.

Cada parte termina con tests, ruff, mypy, bandit y pip-audit en verde, textos en ambos idiomas, README y decisión en `docs/decisions/`.

## Lo que solo puede decidir Imanol

| Decisión | Recomendación | Bloquea |
| --- | --- | --- |
| Aprobar 6A | Sí: es lo que más se nota | 6A |
| Proveedor externo y dependencia `anthropic` | Sí, apagado por defecto | 6B |
| Modelo externo | `claude-opus-5-5`; medir `claude-haiku-5-5` con las evaluaciones y bajar si responde igual | Prueba real de 6B |
| Crear la clave y cargar saldo | Cuando quieras; lo haces tú | Prueba real de 6B |
| Encender Docker Desktop | Al terminar 6B | 6C |

**Fuera de este bloque:** chat y SQL escrito por la IA (fase 4), pronósticos (fase 5) y juntar meses (bloque 7).
