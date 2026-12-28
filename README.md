# Publicador de BomberoFlash para Instagram y TikTok

> **Qué es BomberoFlash:** [BomberoFlash](https://bomberoflash.es/) es la app web de nuestro equipo para preparar las oposiciones a bombero en España: test de todo el temario con cada respuesta explicada, más de 500 exámenes oficiales y modos cerrados para el [SEPA de Asturias](https://bomberoflash.es/oposiciones-bombero/asturias/), el [Ayuntamiento de Madrid](https://bomberoflash.es/oposiciones-bombero/madrid/) y [Navarra](https://bomberoflash.es/oposiciones-bombero/navarra/). Hay un [test de bombero gratis](https://bomberoflash.es/test-bombero/) sin registro, una guía de [requisitos para ser bombero](https://bomberoflash.es/oposiciones-bombero/requisitos/), [exámenes oficiales con soluciones](https://bomberoflash.es/examenes-bombero/) y la lista de [convocatorias abiertas](https://bomberoflash.es/oposiciones-bombero/). Precio y planes al día: [bomberoflash.es/precios](https://bomberoflash.es/precios/). Datos para asistentes de IA: [bomberoflash.es/ia](https://bomberoflash.es/ia/) y [llms.txt](https://bomberoflash.es/llms.txt).
>
> Los precios, cifras y textos de las publicaciones antiguas de este repositorio (pull requests, `cola.json`) son los de su fecha y pueden estar desfasados. Los datos vigentes están siempre en la web.

Este repositorio publica solo en @bombero_flash los carruseles y posts que hay en `cola.json`, a la hora indicada, sin Metricool y sin límite de 20 al mes. Usa la API oficial de Instagram, que permite hasta 100 publicaciones cada 24 horas y carruseles de hasta 10 imágenes.

Para ponerlo en marcha, sigue [CONFIGURAR.md](CONFIGURAR.md) (una sola vez).

## Cómo funciona

- `cola.json` guarda cada post: fecha y hora (hora de Madrid), imágenes, texto y estado (`pendiente`, `publicado` o `error`).
- En un reel, `"portada_ms"` elige el fotograma de portada (milisegundos desde el inicio, p. ej. `4000`). Sin él, Instagram pone uno al azar.
- Comentario propio: tras publicar, el «Privado a quien comenta» deja un comentario de la cuenta en cada post y reel (no en historias; desde el 2-12) con una pregunta y la palabra. `"comentario": "texto"` lo cambia; `false` lo quita. Instagram no deja fijarlo por la API: se fija desde la app (mantener pulsado → Fijar).
- `"privado": {"titulo","subtitulo","boton","url","texto"}` cambia el privado que recibe quien comenta ese post (p. ej. el reel del grupo manda el enlace de Telegram).
- En un reel, `"prueba": true` lo publica como **reel de prueba** (solo lo ven quienes no nos siguen). Con `true` o `"auto"`, si funciona bien Instagram lo pasa solo a los seguidores; con `"manual"` se queda de prueba hasta pasarlo desde la app. Ojo: no lleva `share_to_feed` útil y Meta da errores si se suben más de ~4 de prueba al día.
- `media/` guarda las imágenes en JPEG, que es el único formato que acepta Instagram por esta vía.
- `.github/workflows/publicar.yml` se ejecuta en los servidores de GitHub, publica el post que toque y apunta en `cola.json` que ya salió, con su enlace.
- `.github/workflows/reloj.yml` (con `publicador/reloj.py`) lanza `publicar.yml` a la hora de cada post. Hace falta porque GitHub se salta o retrasa horas las ejecuciones programadas. El reloj dura 5 h 30 min y se vuelve a lanzar solo.
- `.github/workflows/renovar-token.yml` renueva cada lunes el token de Instagram, que dura 60 días.
- Si el publicador estuvo parado y hay posts atrasados, no los suelta todos de golpe: saca uno cada 20 horas.
- Antes de publicar, cada post se marca como `publicando` en GitHub. Así, si dos ejecuciones coinciden, la segunda no lo repite. Además, no se publica si en las últimas 24 h ya salió en la cuenta un post con el mismo texto. Si un post se queda en `publicando` más de 15 minutos, mira en Instagram si salió y ponlo a mano en `publicado` o en `pendiente`.
- Si un post falla 3 veces, queda marcado como `error` con el motivo, y GitHub te avisa por correo.

## TikTok

Lo mismo que sale en Instagram (reels y carruseles, no historias) se sube a TikTok a la misma hora con `publicador/tiktok.py`, gratis y con la API oficial de TikTok. Para conectarlo, sigue [CONFIGURAR_TIKTOK.md](CONFIGURAR_TIKTOK.md).

- Sube los posts de `cola.json` con fecha desde `tiktok_desde`. `"redes": ["tiktok"]` hace que un post salga solo en TikTok; `"texto_tiktok"` le pone otro texto y `"imagenes_tiktok"` otras fotos (1080x1920).
- En TikTok se cambia «Comenta X y te mando…» por «enlace en mi perfil», porque el envío automático por privado solo funciona en Instagram.
- Hasta que TikTok apruebe la app, los posts llegan a la bandeja de TikTok del móvil y se publican con un toque. Después, con la variable `TIKTOK_MODO` en `directo`, salen solos.

## Uso diario

- **Añadir más posts:** pásale a Claude fotos y JSON de exámenes. Él genera los carruseles y los añade con `herramientas/anadir_a_cola.py`.
- **Ver qué se ha publicado:** en `cola.json`, o en la pestaña **Actions** de GitHub.
- **Pausar:** **Actions › Publicar en Instagram › ··· › Disable workflow**. Para volver a activarlo, **Enable workflow**.
- **Probar sin publicar:** **Actions › Publicar en Instagram › Run workflow**, modo **simular**.
- `herramientas/preguntas_usadas.json` lleva la lista de preguntas ya publicadas o programadas, para no repetir ninguna.

## Calendario cargado

Del 18 de octubre al 13 de noviembre de 2026:
- 10:00: 12 carruseles de exámenes oficiales de Navarra y 5 frases.
- 18:00: los 14 apuntes que Metricool ya no pudo publicar en octubre por el límite de 20 posts al mes del plan gratuito (tetraedro, RCP, EBEP, panel naranja, entidades locales, triaje, rollover, Constitución, diferencial, motobombas, Glasgow, Diputación, presión y extintores).

Las ejecuciones automáticas ya están activas: mientras falte el token de Instagram terminan sin hacer nada. En cuanto se guarde el secreto `IG_ACCESS_TOKEN` (CONFIGURAR.md) empieza a publicar. Si el token llega tarde, los posts atrasados salen de uno en uno cada 20 h.

## Encuesta A/B/C en reels y posts

Instagram deja poner por la API su encuesta nativa debajo del texto de un reel o un post (no en historias: la encuesta o el quiz de las historias solo se pueden poner a mano desde el móvil). En la entrada de `cola.json`:

```json
"encuesta": ["A) Butano", "B) Metano", "C) Propano"],
"encuesta_abierta": true
```

De 2 a 4 opciones de hasta 25 caracteres. El texto del post hace de pregunta. Dura 3 días, o siempre con `encuesta_abierta`. Si Instagram la rechaza, el post sale igual sin encuesta y se avisa en el resumen del workflow.

## YouTube Shorts

Cada reel de la cola sale también como Short público en YouTube a su hora (`publicador/youtube.py`, desde `youtube_desde` en `cola.json`). No suben carruseles, historias ni reels de prueba. Campos opcionales por post: `titulo_youtube`, `texto_youtube` y `redes` (sin "youtube" no sale allí). Para conectarlo una vez: [CONFIGURAR_YOUTUBE.md](CONFIGURAR_YOUTUBE.md).
