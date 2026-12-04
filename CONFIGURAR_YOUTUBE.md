# Conectar YouTube Shorts al publicador (una sola vez, unos 15 minutos)

El publicador sube a YouTube, como **Short público**, cada reel de la cola a la misma hora que sale en Instagram. Usa la API oficial de YouTube, que es gratis. Los carruseles y las historias no se suben, y los reels de prueba de Instagram tampoco, porque son variantes de otro reel.

Hay pasos que solo puedes hacer tú porque piden tu cuenta de Google. **Ninguna clave se manda por el chat.**

## 0. El canal

Entra en <https://www.youtube.com> con la cuenta de Google donde quieras el canal de Bombero Flash. Si todavía no tienes canal: foto de perfil › **Crear un canal**, con el nombre «Bombero Flash». Pon el mismo logo que en Instagram.

## 1. Crear la app en Google Cloud (10 minutos)

Google cambia los menús a menudo. Si algo no coincide, busca el nombre más parecido.

1. Entra en <https://console.cloud.google.com> con **la misma cuenta del canal**.
2. Arriba, selector de proyectos › **Proyecto nuevo**. Nombre: `BomberoFlash Publicador`. **Crear** y selecciónalo.
3. Busca «YouTube Data API v3» en la barra de arriba, ábrela y pulsa **Habilitar**.
4. Menú › **Google Auth Platform** (o «Pantalla de consentimiento de OAuth») › **Empezar**:
   - Nombre de la app: `BomberoFlash Publicador`. Correo de asistencia: el tuyo.
   - Público: **Externo**. Correo de contacto: el tuyo. Acepta y **Crear**.
5. **Público** (Audience) › **Publicar app** › Confirmar. Así queda «En producción». Si la dejas «En prueba», la conexión caduca cada 7 días.
6. **Clientes** › **Crear cliente**:
   - Tipo: **Aplicación web**. Nombre: `Publicador`.
   - **URIs de redireccionamiento autorizados** › Añadir: `https://angelfernandezmartinez9-glitch.github.io/bomberoflash-publicador/youtube/` (con la barra final).
   - **Crear**. Copia el **ID de cliente** y el **Secreto del cliente** (puedes descargarlos en JSON).

## 2. Guardar las claves en GitHub (3 minutos)

En el repositorio: **Settings › Secrets and variables › Actions › New repository secret**.

| Nombre | Valor |
|---|---|
| `YT_CLIENT_ID` | ID de cliente (termina en `.apps.googleusercontent.com`) |
| `YT_CLIENT_SECRET` | Secreto del cliente |
| `GH_PAT` | solo si no existe ya: mira el apartado opcional del paso 3 de CONFIGURAR.md |

## 3. Conectar el canal (2 minutos)

1. Abre <https://angelfernandezmartinez9-glitch.github.io/bomberoflash-publicador/youtube/>.
2. Pega el **ID de cliente** y pulsa **Conectar con YouTube**. Entra con la cuenta del canal. Google avisará de que «no ha verificado esta app»: pulsa **Configuración avanzada › Ir a BomberoFlash Publicador** (la app es tuya) y acepta los permisos.
3. Te devuelve a la página con un código. Cópialo.
4. En GitHub: **Actions › Conectar YouTube › Run workflow**, pega el código y pulsa **Run workflow**. Tiene que acabar en verde y decir el nombre del canal.

## 4. Probar

**Actions › Publicar en Instagram, TikTok y YouTube › Run workflow**, modo **comprobar**. Debe decir con qué canal está conectado y cuántos Shorts tiene en cola. Desde ahí, cada reel sale también en YouTube a su hora (desde `youtube_desde` en `cola.json`).

## Si algo falla

- El estado de cada Short queda en `cola.json`, en el apartado `youtube` de cada post (`publicado` con su enlace, `pendiente` o `error` con el motivo). Tras 3 fallos se deja de intentar.
- Un post con `"redes": ["instagram"]` no sale en YouTube. Con `titulo_youtube` o `texto_youtube` se cambia el título o la descripción solo para YouTube.
- Si Google dice que la clave no vale (por ejemplo, porque cambiaste la contraseña o quitaste el permiso), repite el paso 3.
