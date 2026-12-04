# Evaluación del proyecto (diciembre 2026)

Una revisión de DataGuía 0.6 con los criterios de [everything-claude-code](https://github.com/affaan-m/everything-claude-code) (ECC), la configuración de Claude Code que ganó el hackathon de Anthropic. Usé sus agentes de revisión y sus skills como listas de control; cada hallazgo se comprobó contra el código, no a ojo.

**Veredicto:** lista como **demo pública y portafolio**, y para usarla **una persona en su computadora** con datos reales. **No está lista** para que varios clientes entren por su cuenta a un servidor compartido: faltan cuentas y migraciones (abajo, en «Lo que falta»).

## Cómo se revisó

| Lente de ECC | Qué mira | Resultado |
| --- | --- | --- |
| `python-reviewer` | inyección, errores tragados, tipos, complejidad | Aprobado. 2 detalles corregidos |
| `fastapi-reviewer` + `rules/python/fastapi.md` | `create_app()`, rutas delgadas, `response_model`, nada bloqueante en `async` | Aprobado |
| `security-reviewer` + `security-review` | secretos, entradas, SQL, XSS, cabeceras, límites, dependencias | Aprobado tras 2 mejoras |
| `silent-failure-hunter` | `except` que esconden fallas | Aprobado: los 3 que hay son a propósito y están explicados |
| `database-reviewer` | índices, tipos, llaves foráneas | Aprobado tras 1 mejora |
| `production-audit` | arranque, salud, rollback, operación, experiencia | Bien para demo; 2 riesgos abiertos |
| `docker-patterns`, `deployment-patterns` | imagen, usuario, secretos, salud | Aprobado |

Además de leer el código, se corrió `ruff` con las reglas extra que piden esos agentes (seguridad `S`, bugs `B`, excepciones `BLE`/`TRY`, complejidad `C90`/`PLR`, `print`, código muerto, fechas sin zona): **0 hallazgos de seguridad, bugs, `print`, código muerto o fechas sin zona**. Quedan 2 funciones con complejidad alta (`install_error_handlers`, `GoldService._tests`), que se leen bien y tienen tests.

## Lo que ya estaba bien

- **La IA nunca toca los datos:** todo SQL pasa por el Guardián (`sqlglot`, como árbol), DuckDB sin acceso externo, con límites de tiempo y filas.
- **Aislamiento por empresa** probado con tests; `company_id` con índice en cada tabla de metadatos y fechas con zona horaria.
- **Secretos** solo por variables de entorno, como `SecretStr`: nunca se imprimen.
- **Calidad continua:** 1,400+ tests (96 % de cobertura), `ruff`, `mypy` estricto, Bandit, pip-audit, CodeQL y Dependabot en cada cambio; CI con Docker y Postgres reales.
- **Imagen de Docker** en dos etapas, con usuario sin privilegios y `.dockerignore` que deja fuera datos y secretos.
- **Errores para personas:** mensajes claros en su idioma; el detalle técnico va al registro, nunca a la pantalla.

## Lo que se corrigió en esta revisión

1. **La demo tenía límite por visitante, pero no en total** (`security-review`, «limitar lo que escribe mucho»). Ahora todas las empresas de la demo comparten 2 GB; si se llena, borra las inactivas y, si no alcanza, avisa con claridad.
2. **Cabeceras de seguridad en la API** (`security-review`, «cabeceras»): sin caché, sin marcos, `nosniff`, sin referer y una CSP estricta.
3. **El informe para el cliente no puede ejecutar código** (`security-review`, XSS): ya escapaba los nombres; ahora la página misma prohíbe scripts.
4. **`/health` comprueba la base de metadatos** (`production-audit`, «la salud prueba que las dependencias responden»): responde 503 si falla.
5. **Índice en la última llave foránea que no tenía** (`database-reviewer`).
6. Un parámetro sin usar y una variable de ciclo sobrescrita (`python-reviewer`).

## Lo que falta, en orden

1. **Cuentas y permisos (fase 6).** Hoy quien abre la app puede abrir cualquier empresa. Es lo que bloquea un servicio en la nube con varios clientes. La demo pública lo evita con empresas al azar y temporales.
2. **Migraciones de la base de metadatos.** Las tablas se crean con `create_all`, que no cambia una base existente: un cambio de esquema (como el índice nuevo) no llega a bases ya creadas. Antes de usar Postgres en producción conviene Alembic (dependencia nueva: requiere aprobación).
3. **Observabilidad.** Los registros son texto simple y no hay reporte de errores (por ejemplo, Sentry). Para un servicio con clientes, registros estructurados y alertas.
4. **Probar con archivos reales** de 3–5 negocios. Los tests usan archivos sucios creados a propósito; los reales siempre traen sorpresas.
5. **Móvil.** El informe se ve bien en el teléfono; la app de Streamlit funciona, pero no se revisó a fondo en pantallas chicas.

## Cómo repetir la revisión

```bash
uv run ruff check src ui --select S,B,BLE,C90,PLR,PERF,SIM,TRY,ERA,T20,DTZ --statistics
uv run mypy src && uv run pytest
uv run bandit -c pyproject.toml -r src ui && uv run pip-audit
```
