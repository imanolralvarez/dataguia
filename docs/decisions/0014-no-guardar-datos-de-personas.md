# 0014 — No guardar las columnas de personas al subir un archivo

- **Estado:** aceptada. Imanol aprobó el cambio a la regla 5 de `CLAUDE.md` el 2026-12-22
- **Fecha:** 2026-12-22
- **Decidió:** la revisión de seguridad de la empresa de datos pidió poder quitar los datos de personas antes de recibir archivos de clientes reales. El cómo lo decidió Claude

## Qué fallaba

La app avisaba qué columnas parecían de personas, pero las guardaba igual: en el archivo original, en la capa bronce y en cada respaldo. La única salida era pedir otro archivo o borrar la empresa entera.

## Qué se hizo

- Al subir un archivo, y en «Cerrar mes», hay una casilla **«No guardar columnas de personas»**. Viene marcada para cada archivo y cada cliente.
- Con la casilla marcada, esas columnas se quitan **antes de guardar nada**. Si se quitó alguna, el archivo que se conserva es un Excel con las demás columnas (una hoja por tabla), no el que llegó. La tabla se llama igual que siempre, así el archivo del mes siguiente se reconoce.
- La pantalla siguiente dice qué columnas se quitaron, y la bitácora lo anota, solo con sus nombres (`people_left_out`).
- Si no queda ninguna columna, el archivo no se guarda y la app lo dice.

## Qué cuenta como columna de personas

- **Por el nombre:** cliente, cajero o vendedor, teléfono, cédula o RUC, correo y dirección (los conceptos de `dictionaries/concepts.json`).
- **Por el contenido**, solo si el nombre no dice qué es: correos, cédulas, teléfonos o números de tarjeta.
- **«Nombre» o «Name» solos se quedan.** En la exportación de artículos de Loyverse, «Name» es el nombre del producto, y su código de barras parece un número de tarjeta. Quitarlos borraría el catálogo. Por eso, si el nombre de la columna es conocido, decide el nombre.

El aviso de «Revisa» y la pantalla «Protección de datos» siguen usando la regla amplia de `llm/masking.py`, que también marca «Nombre». Avisar de más está bien; borrar de más no.

## Por qué cambia la regla 5

La regla dice «El archivo original (capa bronce) nunca se modifica». Con la casilla marcada, lo guardado ya no es el archivo tal como llegó, sino el archivo sin esas columnas. Lo que sigue igual: lo guardado nunca cambia después, y quitar columnas es una decisión que la persona ve y puede desmarcar antes de subir.

La regla 5 de `CLAUDE.md` queda así: «El archivo original (capa bronce) nunca se modifica después de guardarlo. La única excepción es no guardar las columnas de personas, si el usuario lo elige al subir el archivo».

## Lo que se descartó

- **Rechazar el archivo y pedir uno limpio.** No toca la regla 5, pero cada mes habría que abrir el Excel del cliente y borrar columnas a mano.
- **Guardar el original y quitar las columnas solo en plata y oro.** El dato seguiría en el disco y en los respaldos.
- **Cambiar los nombres por códigos (C001).** Sirve para contar clientes sin saber quiénes son, pero hace falta guardar la tabla de códigos en algún lado. Queda para cuando un informe lo pida.

## Contras

- **No revisa lo escrito dentro de una nota.** Una columna de observaciones con «fiado a la señora Ana, 6123-4567» se guarda igual. La ayuda de la casilla lo avisa: esa columna se borra del archivo antes de subirlo.
- Con la casilla marcada no hay «Ventas por vendedor» ni datos por cliente. Para tenerlos, se desmarca y se anota en la hoja que firma el negocio.
- Si un mes se sube con la casilla y otro sin ella, cambian las columnas entre meses y «Revisa» lo va a preguntar.
