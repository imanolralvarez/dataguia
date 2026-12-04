# Demo pública en Hugging Face Spaces

Para que cualquiera pruebe DataGuía desde el navegador, sin instalar nada. Hugging Face Spaces corre la imagen de Docker gratis (2 CPU, 16 GB de RAM).

## Qué cambia en modo demo

Se enciende con `DATAGUIA_DEMO__ENABLED=true` (la imagen de la demo ya lo trae):

- **Cada visitante tiene su propia empresa temporal** (`demo-` y 16 caracteres al azar). No hay casilla para escribir otra empresa, y la API rechaza cualquier nombre que no sea de la demo.
- **Se borra sola** después de 2 horas sin cambios (`DATAGUIA_DEMO__KEEP_HOURS`). La API revisa cada 10 minutos.
- **Sin IA y sin base del negocio:** la configuración no arranca si se intenta encender alguna de las dos en modo demo. Lo que sube un desconocido no sale del servidor.
- **Límites pequeños:** 10 MB por archivo y 50 MB por empresa. Los datos viven en `/tmp`, así que un reinicio del Space los borra todos.
- Un aviso arriba de cada pantalla pide no subir datos reales.

La API corre dentro del contenedor (`127.0.0.1:8000`); solo la página (puerto 7860) es pública.

## Publicarla (una sola vez)

1. Crea una cuenta en [huggingface.co](https://huggingface.co/join).
2. Crea un Space nuevo en [huggingface.co/new-space](https://huggingface.co/new-space): nombre `dataguia`, SDK **Docker**, plantilla **Blank**, hardware gratis, **Public**.
3. Crea un token con permiso de escritura en [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens).
4. En GitHub, en el repositorio: **Settings → Secrets and variables → Actions**:
   - pestaña *Secrets*: `HF_TOKEN` con el token;
   - pestaña *Variables*: `HF_SPACE` con `tu-usuario/dataguia`.
5. En **Actions → Demo → Run workflow**. Construye la imagen, la prueba y la sube. El Space tarda unos minutos en arrancar la primera vez.

Después de eso, cada versión que publiques actualiza la demo sola.

## Probar la imagen en tu computadora

```bash
sh deploy/huggingface/assemble.sh space
docker build -t dataguia-demo space
docker run --rm -p 7860:7860 dataguia-demo   # http://localhost:7860
```

## Por qué se apaga la protección XSRF

Hugging Face muestra la página dentro de un marco de otro sitio, y ahí el navegador no deja guardar la cookie que Streamlit usa contra XSRF: sin apagarla, subir archivos falla. En la demo no hay cuentas ni sesiones que robar, y cada empresa tiene un nombre al azar. En tu computadora y en Docker la protección sigue encendida.
