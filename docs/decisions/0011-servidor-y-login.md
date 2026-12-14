# 0011 — Un servidor propio con login para el operador

- **Estado:** aceptada
- **Fecha:** 2026-12-13
- **Decidió:** Imanol («Sí, apruébalo», 2026-12-14). Es un cambio de seguridad

## Contexto

Hoy DataGuía corre en la computadora de Imanol, sin login: toda acción queda en la bitácora como `local` (`LOCAL_USER` en `src/dataguia/api/deps.py`). Para los primeros clientes del piloto hace falta que la app viva en un servidor barato, encendido siempre, y que **solo Imanol** pueda entrar. Los clientes todavía no entran: reciben sus informes.

La demo pública (`docs/DEMO.md`) sigue igual: sin login, empresas temporales, sin IA.

## 1. Login del operador

| Decisión | Por qué |
| --- | --- |
| **Una sola cuenta**, definida en `.env`: `DATAGUIA_AUTH__USERNAME` y `DATAGUIA_AUTH__PASSWORD_HASH` | No hace falta una tabla de usuarios ni una pantalla para crear cuentas mientras el único usuario es Imanol |
| **La contraseña nunca se guarda**, solo su huella con **scrypt** (`hashlib.scrypt` de Python, N=2¹⁵, r=8, p=3, uno de los mínimos de OWASP, sal al azar de 16 bytes). Se genera con `uv run python -m dataguia.auth` | scrypt es un hash lento y resistente a tarjetas gráficas, recomendado por OWASP. Viene con Python: **no agrega dependencias** |
| **Se exige una contraseña de 12 caracteres o más** al generar la huella | Una contraseña corta se adivina aunque el hash sea fuerte |
| **La comparación es de tiempo constante** (`hmac.compare_digest`) | Que el tiempo de respuesta no revele cuánto se acertó |
| **Sesión:** al entrar, la API devuelve una ficha al azar (`secrets.token_urlsafe(32)`) que **vence a las 8 horas** (`DATAGUIA_AUTH__SESSION_HOURS`). La API guarda solo la huella SHA-256 de la ficha, en memoria. Salir la borra | Una ficha robada sirve poco tiempo. Guardar en memoria es lo más simple: si el servidor se reinicia, hay que entrar otra vez, y eso es aceptable con un solo usuario |
| **Límite de intentos:** 5 contraseñas malas en 15 minutos bloquean el login 15 minutos (configurable) | Frena a quien prueba contraseñas. Contra: alguien podría bloquear a Imanol 15 minutos; con un solo usuario y la API escondida detrás de la página, el riesgo es bajo |
| **La API rechaza todo pedido sin sesión válida (401)**, salvo `/health`, `/auth/login` y la documentación | Ninguna ruta de empresas queda abierta por olvido: la regla se aplica a toda la app, no ruta por ruta |
| **Modo demo:** no pide login | Así funciona hoy y sus límites (empresas temporales, sin IA) ya la protegen |
| **La bitácora guarda el usuario real**: las rutas reciben el usuario de la sesión en vez de `LOCAL_USER` | Regla 6: cada acción con fecha y quién la hizo. Sin login (en tu computadora) sigue siendo `local` |
| **La página (Streamlit) pide usuario y contraseña** antes de mostrar nada y manda la ficha en cada llamada (`Authorization: Bearer`). Recargar la página pide entrar de nuevo | Streamlit no guarda cookies propias de forma segura; la ficha vive en la sesión del navegador abierta |
| **En producción el login es obligatorio**: con `DATAGUIA_ENV=production`, sin demo y sin huella, la app no arranca | Imposible subir un servidor abierto por error |
| **Sin login (por defecto en tu computadora)** todo sigue como hoy | No rompe tu forma de trabajar ni las pruebas |

## 2. Despliegue

Un archivo nuevo, `deploy/servidor/compose.yml`, con tres piezas:

| Pieza | Qué hace |
| --- | --- |
| **Caddy** (imagen oficial `caddy:2`) | Recibe en los puertos 80 y 443 y pide solo el certificado HTTPS a Let's Encrypt (gratis, se renueva solo). Solo publica la página |
| **ui** (la imagen de siempre) | La página. No tiene puertos abiertos al mundo: solo Caddy la ve |
| **api** (la imagen de siempre) | Solo visible dentro de la red interna de Docker. Nadie de afuera puede llamarla aunque quiera |
| **ollama** (opcional, `--profile ia`) | El mismo Ollama de tu computadora, en la red interna. Sin el perfil, la IA queda apagada (`DATAGUIA_LLM__PROVIDER=none`) |

**Respaldos diarios:** la API, en producción, arma cada noche el zip de respaldo de cada empresa (el mismo de «Tus datos → Respaldo», que ya sabe restaurarse) en `/app/backups/AAAA-MM-DD/`, y borra los de más de 14 días (`DATAGUIA_BACKUP__DIR`, `DATAGUIA_BACKUP__KEEP_DAYS`). La carpeta es una carpeta del servidor (`./respaldos`), fácil de copiar a tu computadora con un comando. Se usa el código de respaldo que ya existe y está probado, en vez de copiar los archivos de DuckDB mientras la API los usa (podrían quedar a medias).

Lo que **no** cubre: una copia fuera del servidor. `DESPLIEGUE.md` explica cómo bajarla a tu computadora cada semana; un servicio de almacenamiento externo cuesta dinero y queda para después.

## 3. Costos

| Servidor | RAM / CPU / disco | Precio al mes | ¿Alcanza? |
| --- | --- | --- | --- |
| Hetzner **CX23** (Alemania/Finlandia) | 4 GB / 2 vCPU / 40 GB | ≈ €5.99 con IPv4 (≈ US$7) | **Sí, sin IA.** Recomendado para empezar |
| Hetzner **CX33** | 8 GB / 4 vCPU / 80 GB | ≈ €8.49 + €0.50 IPv4 (≈ US$10) | Sí, **con IA local** (qwen2.5:7b necesita ~5 GB). Lenta: la IA en CPU tarda minutos |
| DigitalOcean Basic 4 GB (tiene Nueva York y Toronto, más cerca de Panamá) | 4 GB / 2 vCPU / 80 GB | US$24 | Sí, sin IA. Más caro |

Dominio: opcional. Sin dominio se puede usar uno gratuito tipo `sslip.io` (tu IP como nombre) y Caddy saca el certificado igual. Un dominio `.com` cuesta ≈ US$10–15 al año.

**Recomendación:** Hetzner CX23 sin IA (≈ US$7/mes). Con 3 clientes a B/. 40, el servidor es menos del 6 % del ingreso. La latencia desde Panamá a Europa (~120 ms) no se nota en una página de informes.

Los precios cambiaron dos veces en 2026; antes de contratar, revisa la página oficial.

Fuentes (consultadas el 2026-12-13):
- Hetzner, ajuste de precios: <https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/>
- Hetzner, planes CX: <https://www.hetzner.com/cloud/cost-optimized>
- TrackVPS, precios Hetzner 2026 con IPv4: <https://trackvps.com/hetzner-cloud-pricing>
- Bitdoze, CX33 antes y después de junio 2026: <https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/>
- DigitalOcean, precios de Droplets: <https://www.digitalocean.com/pricing/droplets>
- OWASP, almacenamiento de contraseñas: <https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html>

## 4. Datos personales (Ley 81 de 2019)

Los archivos de un minisúper pueden traer nombres, cédulas o teléfonos de clientes. La tienda es la **responsable del tratamiento** e Imanol actúa como **custodio**: procesa los datos por cuenta de ella. Se agrega `docs/negocio/consentimiento-piloto.md`: una hoja que la tienda firma, con qué datos se procesan, para qué, dónde se guardan (un servidor en Europa es una transferencia fuera de Panamá, que la tienda autoriza), cuánto tiempo, quién los ve y cómo pedir que se borren. Pide a la tienda quitar las columnas con datos de personas antes de enviar. No es asesoría legal: conviene que un abogado la revise antes de firmar.

## Lo que no se hace ahora

- **Cuentas para los clientes** y permisos por empresa (fase 6).
- **Sesiones que sobreviven a un reinicio** o a varios procesos: con un solo proceso y un solo usuario no hace falta.
- **Doble factor (2FA):** recomendable más adelante; por ahora contraseña larga + límite de intentos + HTTPS.
- **Copia de respaldo fuera del servidor** automática.

## Archivos que se tocan

- `src/dataguia/auth.py` (nuevo): hash, sesiones, límite de intentos, comando para generar la huella.
- `src/dataguia/settings.py`, `.env.example`: `AuthConfig`, `BackupConfig` y la validación de producción.
- `src/dataguia/api/deps.py`, `main.py` y las rutas que usan `LOCAL_USER`: el usuario sale de la sesión. Rutas `/auth/login` y `/auth/logout`.
- `src/dataguia/storage/nightly.py` (nuevo): respaldo diario. La API revisa cada hora si ya existe el del día (en la zona horaria del negocio) y, si falta, lo arma.
- `src/dataguia/api/client.py`, `ui/app.py`, `locales/*.json`: pantalla de entrada.
- `deploy/servidor/` (nuevo): `compose.yml`, `Caddyfile`, `.env.example`.
- `docs/DESPLIEGUE.md`, `docs/negocio/consentimiento-piloto.md`.
- Pruebas: hash y verificación, vencimiento, bloqueo, 401 sin sesión, salud y demo abiertas, bitácora con el usuario real, respaldo diario y su limpieza.
