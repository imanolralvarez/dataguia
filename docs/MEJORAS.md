# Mejoras para vender DataGuía como servicio

Escrito el 2026-12-10, sobre `main` en `382ad25`. Junta la investigación de diciembre y una revisión del código: cada «ya existe» se comprobó en el código, no en los documentos.

## Dónde está hoy (comprobado)

- Fases 1 y 2 hechas. Flujo de 3 pantallas (Sube → Revisa → Tus números), informe HTML para el cliente, reporte en Excel, respaldar y restaurar, demo pública y kit del piloto.
- **Ya existe y no hay que volver a hacer:**
  - Reglas guardadas: «Recordar para archivos parecidos» guarda la decisión, y en un archivo con columnas parecidas se aplica sola como respuesta por defecto (`modeling/cleaning.py`, `Rule`). Se ven y se borran en «Reglas».
  - El informe ya tiene el nombre del negocio, «Lo que hay que hacer», la comparación con el mes anterior (o por ritmo si el mes no terminó) y CSS de impresión (`bi/brief.py`).
  - Tema propio (azul petróleo `#0B6E79`), logo SVG, bienvenida con «Probar con datos de ejemplo» y capturas del README (`docs/decisions/0007-producto-y-diseno.md`).
- **No existe todavía:**
  - `schema_drift/` y `analytics/` están vacíos.
  - **Los meses no se juntan:** el modelo oro usa solo la tabla limpia **más reciente** de cada tipo (`GoldService._choose_tables`). Si un cliente sube febrero, enero desaparece de «Tus números». Es la falla más grande para un servicio mensual.
  - La empresa se elige escribiendo su nombre en la barra lateral: no hay lista de clientes.
  - Faltan cuentas, migraciones, observabilidad y archivos reales (`docs/EVALUACION.md`).

## Lo que encontré investigando (2026-12)

- **Competencia:** Julius AI cobra 20 USD al mes (Plus) y 450 USD (Business); es genérico, en inglés y sin aprobación. Sourcetable y Decide AI son hojas de cálculo con IA. De código abierto casi no hay nada (BizAnalyst AI, pequeño). El hueco de DataGuía: español, Panamá, datos sucios de pyme, nada cambia sin aprobación y un informe que entiende el dueño.
- **Panamá:** desde el 1-ene-2026 (Resolución 201-6299) más pymes facturan con un PAC o con el facturador de la DGI. Sus exportaciones (Alegra, Odoo con el módulo de Panamá) son fuentes obvias, pero su formato no está confirmado: hacen falta archivos reales.
- **Cuentas:** Streamlit trae `st.login` y `st.user` con OIDC (Google, Microsoft, Auth0). El inicio multiempresa de Microsoft tiene fallas conocidas. Decisión del usuario.
- **Texto a SQL:** Vanna (código abierto) se archivó en marzo de 2026. WrenAI sigue activo con una «capa semántica» (definir métricas antes del SQL). DataGuía ya tiene métricas en oro: serán su capa semántica en la fase 4, siempre por el Guardián SQL.
- **Pronósticos:** con poca historia, una línea base (mismo mes del año anterior o promedio móvil) suele ganar o empatar a statsforecast o Prophet. Empezar sin dependencias, con línea base y backtest.
- **Ideas de otros proyectos (solo referencia, sin copiar código):** OpenRefine (agrupar valores parecidos con aprobación), Great Expectations y Soda (pruebas legibles), Evidence.dev (informes bonitos), Metabase (tablero de varios clientes), Power Query (pasos que se deshacen).

## Propuestas, por impacto en vender

| # | Qué | Por qué | Tamaño real | Qué necesita del usuario |
| --- | --- | --- | --- | --- |
| 1 | **Mes a mes (fase 3):** que los meses se junten en el modelo, que se avise si cambió el formato de un archivo y que las reglas guardadas se vean aplicadas | Es el corazón del servicio mensual. Hoy subir febrero borra enero de los números | Grande | Aprobar el plan |
| 2 | **Informe mensual premium:** logo del cliente, tabla «este mes contra el anterior» con todos los números y botón «Imprimir o guardar en PDF» | El cliente paga por esto. Ya está la base: falta lo que lo hace ver de agencia | **Chico** (antes mediano: la mitad ya existe) | Aprobar el diseño. Logo de ejemplo |
| 3 | **Panel del operador:** todas las empresas en una lista, con el último archivo, preguntas pendientes, si el informe está listo y respaldo | Quien vende el servicio maneja 5 a 20 clientes | Mediano | Decidir si se muestra la lista (ver abajo) |
| 4 | **Imagen atractiva:** propuesta de valor en el inicio, estados vacíos que invitan a actuar y capturas nuevas para el README y LinkedIn | La demo es la vitrina | **Chico** (antes mediano: tema y logo ya existen) | Elegir entre 2 o 3 opciones de inicio |
| 5 | Página de venta estática (GitHub Pages) | Hoy no hay a dónde mandar a un cliente | Chico | Precio, contacto y dominio |
| 6 | Pronóstico simple y clasificación ABC (fase 5) | Lo que hoy «no hace» según `VENDER.md` | Mediano | Nada si no hay dependencias |
| 7 | Preguntas en español (fase 4) | Lo que más llama la atención en una demo | Grande | Clave de IA para probar |
| 8 | Plantillas para exportaciones de Panamá (Alegra, Odoo) | Menos preguntas el primer mes | Chico por plantilla | Archivos reales |
| 9 | Cuentas (fase 6) con `st.login` y migraciones | Bloquea que el cliente entre solo a la nube | Grande | Proveedor, Alembic, cuándo |

### Por qué el orden 1 → 2 → 3 → 4 se mantiene

- El 1 va primero porque sin juntar meses el 2 no tiene historia que comparar y el servicio mensual no funciona.
- El 2 y el 4 se achicaron: buena parte ya está hecha.
- El 3 toca seguridad: una lista de empresas hoy la vería cualquiera que abra la app (aún no hay cuentas). Ya hoy se puede abrir cualquier empresa escribiendo su nombre, así que la lista no expone algo nuevo en una computadora propia, pero **en la demo pública debe quedar apagada** y la decisión es del usuario.

## Decisiones que le tocan al usuario

| Decisión | Recomendación |
| --- | --- |
| Panel con la lista de empresas (paso 3) | Sí, solo fuera de la demo, con un ajuste `DATAGUIA_OPERATOR_PANEL` |
| Logo del cliente en el informe | Subirlo como imagen en «Tus datos»; guardado dentro de la empresa |
| Dependencias (statsforecast, Alembic, Sentry, PDF) | Ninguna por ahora |
| Cuentas (fase 6) | Después del piloto con negocios reales |
| Precio, contacto y dominio | Del piloto (`docs/PILOTO.md`) |
