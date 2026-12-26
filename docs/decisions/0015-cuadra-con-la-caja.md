# 0015 · ¿Cuadra con la caja?

**Fecha:** 2026-12-26

## Problema

La app comprueba que no pierde filas ni cambia totales entre el archivo y el informe. Lo que no puede saber es lo que **nunca llegó en el archivo**: una caja que no se exportó, tres días que faltan en medio del mes o un reporte bajado antes del cierre. El informe sale limpio y completo, con un número equivocado, y el primero en notarlo es el dueño.

Quien presta el servicio cobra por un informe que cuadra. Hacía falta un número de afuera contra el cual comprobarlo.

## Decisión

1. **Un número por mes, escrito por una persona:** la venta neta que dice la caja o el sistema del negocio, sin ITBMS y con las devoluciones restadas. Se escribe al «Cerrar mes» (opcional) o en «Tus números», y se compara con la venta neta de ese mes en el informe (`modeling/control.py`).
2. **Cuadra si la diferencia es de 1.00 o menos** en el mes. Es el redondeo del ITBMS por línea; más que eso es una venta que falta o sobra.
3. **Si no cuadra, la app dice dónde buscar primero**, con reglas fijas y sin IA, en este orden:
   - la diferencia es lo que se devolvió: la caja no resta las devoluciones;
   - la caja dice justo un 7 % más: su número incluye el ITBMS;
   - el informe dice justo un 7 % más: los totales del archivo incluyen el ITBMS;
   - al informe le falta y hay días sin ventas: el archivo no trae todo el mes;
   - si no, falta venta (otra caja, filas quitadas) o sobra (facturas anuladas, ventas repetidas).
4. **Días sin ventas:** entre la primera y la última venta se marcan los días en que la tienda suele vender y no hay nada. Cada día de la semana se juzga aparte, así una tienda que descansa los domingos no recibe avisos. Se ven aunque nadie haya escrito el número de la caja.
5. **Estado nuevo `mismatch`** en «Clientes» («No cuadra con la caja»). Ese informe no entra en la descarga de todos, igual que un mes cortado. Se puede bajar al abrir el cliente.
6. **El informe lo dice:** «Cuadra con tu caja», con los dos números, o la diferencia sin esconderla. Si nadie comparó, no dice nada. El Excel trae el número del informe, el de la caja y la diferencia de ese mes, para el contador.

## Dónde se guarda

En la bitácora (`control_total_noted`, con el mes y el número): vale el último que se escribió, y uno vacío lo quita. No hizo falta una tabla nueva, y el respaldo, la restauración y el borrado de la empresa ya la incluyen. La comparación no se guarda: se hace cada vez contra los números publicados, así que un archivo corregido se vuelve a comparar solo.

## Lo que se descartó

- **Obligar a comparar para cerrar el mes.** El dueño a veces tarda en contestar, y el informe sirve igual. La tarjeta dice «Falta comparar».
- **Comparar día por día.** Encuentra antes el error, pero le pide al dueño 30 números en vez de uno. Queda para cuando un cliente entregue el cierre diario de su caja.
- **Un margen en porcentaje.** El 1 % de B/. 40,000 son B/. 400: esconde un día entero de ventas de una tienda pequeña.

## Lo que queda

- **Dos errores que se cancelan no se ven:** si falta una venta de 50 y sobra otra de 50, el mes cuadra.
- **Solo se compara la venta neta**, no el inventario ni los gastos.
- Las reglas del 7 % solo aciertan si todo lo que se vendió paga esa tasa. Con productos exentos, la app dice que falta o sobra venta, sin nombrar el impuesto.
