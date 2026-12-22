# Sincronización en los dispositivos: qué funcionó

Lo comprobado con la app (companion-app, fase 5) contra esta API y PowerSync en local. La decisión de fondo está en el [ADR 0004](adr/0004-sincronizacion-con-powersync.md) y el cifrado de la base local en el [ADR 0005](adr/0005-cifrado-de-la-base-local.md).

Versiones: PowerSync 1.23.0 (servicio), `@powersync/web` 2.7.2, `@powersync/react-native` 2.4.4, `@powersync/common` 2.5.1, `@op-engineering/op-sqlite` 18.2.5.

## Web: comprobado el 2026-12-18

Prueba de extremo a extremo en Chrome, con la app en `dev` (`npm run web`), la API en el puerto 8010, PowerSync en el 8080 y el emulador de Firebase:

1. Se entra con la cuenta de prueba y se abre un producto. El catálogo se lee de la base local del navegador (en IndexedDB).
2. Se detienen PowerSync y la API. La app muestra el aviso «Sin conexión» y se confirma con «Seguir trabajando».
3. Sin conexión se edita el nombre del producto y se guarda: el cambio entra a la cola local y la lista lo muestra.
4. Se levantan PowerSync y la API. La app sube la cola sola.
5. En el servidor el producto tiene el nombre nuevo y su `version` subió **una sola vez** (de 4 a 5). La app intentó subir dos veces: la primera con la API todavía caída, sin llegar al servidor, y la segunda con la **misma llave**. En el servidor quedó una sola llave de idempotencia.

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

## Android: comprobado el 2026-12-20

Prueba de extremo a extremo en un teléfono físico (HONOR, Android, 360 dp), con la compilación de desarrollo instalada (`op-sqlite` es un módulo nativo y no corre en Expo Go), la app en `dev` servida por Metro, la API en el puerto 8010, PowerSync en el 8080 y el emulador de Firebase. El teléfono llega al equipo con `adb reverse` de los puertos 8081 (Metro), 8010, 8080 y 9099: así `localhost` y la dirección de PowerSync que trae el token (`http://127.0.0.1:8080`) sirven dentro del teléfono sin cambiar la API.

1. Se entra con la Propietaria de prueba (el Almacenista no puede editar productos) y se abre «PRUEBA FORMULARIO FASE 4». En la API: producto en `version` 1 y su presentación con precio 32.75 y `version` 2.
2. Se corta solo el acceso del teléfono a la API y a PowerSync, sin detenerlas: se quitan los `adb reverse` de 8010 y 8080 y se dejan Metro y el emulador. La app muestra el aviso «Sin conexión» y se confirma con «Seguir trabajando».
3. Sin conexión se cambia el precio a 41.20 y se guarda. El detalle muestra el precio nuevo. En la base del teléfono, la cola (`ps_crud`) tiene una transacción con el cambio del producto, que lleva la `version` 1 que conocía, y el de la presentación. La API no recibe nada y sigue con 32.75.
4. Se vuelven a abrir 8010 y 8080. La app sube la cola sola: **una sola** petición a `/sync/upload/`, aceptada y sin aviso.
5. En el servidor el mismo producto, sin duplicados: la presentación queda con precio 41.20 y su `version` sube **una sola vez** (de 2 a 3), con **una sola llave** de idempotencia nueva. El producto sigue en `version` 1 porque solo cambió su presentación. La cola del teléfono queda vacía y la `version` 3 baja al teléfono.

Lo que se aprendió en Android:

- **Quitar un `adb reverse` no corta las conexiones que ya estaban abiertas.** El flujo de PowerSync y la conexión a la API siguieron vivos a través de adb y la app no se enteró del corte. Hubo que reiniciar el servidor de adb (`adb kill-server`) y volver a abrir solo los puertos que debían seguir (8081 y 9099).
- Durante el corte la conexión al equipo se rechaza al instante, así que ningún intento de subida llegó a la API. Al reconectar hubo un solo envío, sin reintentos (ver «Qué cubre cada prueba sobre los duplicados»).
- En `dev`, con «JS Dev Mode» encendido, el recuadro de avisos de Expo tapa la parte baja de la pantalla. Para las capturas se apagó y después se volvió a encender.
- La base local se puede revisar en la compilación de desarrollo con `adb exec-out run-as com.mitsu.companion cat databases/<base>`, copiando también los archivos `-wal` y `-shm`.

## Qué cubre cada prueba sobre los duplicados

Las tres pruebas comprueban cosas distintas, y ninguna de las dos en dispositivos hizo que el servidor recibiera la misma operación dos veces:

- **Android (2026-12-20): subida única.** Al reconectar llegó una sola petición a `/sync/upload/`, se creó una sola llave nueva y la `version` subió una vez. No hubo reenvío, así que esta prueba no puso a prueba la deduplicación del servidor.
- **Web (2026-12-18): la llave se reutiliza en el reintento.** La app hizo dos intentos con la misma llave; el primero no llegó al servidor porque la API estaba caída. Comprueba que la app conserva la llave entre intentos y que la operación se aplicó una vez.
- **API (pruebas automáticas): deduplicación.** En `modules/sync/tests/test_sync.py`, `test_a_change_made_offline_is_saved_once_even_if_resent` sube la misma operación dos veces: las dos se aceptan, el registro se guarda una sola vez y la llave queda con su origen. `test_a_reused_key_with_other_data_is_rejected` rechaza una llave ya usada con otros datos (`llave_idempotencia_reutilizada`). Las dos pasan (corridas de nuevo el 2026-12-20).

## Pendiente en Android

- **El resumen de permisos sin conexión (subfase 5.6 de la app) ya no está pendiente:** quedó implementado y comprobado en el HONOR el 2026-12-20.
  - El teléfono guarda en el almacén seguro (`expo-secure-store`) el token de renovación y el resumen de la sesión como una sola unidad. Al abrir en frío renueva la sesión con la API, y usa el resumen guardado solo si falla la comunicación.
  - En la prueba, como Almacenista y sin acceso a la API ni a PowerSync, la app reabrió en frío en Inicio con su menú, la lista con sus 17 productos y el detalle, sin las acciones que ese rol no tiene. La API no recibió ninguna petición. Al reconectar llegaron `/auth/refresh/` y luego `/sync/token/`.
  - Límites: una instalación anterior, que solo tiene el token, no abre sin red hasta que la API renueve su sesión; si el almacén seguro no puede leer o guardar la sesión, la app no la abre; y la web no cambia (ver «Límites conocidos en web», arriba).
  - El detalle está en la subfase 5.6 del README de companion-app.
- **El cifrado con SQLCipher (subfase 5.7 de la app)** quedó evaluado y documentado en el [ADR 0005](adr/0005-cifrado-de-la-base-local.md), aceptado en parte desde el 2026-12-22:
  - la evaluación de Android queda aceptada;
  - las decisiones operativas siguen como propuestas;
  - la activación en la instalación principal no está autorizada.

  El cifrado sigue apagado: la base del teléfono se guarda sin cifrar. Lo que sigue pendiente está en [«Pendientes que condicionan habilitaciones futuras»](adr/0005-cifrado-de-la-base-local.md#pendientes-que-condicionan-habilitaciones-futuras).
