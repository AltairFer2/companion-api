# ADR 0002: Inicio de sesión con Google por plataforma

**Estado:** aceptado para Android y web (2026-12-13). Windows se confirma cuando se construya esa aplicación.

## Contexto

Las personas entran con su cuenta de Google. Firebase Auth da la identidad y nada más: los permisos viven en la API. La app corre en Android y, más adelante, en Windows.

## Decisión

El final del flujo es el mismo en todas las plataformas:

1. La app obtiene un **ID token de Firebase** con la cuenta de Google.
2. Lo envía a `POST /api/v1/auth/exchange/`.
3. La API verifica la firma con las llaves públicas de Google, el emisor, la audiencia (el proyecto de Firebase), que el proveedor sea Google y que el correo esté verificado.
4. Devuelve un token de acceso de Mitsu (15 minutos), uno de renovación (se cambia en cada uso y se guarda solo su hash) y el resumen de la sesión con sus permisos.
5. Las llamadas siguientes usan el token de Mitsu. El de Firebase no se vuelve a usar.

Lo que cambia es cómo se obtiene el ID token:

| Plataforma | Cómo |
|------------|------|
| Android | Inicio de sesión nativo de Google (selector de cuentas del sistema) y `signInWithCredential` de Firebase. Paquete único `com.mitsu.companion`. Requiere registrar en Firebase la huella SHA-1 de la llave con la que se firma cada compilación |
| Web | `signInWithPopup` del SDK web de Firebase, con el dominio autorizado en Firebase |
| Windows | Navegador del sistema con redirección a `localhost` y PKCE, y `signInWithCredential`. Nunca un navegador embebido: Google lo rechaza |

Respuestas de `/auth/exchange/` que la app debe manejar:

- `403 correo_no_verificado`: el correo no está verificado en Google.
- `409 registro_requerido`: la persona no pertenece a ningún negocio. Se reenvía con `business` para registrar el suyo.
- `409 seleccion_de_negocio_requerida`: pertenece a varios; `data.businesses` trae la lista y se reenvía con `tenant_id`.

## Consecuencias

- La API no necesita una cuenta de servicio de Firebase.
- En `dev` se puede usar el emulador de Firebase Auth definiendo `COMPANION_FIREBASE_EMULADOR`. En `test` la API se niega a arrancar si esa variable existe.
- `google-services.json` identifica a la app, no es un secreto, pero no se sube al repositorio.
