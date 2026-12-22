# Protección de datos: ficha técnica y procedimientos

> **Es una guía de trabajo, no asesoría legal.** Está basada en la Ley 81 de 2019 de Panamá (leída completa) y en la guía de la ANTAI para el sector privado. El Decreto Ejecutivo 285 de 2021, que la reglamenta, **no se leyó completo**. Antes de cobrar por el servicio, pide a un abogado que revise este documento y la hoja de autorización que firma cada tienda.

## Quién es quién

| Papel en la ley | Quién es aquí | Qué le toca |
| --- | --- | --- |
| **Titular** | La persona cuyos datos aparecen en un archivo: un cliente o un empleado de la tienda | Puede pedir ver, corregir, borrar, oponerse o llevarse sus datos |
| **Responsable** | La tienda | Decide para qué se usan los datos y tiene el permiso para usarlos |
| **Custodio** | Quien opera DataGuía | Guarda y procesa por encargo de la tienda, con un contrato escrito (arts. 10 y 14) |

## Qué exige la ley y cómo se cumple

| Qué pide la ley | Cómo se cumple | Estado |
| --- | --- | --- |
| Permiso o base legal que se pueda demostrar (art. 6) | Hoja de autorización firmada con cada tienda | Borrador listo; **falta el abogado** |
| Aviso de privacidad accesible y en lenguaje sencillo (art. 27) | Pantalla «Protección de datos», también antes de iniciar sesión y en la vista del cliente | Hecho; **falta poner tu nombre y contacto** en `.env` |
| Usar solo lo necesario y para lo acordado | La app avisa si un archivo trae columnas con datos de personas. Al subirlo, «No guardar columnas de personas» (marcada al empezar) las quita antes de guardar nada ([ADR 0014](decisions/0014-no-guardar-datos-de-personas.md)) | Hecho |
| Mostrar los datos en 10 días hábiles y corregirlos en 5, gratis (arts. 16 y 17) | Procedimiento de abajo | Manual |
| No decidir solo con máquinas (art. 19) | Ningún cambio se aplica sin que una persona lo apruebe | Hecho |
| Confidencialidad, también al terminar (art. 9) | Cláusulas 3 y 9 de la hoja | Borrador |
| Registro de bases de datos transferidas a terceros (art. 31) | Registro de abajo y la bitácora de cada empresa | **Lo llenas tú** |
| Medidas de seguridad | Tabla de abajo | Hecho, con los límites anotados |
| Transferencia fuera de Panamá (art. 33) | Solo si contratas un servidor en otro país: cláusula 4 de la hoja | Aplica al contratar el servidor |

Las multas van de B/. 1,000 a B/. 10,000 (art. 36).

## Ficha técnica

- **Qué se guarda:** archivo original, tablas limpias, modelo de números, decisiones, perfil del informe y bitácora.
- **Dónde:** una carpeta y una base DuckDB por empresa, más la base de metadatos. Los tests comprueban que ninguna ruta devuelve datos de otra empresa.
- **Inteligencia artificial:** con Ollama, en el mismo equipo. En el chat, el modelo recibe la pregunta, nunca los datos. Para explicar una tabla recibe 20 filas como máximo. Con una IA externa, en esas filas se ocultan siempre las columnas personales.
- **Cuánto tiempo:** mientras dure el servicio. Los respaldos diarios se borran a los 14 días (`DATAGUIA_BACKUP__KEEP_DAYS`).

| Medida | Estado |
| --- | --- |
| Contraseña guardada solo como huella (scrypt), sesión que vence, bloqueo tras 5 intentos | Hecho, en el servidor |
| Conexión cifrada (HTTPS) y API sin salida a internet | Hecho, en el servidor |
| Toda consulta pasa por el Guardián SQL | Hecho |
| Bitácora con fecha, usuario y acción | Hecho |
| Disco cifrado | **No lo hace la app.** Enciende BitLocker o el cifrado de dispositivo en Windows, y pídelo al contratar el servidor |
| Copia fuera del equipo | **Manual.** Descárgala y guárdala en un lugar protegido |

## Registro de tratamientos

Copia una fila por tienda en una hoja privada. **No la subas a este repositorio, que es público.**

| Tienda | Responsable y contacto | Datos personales que guardas | Para qué | Dónde | Hoja firmada el | Terminó el | Borrado el |
| --- | --- | --- | --- | --- | --- | --- | --- |
| *Ejemplo* | *Nombre, teléfono* | *Nombre de clientes con crédito* | *Informe de ventas* | *Mi computadora* | *dd/mm/aaaa* | | |

## Si una persona pide algo sobre sus datos

1. Anota la fecha, quién lo pide y qué pide. Comprueba que es esa persona.
2. Avisa a la tienda: es la responsable y responde ella, con tu ayuda.
3. **Ver sus datos:** descarga el respaldo y busca su nombre, teléfono y cédula en los archivos. Responde en **10 días hábiles** como máximo.
4. **Corregir:** la tienda corrige su archivo y lo vuelve a subir. Máximo **5 días hábiles**.
5. **Borrar:** hoy la app solo borra la empresa completa. Quita a la persona del Excel, borra la empresa en «Tus datos» y sube el archivo corregido. Borra también los respaldos viejos.
6. Guarda la prueba de que respondiste. Es gratis para la persona.

## Si hubo un acceso no autorizado o se perdieron datos

1. **Corta el problema:** apaga el servidor o cambia la contraseña. No borres la bitácora.
2. **Avisa a la tienda de inmediato**, con lo que sabes hasta ese momento.
3. **Anota** qué pasó, cuándo, qué datos y cuántas personas, y qué hiciste.
4. **Aviso a la ANTAI y a las personas:** las fuentes consultadas no coinciden en el plazo. Una dice 72 horas para ambos; otra dice que a la ANTAI es de inmediato. Trabaja con el más corto y **confírmalo con el abogado**.

## Cuando una tienda se va

1. Descarga su respaldo y entrégaselo.
2. Borra la empresa en «Tus datos» → «Borrar todos los datos de esta empresa».
3. Borra tus copias. Las diarias del servidor desaparecen solas a los 14 días.
4. Confirma el borrado por escrito y anótalo en el registro.

## Fuentes

- [Ley 81 de 2019](https://www.superbancos.gob.pa/documentos/sac/leyes/ley_2019_645_3008.pdf)
- [ANTAI, guía para el sector privado](https://www.antai.gob.pa/wp-content/uploads/2024/01/GUIA-SECTOR-PRIVADO-1.pdf)
- Plazos de aviso, fuentes secundarias: [DLA Piper](https://www.dlapiperdataprotection.com/index.html?t=law&c=PA) y [Recording Law](https://www.recordinglaw.com/es/world-laws/world-data-privacy-laws/panama-data-privacy-laws/)
