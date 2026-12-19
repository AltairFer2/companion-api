# Sincronización en los dispositivos: qué funcionó

Lo comprobado con la app (companion-app, fase 5) contra esta API y PowerSync en local. La decisión de fondo está en el [ADR 0004](adr/0004-sincronizacion-con-powersync.md) y el cifrado de la base local en el [ADR 0005](adr/0005-cifrado-de-la-base-local.md).

Versiones: PowerSync 1.23.0 (servicio), `@powersync/web` 2.7.2, `@powersync/react-native` 2.4.4, `@powersync/common` 2.5.1, `@op-engineering/op-sqlite` 18.2.5.

## Web: comprobado el 2026-12-18

Prueba de extremo a extremo en Chrome, con la app en `dev` (`npm run web`), la API en el puerto 8010, PowerSync en el 8080 y el emulador de Firebase:

1. Se entra con la cuenta de prueba y se abre un producto. El catálogo se lee de la base local del navegador (en IndexedDB).
2. Se detienen PowerSync y la API. La app muestra el aviso «Sin conexión» y se confirma con «Seguir trabajando».
3. Sin conexión se edita el nombre del producto y se guarda: el cambio entra a la cola local y la lista lo muestra.
4. Se levantan PowerSync y la API. La app sube la cola sola.
5. En el servidor el producto tiene el nombre nuevo y su `version` subió **una sola vez** (de 4 a 5). La app intentó subir dos veces (la primera con la API todavía caída) con la **misma llave**, y quedó una sola llave de idempotencia.

Lo que hizo falta en la app para web:

- Los workers de PowerSync se sirven desde `public/@powersync/` (`npm run sync:assets`).
- Metro resuelve la versión web del SDK con la condición `react-native-web`.
- PowerSync responde CORS con `access-control-allow-origin: *`: no hubo que configurar nada para `http://localhost:8081`.
- React Query deja en pausa lo que pide a la API cuando el navegador dice no tener red. Los recursos locales se leen y guardan con `networkMode: 'always'`; sin eso, un corte real de red (no solo la API caída) dejaba la lista sin cargar.

Límites conocidos en web:

- **Recargar la página sin conexión no abre la sesión.** La sesión del navegador se renueva con la cookie contra la API, y la web no guarda el resumen de permisos (solo recuerda el tema). Trabajar sin conexión en web funciona mientras la pestaña siga abierta.
- Durante el corte, en `dev`, la consola muestra errores `[PowerSync]: Sync error` en el recuadro de avisos de Expo: son los reintentos de conexión, esperados.
- Cerrar sesión borra la base local, también lo que no se subió, sin avisar todavía.

Lo que se vio al detener PowerSync de golpe para la prueba: al volver, la réplica esperó un rato con `[PSYNC_S1003] Replication stream is locked by another process, standing by` hasta que venció el bloqueo del proceso anterior. Mientras tanto la subida sí entró, pero la versión nueva no bajó al navegador, y una segunda edición del mismo producto llevó la versión vieja: el servidor la rechazó con `conflicto_version` y la app mostró el aviso de cambio descartado. Es el comportamiento acordado (gana el servidor); con el servicio corriendo normal, la edición siguiente entró sin conflicto.

### Dos negocios en el mismo navegador, con una edición en cola

Comprobado el 2026-12-18 con dos cuentas del emulador, cada una en su negocio (la segunda, «Negocio de prueba dos», se creó para la prueba en `dev`), en un mismo perfil de Chrome. La subida se bloqueó en el navegador para dejar la edición en cola.

| Caso | Antes del arreglo | Con el arreglo |
|------|-------------------|----------------|
| A. La cuenta 1 cierra sesión y entra la cuenta 2 | La cuenta 2 ve solo su negocio (0 productos) y no sube nada. La edición de la cuenta 1 se pierde al salir. | Igual. |
| B. La cuenta 1 cierra el navegador sin salir y su sesión vence; entra la cuenta 2 | La app abre la misma base y **sube la edición de la cuenta 1 con la sesión de la cuenta 2**; la API la rechaza (`no_encontrado`) y la cuenta 2 ve «Un cambio que hiciste sin conexión no se guardó». En su lista, a los 3 s, ya no hay productos de la cuenta 1. | La cuenta 2 abre su propia base: no sube nada ni recibe avisos ajenos, y ve 0 productos. |
| C. Después de B vuelve la cuenta 1 | — | Su edición sube con su propia sesión y se aplica una vez (`version` de 6 a 7). |

El arreglo: una base por persona y negocio (`companion_dev_<negocio>_<persona>.db`), y borrarla solo al cerrar sesión. El detalle y lo que queda pendiente están en el [ADR 0005](adr/0005-cifrado-de-la-base-local.md).

El cambio de negocio en la misma pestaña, con una operación pendiente en la base anterior, se comprobó solo con pruebas automáticas de la app (en `dev` ninguna cuenta de prueba pertenece a dos negocios): desde el cambio la base anterior no se muestra, no pide token ni sube su cola con la sesión del otro negocio, ni siquiera si una subida viajaba durante el cambio; al volver, la operación sube una vez. Con el catálogo y los proveedores reales de la app, la lista de productos del negocio anterior que quedaba en caché ya no aparece en ningún dibujo de la pantalla del negocio nuevo.

## Android: sin comprobar

Falta la compilación de desarrollo: `op-sqlite` es un módulo nativo y no corre en Expo Go. También falta el inicio de sesión con Google en Android (subfase 3.3 de la app). Cuando exista:

- El emulador llama `localhost` a sí mismo. El token de sincronización trae la dirección de PowerSync que fija `COMPANION_POWERSYNC_URL` (`http://127.0.0.1:8080`); con `adb reverse tcp:8080 tcp:8080` y `adb reverse tcp:8010 tcp:8010` esa dirección también sirve dentro del emulador, sin cambiar la API.
- Se repite la misma prueba: cortar, editar, reconectar y revisar `version` y llaves en el servidor.
- El resumen de permisos sin conexión (subfase 5.6 de la app) y el cifrado con SQLCipher (ADR 0005) se comprueban ahí.
