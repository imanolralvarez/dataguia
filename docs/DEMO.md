# Demo pública

Para que cualquiera pruebe DataGuía desde el navegador, sin instalar nada. Hay dos formas: **Streamlit Community Cloud** (gratis, la que usamos) y **Hugging Face Spaces** (con Docker; hoy pide plan PRO).

## Streamlit Community Cloud (gratis)

`streamlit_app.py`, en la raíz, es la entrada: arranca la API en un hilo dentro del mismo proceso (solo en `127.0.0.1`) y luego dibuja la página de siempre, con el modo demo forzado. Las dependencias salen de `uv.lock`.

1. Entra en [share.streamlit.io](https://share.streamlit.io) con tu cuenta de GitHub.
2. **Create app → Deploy a public app from GitHub**: repositorio `imanolralvarez/dataguia`, rama `main`, archivo `streamlit_app.py`.
3. En *Advanced settings*, Python **3.12**.
4. **Deploy.** Se actualiza sola con cada cambio en `main`: la siguiente visita, o el siguiente clic de quien ya estaba, abre todo con el código nuevo. Lo que esa persona subió se queda. Si cambian las librerías, Streamlit la monta entera otra vez: tarda más y lo subido se puede perder.

Se duerme si nadie la abre en [12 horas](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app); el siguiente visitante la despierta con un botón y espera unos minutos. Al dormirse se borra todo lo que se había subido. Para probarla en tu computadora: `uv run streamlit run streamlit_app.py`.

## Qué cambia en modo demo

Se enciende con `DATAGUIA_DEMO__ENABLED=true` (la imagen de la demo ya lo trae):

- **Cada visitante tiene su propia empresa temporal** (`demo-` y 16 caracteres al azar). No hay casilla para escribir otra empresa, y la API rechaza cualquier nombre que no sea de la demo.
- **Se borra sola** después de 2 horas sin cambios (`DATAGUIA_DEMO__KEEP_HOURS`). La API revisa cada 10 minutos.
- **Sin IA y sin base del negocio:** la configuración no arranca si se intenta encender alguna de las dos en modo demo. Lo que sube un desconocido no sale del servidor.
- **Límites pequeños:** por archivo y por empresa (25 MB y 100 MB en Streamlit Cloud; 10 MB y 50 MB en Hugging Face), y 2 GB entre todas las empresas de la demo. Los datos viven en la carpeta temporal, así que un reinicio los borra todos.
- Un aviso arriba de cada pantalla pide no subir datos reales.

La API corre dentro del contenedor (`127.0.0.1:8000`); solo la página (puerto 7860) es pública.

## Hugging Face Spaces (Docker, plan PRO)

Hugging Face corre la imagen de Docker de la demo (`deploy/huggingface/`). Desde 2026 los Spaces con Docker piden plan PRO.

### Publicarla (una sola vez)

1. Crea una cuenta en [huggingface.co](https://huggingface.co/join).
2. Crea un Space nuevo en [huggingface.co/new-space](https://huggingface.co/new-space): nombre `dataguia`, SDK **Docker**, plantilla **Blank**, hardware gratis, **Public**.
3. Crea un token con permiso de escritura en [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens).
4. En GitHub, en el repositorio: **Settings → Secrets and variables → Actions**:
   - pestaña *Secrets*: `HF_TOKEN` con el token;
   - pestaña *Variables*: `HF_SPACE` con `tu-usuario/dataguia`.
5. En **Actions → Demo → Run workflow**. Construye la imagen, la prueba y la sube. El Space tarda unos minutos en arrancar la primera vez.

Después de eso, cada versión que publiques actualiza la demo sola.

### Probar la imagen en tu computadora

```bash
sh deploy/huggingface/assemble.sh space
docker build -t dataguia-demo space
docker run --rm -p 7860:7860 dataguia-demo   # http://localhost:7860
```

## Por qué se apaga la protección XSRF

Hugging Face muestra la página dentro de un marco de otro sitio, y ahí el navegador no deja guardar la cookie que Streamlit usa contra XSRF: sin apagarla, subir archivos falla. En la demo no hay cuentas ni sesiones que robar, y cada empresa tiene un nombre al azar. En tu computadora y en Docker la protección sigue encendida.
