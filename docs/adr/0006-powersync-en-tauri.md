# ADR 0006: PowerSync en la app de escritorio (Tauri)

**Estado:** aceptado (2026-12-26). El propietario eligió el motor web, con una sola conexión por ventana, y descartó el nativo. La decisión está tomada; el cambio en companion-app que la aplica todavía no está hecho (abajo, «Pendiente»).

## Contexto

La app de escritorio de Windows (companion-app, Fase 8) abre la build web en una ventana de Tauri 2, que usa WebView2. Ahí PowerSync ([ADR 0004](0004-sincronizacion-con-powersync.md)) puede correr de dos maneras:

- **Motor web.** El mismo de los navegadores: `@powersync/web` 2.7.2, con SQLite compilado a WebAssembly dentro de un worker y los datos en IndexedDB.
- **Motor nativo.** El complemento oficial para Tauri: `@powersync/tauri-plugin` 0.0.7 en JavaScript y los crates `tauri-plugin-powersync` 0.3.0 y `powersync` 0.2.2 en Rust. SQLite corre fuera de la página y guarda un archivo normal. Está en fase alfa.

La regla para elegir se fijó antes de probar: el nativo solo si lo pasaba todo; si no, el web. Había una duda más. En la subfase 8.2 se vio que, con el motor web, recargar la página dejaba la app en blanco.

## Cómo se probó

El 2026-12-26, en la ventana real de Tauri 2.13.1 sobre Windows 11 y con programas optimizados, contra los servicios locales de `dev`: la API, PowerSync 1.23.0 y el emulador de Firebase. Todo se hizo en una copia desechable del proyecto, fuera del repositorio, que ya se borró. La red pasaba por un intermediario que podía cortarla o perder a propósito la respuesta de una subida ya aceptada.

Se probaron tres variantes: el nativo, el web tal como está hoy (con un worker compartido entre pestañas) y el web con `enableMultiTabs: false`, que da a cada ventana su propia conexión.

## Resultados

| Prueba | Nativo | Web, worker compartido (hoy) | Web, una conexión por ventana (elegido) |
|--------|--------|------------------------------|------------------------------------------|
| Abrir la base por primera vez | 371 ms | 725 ms | 524 ms |
| Terminar la primera descarga | 1970 ms | 2616 ms | 1830 ms |
| Datos descargados | 4242 filas, con los mismos 1002 productos activos que `dev` | 4242 filas | Los mismos 1002 productos |
| Venta sin conexión | Pasa | Pasa | Pasa |
| Cerrar y abrir sin conexión, con una venta en cola | Pasa, base lista en 3655 ms | Pasa, 3979 ms | Pasa, 2024 ms |
| Terminar el proceso a la fuerza y abrir, con dos ventas en cola | Pasa, 1723 ms | Pasa, 2177 ms | Pasa, 1700 ms |
| Reconectar y perder la primera respuesta | **No subía nada**; con un parche propio, dos ventas únicas en 12.1 s | Dos ventas únicas en 12.4 s | Dos ventas únicas en 13.0 s |
| Recargar la página | Pasa 3 de 3 | **Falla 3 de 3** | Pasa 7 de 7 |
| Abrir el programa dos veces y escribir a la vez | Sin probar | Sin probar | 400 de 400 filas, `integrity_check` correcto |
| Tamaño del programa | 20.6 MB | 12.8 MB, el de la 8.3 | 12.8 MB, el de la 8.3 |
| Requisitos nuevos para compilar | `libclang`, en cada equipo y en el CI | Ninguno | Ninguno |

Los tiempos son de una sola corrida cada uno, en el equipo de desarrollo. Sirven para comparar órdenes de magnitud, no para declarar a uno más rápido.

En los tres casos la venta reenviada llevó la misma llave de idempotencia y la API la reconoció: ninguna se duplicó.

**Cierre del programa.** Durante las pruebas pareció que a veces el programa seguía vivo después de cerrar la ventana. Era un error del guion de prueba: mandaba el aviso de cierre a una ventana interna de Tauri y no a la de la app. Dirigido a la correcta, el programa de la 8.3 cerró 60 de 60 veces. No se repitió esa medición con las variantes de esta tabla.

## Decisión

**Motor web, con `enableMultiTabs: false` en el escritorio.** Pasó todas las pruebas de la tabla, no agrega dependencias y es el mismo código que ya usa el navegador.

**Motor nativo, descartado.** No pasó tal como se publica:

- **No subía las ventas.** El complemento deja sin implementar en JavaScript la parte que confirma la cola. Para que subiera hubo que sustituirla con una clase que PowerSync marca como interna (`SqliteBucketStorage`).
- **No conecta desde JavaScript.** `connect()` responde con un error. Hizo falta un puente propio de unas cien líneas en Rust que le pide a la página el token y la subida.
- **Desconectar cancela la subida en curso.** El prototipo tuvo que esperarla por su cuenta.
- **Abre de más la ventana.** Su permiso `powersync:default` deja que la página abra cualquier ruta y ejecute cualquier SQL, contra la política de permisos mínimos de la 8.2.
- **Está en alfa.** Anuncia cambios incompatibles y no admite cambiar el esquema con la base abierta.

Se puede volver a evaluar cuando su publicación estable conecte y suba sin parches.

## Dónde quedan los datos

Cada entorno del escritorio tiene su identificador, y de él sale su carpeta: `%LOCALAPPDATA%\com.mitsu.companion.desktop.dev` y `…desktop.test`. Con el motor web la base está dentro, en `EBWebView\Default\IndexedDB`. Se comprobó, con los dos programas abiertos a la vez, que lo que guarda uno no aparece en el otro.

- **Subfase 8.3 (entornos).** La separación depende solo del identificador. Cambiarlo deja atrás la base y lo que no se haya subido.
- **Subfase 8.6 (respaldo).** No hay un archivo SQLite que copiar: IndexedDB lo guarda en el formato propio del navegador. El respaldo tiene que leer la base con SQL desde la página y entregar el contenido a Rust para cifrarlo y escribirlo. No se construyó ni se probó. Con el nativo tampoco habría bastado copiar el `.db`: tras cerrar, las ventas nuevas seguían en el archivo `-wal`.

## Riesgos y límites

- **El almacén no está protegido contra la falta de disco.** `navigator.storage.persisted()` respondió `false`: si al equipo le falta espacio, WebView2 podría borrar la base con las ventas sin subir. Pedir la persistencia al abrir por primera vez no la concedió; pedirla después, con la sesión ya en uso, sí. Hay que pedirla y revisar la respuesta, sin darla por hecha.
- **La base está en claro en el disco**, con cualquiera de los motores. Es la misma decisión abierta de la web (opción A o B) del [ADR 0005](0005-cifrado-de-la-base-local.md).
- **Sin probar:** un corte de energía real (solo se terminó el proceso), el inicio de sesión del escritorio (subfase 8.7; la prueba entró con el emulador desde código de la copia), el cierre de sesión con limpieza de la base, un catálogo mayor y el uso durante varios días.

## Pendiente

En companion-app, en un cambio aparte y con autorización:

1. Poner `enableMultiTabs: false` solo en el escritorio, sin cambiar el navegador.
2. Agregar el origen de PowerSync a `connect-src` de la política de contenido, por entorno, como ya se hace con la API. Sin esto la ventana no llega al servicio. Esa dirección hoy la entrega la API junto con el token (`COMPANION_POWERSYNC_URL`), así que la compilación del escritorio no la conoce: hará falta declararla en las variables de la app.
3. Pedir el almacenamiento persistente cuando ya hay sesión y avisar si no se concede.

El bloqueo de la recarga de la 8.2 se conserva: aunque recargar ya no rompa la base, se perdería lo que se está capturando.

En companion-api no cambia el código. Para que la API acepte a la ventana, `COMPANION_ORIGENES_PERMITIDOS` lleva `http://tauri.localhost` en el `.env.dev` de cada equipo.

## Consecuencias

- El navegador y el escritorio comparten motor, esquema y pruebas. No hay dependencias nuevas.
- El escritorio hereda los límites del almacenamiento del navegador. El respaldo de la 8.6 gana importancia, aunque el principal sigue siendo el de PostgreSQL.
- `desktop/` sigue sin lógica de negocio ni acceso a la base.
