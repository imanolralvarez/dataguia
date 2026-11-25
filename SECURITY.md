# Seguridad / Security

**Español** · [English](#english)

DataGuía guarda datos de empresas reales, así que tomamos muy en serio cualquier problema de seguridad.

## Cómo reportar una vulnerabilidad

**No abras un issue público.** Usa el reporte privado de GitHub:

1. Entra a la pestaña **Security** del repositorio.
2. Haz clic en **Report a vulnerability**.
3. Describe el problema, cómo reproducirlo y qué impacto crees que tiene.

Te responderemos en un plazo de 7 días para confirmar que lo recibimos. Cuando el arreglo esté listo, publicaremos un aviso y, si quieres, te daremos crédito.

## Qué nos interesa especialmente

- Una empresa que pueda ver datos de otra.
- SQL generado por la IA que logre saltarse el Guardián SQL (escritura, lectura de archivos del servidor, acceso a internet).
- Inyección de instrucciones a la IA a través del contenido de un archivo subido.
- Archivos subidos que permitan leer o escribir fuera de la carpeta de la empresa.
- Secretos expuestos en el código, en logs o en respuestas de la API, incluida la clave de la IA externa.
- Datos personales enviados a una IA externa, o datos enviados sin que el usuario la haya encendido.

## Versiones con soporte

El proyecto está en desarrollo temprano. Solo la rama principal recibe arreglos de seguridad.

---

## English

DataGuía stores data from real businesses, so we take any security issue seriously.

### How to report a vulnerability

**Please don't open a public issue.** Use GitHub's private reporting:

1. Go to the repository's **Security** tab.
2. Click **Report a vulnerability**.
3. Describe the problem, how to reproduce it and the impact you expect.

We will acknowledge your report within 7 days. Once a fix is ready we will publish an advisory and, if you wish, credit you.

### What we care about most

- One company being able to see another company's data.
- AI-generated SQL that bypasses the SQL Guard (writes, reading server files, internet access).
- Prompt injection through the contents of an uploaded file.
- Uploaded files that allow reading or writing outside the company's folder.
- Secrets exposed in code, logs or API responses, including the key of the external AI.
- Personal data sent to an external AI, or data sent without the user having turned it on.

### Supported versions

The project is in early development. Only the main branch receives security fixes.
