# ADR 0003: Sesión por cookie en el navegador e imágenes de los negocios

**Estado:** aceptado (2026-12-13). Lo pidió el propietario: ningún token de sesión en el almacenamiento local del navegador.

## Contexto

La app corre en Android y en el navegador. En el navegador, lo que se guarda en `localStorage` lo puede leer cualquier código que corra en la página: una dependencia comprometida o un XSS se llevarían el token de renovación, que vale treinta días.

Además la app necesita imágenes: la del producto, el logotipo del negocio y la foto y la portada de cada persona.

## Decisión

### Dónde vive cada token

| Token | Android | Navegador |
|-------|---------|-----------|
| Acceso (15 minutos) | En memoria | En memoria |
| Renovación (30 días, se cambia en cada uso) | Almacén seguro del sistema (Keystore) | Cookie `HttpOnly` que el código de la página no puede leer |

En el navegador no se guarda ningún token en `localStorage`, `sessionStorage` ni en una cookie legible.

### Cómo funciona la cookie

1. La app del navegador manda el encabezado `X-Session-Transport: cookie` en las rutas de sesión (`/auth/exchange/`, `/auth/refresh/`, `/auth/pin/`, `/auth/device/` y `/auth/logout/`).
2. La API responde con el token de renovación en la cookie `companion_refresh` y lo deja **vacío en el cuerpo**.
3. La cookie es `HttpOnly`, `SameSite=Strict`, `Secure` (salvo en `dev`, que corre sin HTTPS) y con ruta `/api/v1/auth/`: el navegador solo la envía a las rutas de sesión.
4. `/auth/refresh/` lee la cookie y la cambia por una nueva. Si el token ya no sirve, la API retira la cookie.
5. `/auth/logout/` cierra la sesión y retira la cookie. En el navegador basta la cookie: se puede cerrar la sesión aunque el token de acceso ya haya vencido.

Sin el encabezado, la API se comporta como antes: el token de renovación viaja en el cuerpo. Así trabaja Android.

### Protección contra peticiones de otro sitio (CSRF)

La cookie **solo se lee** cuando la petición trae `X-Session-Transport: cookie` y su `Origin` está en `COMPANION_ORIGENES_PERMITIDOS`. Si el encabezado llega desde otro origen, la API responde `403 origen_no_permitido`.

- Un formulario de otro sitio no puede poner encabezados propios.
- Un `fetch` de otro sitio con ese encabezado necesita antes un permiso de CORS, y la API solo lo da a los orígenes configurados.
- `SameSite=Strict` hace que el navegador ni siquiera envíe la cookie desde otro sitio.

El resto de la API no usa cookies: cada petición se autentica con `Authorization: Bearer`, que una página ajena no puede fabricar.

**Restricción:** la app web y la API deben compartir dominio registrable (por ejemplo `app.ejemplo.com` y `api.ejemplo.com`). Con dominios distintos, `SameSite=Strict` impide que la cookie viaje.

### Imágenes

- `POST /api/v1/files/` recibe un formulario con el campo `file`. Cualquier persona con sesión en el negocio puede subir una imagen.
- Solo se aceptan **PNG, JPEG y WebP**. El formato se reconoce por los primeros bytes del contenido, nunca por el nombre ni por el tipo que declara el cliente. No se acepta SVG: puede llevar código.
- Límite de peso: `COMPANION_MEGAS_MAXIMOS_IMAGEN` (5 MB si no se indica). El tamaño declarado se revisa antes de leer el cuerpo.
- El contenido se guarda en disco, en `COMPANION_RUTA_ARCHIVOS/<negocio>/<archivo>.<extensión>`. Los dos identificadores los genera el servidor; el nombre que manda el cliente solo se guarda como dato en `sis_archivo`.
- La respuesta trae la ruta de la imagen, relativa a la API: `/api/v1/media/<negocio>/<archivo>.<extensión>`. Esa ruta es la que se asigna al producto (`image_url`), al perfil (`photo_url`, `cover_url`) o al negocio (`logo_url`).
- Esos campos **solo aceptan rutas de imágenes que subió el propio negocio**: ni direcciones externas ni imágenes de otro negocio.

### Las imágenes se entregan sin sesión

Una etiqueta de imagen no puede enviar el encabezado `Authorization`. Por eso `GET /api/v1/media/...` es público y la protección es la ruta, que lleva dos UUID y no se puede adivinar. Las imágenes de un negocio (productos, logotipo, fotos de perfil) no son información sensible: salen en el ticket y en el catálogo.

La respuesta lleva `X-Content-Type-Options: nosniff`, el tipo de contenido tomado del catálogo y `Content-Security-Policy: default-src 'none'; sandbox`, así que el navegador nunca la ejecuta como página.

## Alternativas descartadas

- **Token de renovación en `localStorage`.** Es lo que había y lo que el propietario pidió quitar.
- **Toda la API autenticada por cookie.** Obligaría a proteger contra CSRF cada ruta de escritura. Con la cookie limitada a las rutas de sesión, la superficie es mínima.
- **Imágenes protegidas con el token.** La app tendría que descargar cada imagen con `fetch` y convertirla, sin caché del navegador. Se puede revisar si algún día se guardan documentos privados.
- **Guardar las imágenes en la base.** Infla los respaldos y la replicación a los dispositivos.

## Pendiente

- En producción las imágenes deben servirse desde un almacenamiento de objetos o un servidor web, no desde Django. No se construye todavía: el proyecto no tiene infraestructura de despliegue.
- No hay cuota de espacio por negocio. Hoy solo existe el límite de subidas por minuto (`COMPANION_LIMITE_ARCHIVOS`).

## Ampliación (2026-12-23): el navegador como dispositivo enrolado

Para vender, la sesión tiene que estar ligada a un dispositivo enrolado, y la credencial de ese dispositivo es otro secreto que el navegador tendría que guardar. Sigue la misma regla que el token de renovación.

| Secreto | Android | Navegador |
|---------|---------|-----------|
| Credencial del dispositivo (no vence: se revoca) | Almacén seguro del sistema (Keystore) | Cookie `HttpOnly`, una por negocio |

1. `POST /devices/` con el encabezado `X-Session-Transport: cookie` quiere decir «este navegador es el dispositivo»: la credencial queda en la cookie `companion_device_<id del negocio>` y viaja **vacía en el cuerpo**. Sin el encabezado se entrega en el cuerpo, una sola vez, como antes.
2. La cookie tiene los mismos atributos que `companion_refresh`: `HttpOnly`, `SameSite=Strict`, `Secure` (salvo en `dev`) y ruta `/api/v1/auth/`. Dura 400 días, el tope que navegadores como Chrome ponen a cualquier cookie, y la API la vuelve a poner cada vez que la sesión de ese negocio se abre o se renueva: no se pierde mientras el navegador se use.
3. `/auth/exchange/`, `/auth/refresh/` y `/auth/switch/` la leen con las mismas condiciones que la otra (el encabezado y un origen permitido) y ligan la sesión al dispositivo del negocio al que se entra. `/auth/refresh/` solo liga una sesión que no tenía dispositivo: sirve para el navegador que se enroló con la sesión ya abierta.
4. Hay una cookie por negocio. Quien trabaja en varios desde el mismo navegador conserva el dispositivo de cada uno al cambiar de negocio; con una sola, enrolarlo en uno le quitaría el otro.
5. `/auth/logout/` no la retira: el navegador sigue enrolado para quien entre después.
6. Si la credencial ya no sirve —el dispositivo se revocó, es de otro negocio o el valor no es una credencial— la sesión abre igual, sin dispositivo: el resumen trae `device` nulo y vender responde `dispositivo_requerido`. La cookie no se retira, porque reactivar el dispositivo la vuelve útil. En cambio, un dispositivo indicado en el cuerpo con una credencial que no es la suya sigue respondiendo `401`: así trabaja Android.

Límites:

- La API no ofrece cómo retirar esta cookie. Un navegador deja de ser dispositivo cuando se revoca el dispositivo.
- Borrar los datos del navegador pierde la credencial, que no se puede volver a leer: hay que enrolarlo de nuevo.
- `/auth/device/` y `/auth/pin/` siguen recibiendo la credencial en el cuerpo. La entrada con PIN desde el navegador se resolverá cuando se construya.
