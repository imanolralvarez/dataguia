# Rentabilidad del modelo «servicio con la app»

Tú usas DataGuía con los archivos del cliente y le entregas cada mes su informe de una página, el reporte en Excel y una llamada corta. El cliente no instala nada. Así está descrito en [VENDER.md](../VENDER.md).

> Todo esto son **supuestos**, no datos. Están escritos para que los cambies cuando tengas respuestas reales de los pilotos. No es asesoría fiscal: el porcentaje de impuestos y seguro social hay que confirmarlo con un contador.

## 1. Supuestos

### Precios (B/. al mes por cliente)

| Plan | Para quién | Qué incluye | Precio |
| --- | --- | --- | --- |
| **Básico** | Abarrotería con factura electrónica | Informe de una página cada mes y lista de errores de sus archivos | B/. 40 |
| **Estándar** | Minisúper de 1 caja | Lo anterior, más reporte en Excel, inventario («qué reponer», dinero quieto) y llamada de 20 minutos | B/. 65 |
| **Minisúper plus** | 2 a 3 cajas o sucursales | Lo anterior, por sucursal, e informe cada 15 días | B/. 100 |
| **Puesta en marcha** (una vez) | Todos | Conocer sus archivos, primera limpieza, reglas para los meses siguientes, primer informe | B/. 75 a 150 |

**Precio promedio que uso: B/. 55 al mes.** Sale de una mezcla de 60 % básico, 30 % estándar y 10 % plus (24 + 19.50 + 10 = B/. 53.50, redondeado).

Referencias para ver si es razonable (detalle en [mercado.md](mercado.md)): un POS con inventario avanzado cuesta USD 25 por tienda al mes y paquetes retail en Centroamérica de USD 74.50 a 145.50; un freelancer de Power BI cobra USD 20 a 100 por hora; una tienda promedio vende unos B/. 5,800 al mes, así que B/. 40 es menos del 1 % de su venta.

### Horas por cliente

| Tarea | Primer mes | Cada mes después |
| --- | --- | --- |
| Pedir y recibir archivos | 0.5 h | 0.25 h |
| Subir, revisar y aplicar (las reglas recordadas se aplican solas desde el segundo mes) | 2 a 3 h | 0.5 a 0.75 h |
| Revisar el informe y escribir las 3 líneas de «lo más importante» | 0.5 h | 0.25 h |
| Llamada o visita para explicarlo | 1 h | 0.5 h |
| Respaldo y orden | 0.25 h | 0.25 h |
| **Total** | **4 a 5 h** | **≈ 2 h** |

Además, horas que no se cobran a nadie (vender, cobrar, contabilidad, mejorar la app): **8 h al mes con 5 clientes, 12 h con 20 y 20 h con 50.**

### Costos

| Costo | B/. al mes | Nota |
| --- | --- | --- |
| Dominio `.com` | ≈ 1.25 | ≈ B/. 15 al año |
| Correo con tu dominio | ≈ 7 | Hay opciones gratis con límites |
| Servidor | 0 a 6 | El servicio corre en tu computadora y no necesita servidor. Solo si quieres una demo propia en un VPS pequeño (≈ €4 a 6 en Hetzner, [Better Stack](https://betterstack.com/community/guides/web-servers/hetzner-cloud-review/)). La demo pública de Streamlit es gratis |
| Respaldo en la nube, cifrado | ≈ 10 | Los respaldos `.zip` de cada cliente, nunca sin cifrar |
| Computadora (16 GB de RAM para la IA local con Ollama) | ≈ 25 | B/. 900 repartidos en 36 meses |
| Internet y teléfono (la parte del negocio) | ≈ 20 | |
| **Fijos con 5 clientes** | **≈ 70** | |
| Fijos con 20 clientes | ≈ 90 | Más respaldo, algo de publicidad |
| Fijos con 50 clientes | ≈ 150 | Contador, segunda máquina o disco de respaldo |
| **Variable por cliente** | **≈ 5** | Transporte para visitas, comisiones de cobro |
| **Impuestos y seguro social** | **15 % del ingreso** | Supuesto para reservar; confirmar con un contador |
| Una sola vez: acuerdo de datos revisado por un abogado | 150 a 300 | Antes del primer cliente que paga |

La IA local (Ollama) no cuesta por consulta. Si un día usaras la IA externa, cada consulta tendría costo; aquí no lo incluyo porque decidiste usar solo la local.

**Valor de tu hora:** B/. 15. Es un supuesto para saber si el negocio te paga bien o solo te da trabajo. Cámbialo por lo que ganarías en un empleo o haciendo otra cosa.

## 2. Punto de equilibrio

Con B/. 55 de precio promedio, cada cliente deja **B/. 41.75 al mes** después de impuestos (15 %) y costos variables (B/. 5).

| Pregunta | Respuesta |
| --- | --- |
| ¿Cuántos clientes pagan los gastos de caja (B/. 70)? | **2 clientes.** 70 ÷ 41.75 = 1.7 |
| ¿Cuántos para que además tu tiempo valga B/. 15 la hora? | **17 clientes.** Cada cliente deja B/. 11.75 después de pagar sus 2 horas. Hay que cubrir B/. 70 de gastos más 8 horas de administración (B/. 120). 190 ÷ 11.75 = 16.2 |
| ¿Cuántos para B/. 1,000 libres al mes? | **27 clientes** (unas 66 horas al mes) |

**Lo que dice esto:** el negocio no pierde plata casi nunca, porque casi no tiene costos. El riesgo es otro: **trabajar mucho por poco.** La ganancia es, sobre todo, tu tiempo pagado.

## 3. Escenarios

Precio promedio B/. 55, 2 horas por cliente al mes, sin contar las puestas en marcha.

| | 5 clientes | 20 clientes | 50 clientes |
| --- | --- | --- | --- |
| Ingreso mensual | B/. 275 | B/. 1,100 | B/. 2,750 |
| Impuestos y seguro (15 %) | −41 | −165 | −413 |
| Variables (B/. 5 por cliente) | −25 | −100 | −250 |
| Fijos | −70 | −90 | −150 |
| **Te queda al mes** | **B/. 139** | **B/. 745** | **B/. 1,938** |
| Horas al mes (clientes + administración) | 18 h | 52 h | 120 h |
| **Te queda por hora** | **B/. 7.70** | **B/. 14.30** | **B/. 16.15** |
| Qué es en la práctica | Un ingreso extra y, sobre todo, aprendizaje y casos | Un medio tiempo bien pagado | Casi un trabajo completo para una persona |

**Si bajas a 1.25 horas por cliente** (reglas recordadas, archivos que llegan iguales cada mes): con 20 clientes te quedan B/. 20 por hora (37 h al mes) y con 50, B/. 23.50 por hora (82 h al mes).

**Las puestas en marcha suman aparte:** a B/. 100 por 4 a 5 horas, son unos B/. 20 a 25 por hora. Con 50 clientes no se llega de un día para otro: si consigues 4 nuevos al mes, son B/. 400 extra ese mes.

## 4. Qué palanca importa más

Cuánto te queda por cliente cada mes después de pagar tus horas a B/. 15, y cuántos clientes necesitas para cubrir gastos y administración (B/. 190):

| Precio | Horas por cliente | Te deja por cliente | Clientes para el equilibrio |
| --- | --- | --- | --- |
| B/. 40 | 3 h | −B/. 16 | Nunca |
| B/. 40 | 2 h | −B/. 1 | Nunca |
| B/. 55 | 2 h | B/. 11.75 | 17 |
| B/. 75 | 2 h | B/. 28.75 | 7 |
| B/. 75 | 1.5 h | B/. 36.25 | 6 |
| B/. 100 | 2 h | B/. 50 | 4 |

Conclusiones:

1. **Un cliente de B/. 40 que te toma 3 horas te cuesta dinero.** El plan básico solo funciona si el archivo llega limpio y el informe sale casi solo.
2. **Los minisúper (B/. 65 a 100) son los que hacen rentable el negocio.** Las abarroterías pequeñas suman volumen y casos, no ganancia.
3. **Bajar las horas por cliente vale tanto como subir el precio.** Pide siempre el mismo formato de archivo y usa «Recordar para archivos parecidos».
4. **Una persona sola tiene techo:** unas 120 horas al mes de trabajo con clientes son unos 50 a 60 clientes. Para pasar de ahí haría falta que el cliente use la app por su cuenta (con cuentas y contraseñas, que hoy no existen) o contratar a alguien.

## 5. Lo que hay que medir en los pilotos para corregir esta hoja

- Horas reales por cliente en el primer mes y en el segundo.
- Cuánto dijo cada dueño que pagaría.
- Qué tan seguido llega el archivo en el mismo formato.
- Cuántos clientes siguen después del tercer mes (si se va 1 de cada 5 al mes, hay que conseguir muchos más para crecer).
