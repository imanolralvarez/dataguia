# Poner DataGuía en un servidor

Esta guía es para quien nunca ha usado un servidor. Al terminar, DataGuía va a estar en una dirección `https://...` que puedes abrir desde cualquier computadora o celular, con candado y con tu usuario y contraseña. Tu computadora ya no tiene que quedar encendida.

Toma más o menos una hora la primera vez. El diseño y el porqué están en [decisions/0012-servidor-y-login.md](decisions/0012-servidor-y-login.md).

## Qué necesitas

- Una tarjeta para pagar el servidor: unos **US$7 al mes** (Hetzner CX23, sin IA).
- Tu computadora con Windows y PowerShell. Los comandos de esta guía se escriben ahí o, una vez conectado, en el servidor.
- Un dominio propio **no** es necesario: más abajo se usa uno gratuito.

Las palabras que vas a ver:

| Palabra | Qué es |
| --- | --- |
| **Servidor (VPS)** | Una computadora alquilada en un centro de datos, encendida siempre |
| **SSH** | La forma de escribir comandos en el servidor desde tu computadora |
| **Docker** | Un programa que arranca DataGuía en el servidor con todo lo que necesita, igual en todas partes |
| **Caddy** | La pieza que pone el candado (HTTPS) y recibe a los visitantes |

## 1. Crea tu llave SSH (en tu computadora)

Una llave SSH es como una llave de casa: el servidor solo deja entrar a quien la tiene. Es más segura que una contraseña.

En PowerShell:

```powershell
ssh-keygen -t ed25519
```

Aprieta Enter en todas las preguntas, o escribe una frase para protegerla. Después muestra la parte pública (esa sí se puede compartir):

```powershell
Get-Content $HOME\.ssh\id_ed25519.pub
```

Copia la línea completa, que empieza con `ssh-ed25519`.

## 2. Alquila el servidor

Esto lo haces tú en la página del proveedor. Hay que crear una cuenta y pagar.

1. Crea una cuenta en [hetzner.com/cloud](https://www.hetzner.com/cloud) y un proyecto nuevo.
2. **Add Server** con estos datos:
   - **Location:** cualquiera de Europa (Núremberg, Falkenstein o Helsinki). Desde Panamá la diferencia no se nota.
   - **Image:** Ubuntu 24.04.
   - **Type:** Shared vCPU → **CX23** (4 GB de RAM). Si quieres la IA local, elige **CX33** (8 GB).
   - **SSH keys:** pega la línea que copiaste en el paso 1.
   - **Firewalls:** crea uno que permita solo los puertos **22, 80 y 443** (TCP) y el **443 UDP**.
3. **Create & Buy now.** En un minuto te muestra la **IP** del servidor, por ejemplo `203.0.113.7`. Anótala.

Los precios cambiaron dos veces en 2026: revisa el precio en la pantalla antes de confirmar.

## 3. Entra al servidor

En PowerShell, con tu IP:

```powershell
ssh root@203.0.113.7
```

La primera vez pregunta si confías en el servidor: escribe `yes`. Si ves algo como `root@ubuntu:~#`, ya estás dentro. Lo que escribas desde ahora pasa en el servidor, no en tu computadora. Para salir, escribe `exit`.

## 4. Prepara el servidor

Copia estos comandos uno por uno. Cada uno puede tardar un poco.

Actualizar el sistema y dejar que se instalen solas las correcciones de seguridad:

```bash
apt update && apt upgrade -y && apt install -y unattended-upgrades git
```

Instalar Docker con el instalador oficial:

```bash
curl -fsSL https://get.docker.com | sh
```

Bajar DataGuía:

```bash
git clone https://github.com/imanolralvarez/dataguia.git /opt/dataguia
cd /opt/dataguia/deploy/servidor
```

## 5. Configura tu dirección y tu contraseña

Copia el archivo de ejemplo:

```bash
cp .env.example .env
```

**Tu contraseña.** Primero se arma la app (tarda unos minutos), después se genera la huella:

```bash
docker compose build
docker compose run --rm --no-deps api python -m dataguia.auth
```

Te pide la contraseña dos veces. No se ve mientras escribes, y es normal. Usa al menos 12 caracteres: una frase de cuatro palabras sirve. Al final imprime una línea que empieza con `DATAGUIA_AUTH__PASSWORD_HASH=scrypt:...`. Cópiala. **Guarda la contraseña en tu gestor de contraseñas:** la app no la guarda y no hay cómo recuperarla. Si la olvidas, generas otra huella.

Abre el archivo de configuración:

```bash
nano .env
```

Cambia dos líneas:

- `DATAGUIA_DOMAIN=` → tu IP seguida de `.sslip.io`, por ejemplo `DATAGUIA_DOMAIN=203.0.113.7.sslip.io`. [sslip.io](https://sslip.io) es un servicio gratuito que convierte tu IP en un nombre, y con eso alcanza para el candado. Si compras un dominio, pon el tuyo y apúntalo a la IP en tu proveedor de dominios (registro `A`).
- `DATAGUIA_AUTH__PASSWORD_HASH=` → pega la línea que copiaste.

Si quieres otro usuario en vez de `operador`, cambia también `DATAGUIA_AUTH__USERNAME`.

Para guardar: **Ctrl+O**, Enter y **Ctrl+X** para salir.

Por último, la carpeta de respaldos. La app no corre como administrador, así que esa carpeta tiene que ser suya:

```bash
mkdir -p respaldos && chown 10001:10001 respaldos
```

## 6. Enciéndelo

```bash
docker compose up -d --build
```

Revisa que las tres piezas digan `running` (o `healthy`):

```bash
docker compose ps
```

Abre `https://203.0.113.7.sslip.io` (con tu IP). La primera vez Caddy tarda hasta un minuto en conseguir el certificado. Deberías ver el candado y la pantalla **«Entra a DataGuía»**.

Ya está. Si el servidor se reinicia, DataGuía arranca sola.

## Uso diario

| Para | Comando (dentro de `/opt/dataguia/deploy/servidor`) |
| --- | --- |
| Ver si todo anda | `docker compose ps` |
| Ver los mensajes de la app | `docker compose logs --tail 100 api` |
| Reiniciar | `docker compose restart` |
| Actualizar a la última versión | `git pull && docker compose up -d --build` |
| Apagar | `docker compose down` (tus datos se quedan) |

Cada vez que entres al servidor, primero ve a la carpeta: `cd /opt/dataguia/deploy/servidor`.

**Sesión.** Tu sesión dura 8 horas. Después, o si recargas la página, la app pide entrar de nuevo. Con cinco contraseñas malas seguidas, la entrada se bloquea 15 minutos. En la bitácora de cada empresa aparece tu usuario en cada acción.

## Respaldos

Cada día la app guarda el respaldo completo de cada empresa en `respaldos/AAAA-MM-DD/empresa.zip`. Es el mismo zip de **«Tus datos → Respaldo»**. Se guardan 14 días y los más viejos se borran solos.

**Copia los respaldos a tu computadora cada semana.** Si el servidor se pierde, los respaldos que están ahí se pierden con él. En PowerShell, en tu computadora (no en el servidor), a una carpeta local fuera de OneDrive:

```powershell
New-Item -ItemType Directory -Force "C:\DataGuia\respaldos" | Out-Null
scp -r "root@203.0.113.7:/opt/dataguia/deploy/servidor/respaldos/*" "C:\DataGuia\respaldos\"
```

No los bajes a Documentos ni al Escritorio: en muchas computadoras esas carpetas se sincronizan con OneDrive, y los zips no tienen contraseña. Cífralos con 7-Zip (formato 7z, AES-256 y «Cifrar nombres de archivo») antes de pasarlos a una memoria USB, y borra de `C:\DataGuia\respaldos` los que ya cifraste.

**Restaurar una empresa:** abre la empresa (vacía) en la app, ve a **«Tus datos → Restaurar»** y sube su zip.

**Hetzner también ofrece copias de todo el servidor** (*Backups*, +20 % del precio). Es opcional: no reemplaza bajar los zips.

## IA local (opcional)

Solo si alquilaste el **CX33** (8 GB). En un servidor sin tarjeta gráfica, la IA tarda minutos en cada respuesta.

1. En `.env`, cambia `DATAGUIA_LLM__PROVIDER=ollama` y agrega `DATAGUIA_LLM__BASE_URL=http://127.0.0.1:11434`.
2. Enciende con la IA:

   ```bash
   docker compose --profile ia up -d --build
   ```

3. Baja el modelo una sola vez (unos 5 GB):

   ```bash
   docker compose exec ollama ollama pull qwen2.5:7b
   ```

Ollama comparte la red de la API: los datos no salen del servidor. Desde ahora, después de cada `restart` o actualización, usa siempre `docker compose --profile ia up -d`, para que Ollama vuelva a conectarse con la API.

## Si algo falla

| Lo que ves | Qué hacer |
| --- | --- |
| `docker compose up` dice `write your domain in .env` | Falta `DATAGUIA_DOMAIN` en `.env` |
| La API no arranca y en los mensajes dice `production needs DATAGUIA_AUTH__PASSWORD_HASH` | Falta la huella en `.env`. Es a propósito: el servidor no arranca abierto |
| El navegador dice que la conexión no es segura | Espera un minuto. Si sigue, revisa que el firewall deje pasar los puertos 80 y 443 y mira `docker compose logs caddy` |
| «El usuario o la contraseña no coinciden» | Revisa el usuario (`operador` si no lo cambiaste). Si olvidaste la contraseña, genera otra huella (paso 5) y ejecuta `docker compose up -d` |
| «Hubo demasiados intentos» | Espera 15 minutos. Si no fuiste tú, cambia la contraseña |
| No aparecen respaldos | Revisa `docker compose logs api` y que la carpeta tenga dueño: `chown 10001:10001 respaldos` |

## Seguridad: lo que ya está y lo que te toca

Ya está:

- HTTPS con certificado que se renueva solo.
- Solo la página se ve desde internet. La API vive en una red interna.
- La contraseña se guarda como una huella lenta (scrypt), nunca como texto.
- Sin sesión, la API no responde. Con cinco intentos malos, la entrada se bloquea un rato.
- En modo producción, el servidor no arranca sin contraseña.
- La app corre sin permisos de administrador.

Te toca:

- Usar una contraseña larga que no uses en otro lado.
- No compartir el archivo `.env` ni tu llave SSH (`id_ed25519`, sin `.pub`).
- Bajar los respaldos cada semana.
- Actualizar una vez al mes (`git pull && docker compose up -d --build`).
- Hacer firmar a cada tienda una hoja de autorización revisada por un abogado antes de recibir sus archivos.
