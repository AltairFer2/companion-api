# ADR 0005: Cifrado de la base local de los dispositivos

**Estado:** aceptado en parte (2026-12-22). Propuesto el 2026-12-18; Android revisado el 2026-12-20. El 2026-12-22 el propietario autorizó el cierre documental de la subfase 5.7 de la app, que pedía evaluar el cifrado local y documentarlo. Ese cierre separa tres cosas (abajo, «Cierre documental de la subfase 5.7»): la evaluación de Android queda aceptada; las decisiones operativas siguen como propuestas, cada una por separado, y entre ellas la opción A para web, que espera la decisión del propietario; y la activación en la instalación principal no está autorizada. El cifrado no está activado: la base local de la app hoy se guarda sin cifrar. En Android se comprobó, con apps de prueba aisladas en el HONOR, que una base cifrada con SQLCipher reabre sin conexión con su llave de SecureStore y que no se lee sin ella; y, con una compilación de la app completa contra `dev`, que la descarga inicial, la edición sin conexión, el reinicio y la subida de la cola funcionan sobre la base cifrada (abajo). El cifrado ya está en el código de la app, apagado: solo se activa en `dev`, con una variable, en una compilación de prueba que traiga SQLCipher y para bases nuevas. La instalación principal sigue sin cifrar. Lo que sí está hecho y comprobado es el trato de la base anterior y su cola. El paso de una base en claro a una cifrada también está en el código de la app desde el 2026-12-21, apagado tras otra variable y probado solo en aislamiento (abajo). Va en el commit `4cd8b17` de companion-app, y este ADR lo registra en el commit `2987a57`; los dos quedaron publicados el 2026-12-22, con el CI en verde (abajo). La transición se probó con bases ficticias aisladas; no se migraron bases de la instalación principal. Se validó contra una copia aislada de PowerSync `v1.32.2`; el servicio habitual de `dev` sigue en 1.23.0. No queda autorizado. El 2026-12-24 el propietario decidió qué pasa con la base en claro que tiene pendientes al cerrar o perder la sesión (abajo, «Decisión sobre la base en claro con pendientes»): se conserva, sin descarte. Está decidido y falta implementarlo en la app; no activa el cifrado.

## Contexto

Con PowerSync ([ADR 0004](0004-sincronizacion-con-powersync.md)) cada dispositivo guarda una copia de los datos de su negocio en SQLite: catálogo, clientes (solo el nombre) y ventas de sus sucursales. Los teléfonos y correos nunca bajan. Aun así, un teléfono perdido o una computadora compartida exponen precios, costos y ventas si la base va en claro. La subfase 5.7 de la app pide evaluar cómo cifrarla.

Lo que dicen la documentación oficial y los paquetes instalados (`@powersync/react-native` 2.4.4, `@op-engineering/op-sqlite` 18.2.5, `@powersync/web` 2.7.2):

1. **Android.** `op-sqlite` puede compilarse con SQLCipher. Se activa en el `package.json` de la app y la llave se pasa al abrir la base (README de `@powersync/react-native`, «Encryption with SQLCipher»):

   ```json
   { "op-sqlite": { "sqlcipher": true } }
   ```

   ```ts
   new PowerSyncDatabase({ schema, database: { dbFilename, sqliteOptions: { encryptionKey } } });
   ```

   Cambia la compilación nativa: hay que volver a compilar el APK de desarrollo, que existe desde el 2026-12-18 (subfase 2.1 de la app).
2. **Web.** `@powersync/web` cifra con SQLite3MultipleCiphers (ChaCha20 por omisión). La llave va dentro de `database`; puesta en otro lugar se ignora y se crea una base sin cifrar (docs.powersync.com, «JavaScript Web», sección de cifrado):

   ```ts
   new PowerSyncDatabase({ schema, database: { dbFilename, encryptionKey } });
   ```

3. La documentación no da cifras de rendimiento ni de tamaño para ninguno de los dos.

## Prueba local en Android (2026-12-20)

**Comprobado:**

- **Compila con las versiones instaladas.** En una copia aparte del proyecto (`%LOCALAPPDATA%\COMPANION\c57`), sin tocar el repositorio ni el APK instalado en el teléfono, se agregó `"op-sqlite": { "sqlcipher": true }` al `package.json` y se compiló el APK de depuración para arm64-v8a con `@powersync/react-native` 2.4.4 y `@op-engineering/op-sqlite` 18.2.5. Gradle reconoció la opción («[OP-SQLITE] using sqlcipher.») y la compilación terminó bien en 12 minutos, con el CMake 3.31.6 que ya usa la app.
- **Lo que trae el APK.** `libop-sqlite.so` lleva SQLCipher 4.19.0 sobre SQLite 3.53.4, con `cipher_version` y `sqlcipher_export`. `libcrypto.so` es OpenSSL 3.3.2, que op-sqlite baja de Maven (`io.github.ronickg:openssl:3.3.2-1`). El APK actual no trae ninguno de los dos. El APK pasa de 76.8 MB a 81.9 MB.
- **APK inspeccionado.** El archivo de la copia aislada tiene SHA-256 `4efe2c4afb7a72bb62e99f281181cbfe0dfdff10b783c0777c27efad601b366a`, paquete `com.mitsu.companion` y una sola arquitectura, `arm64-v8a`. Se comprobó que incluye `libop-sqlite.so` con las referencias a SQLCipher que se indican arriba y `libcrypto.so`. Esta inspección verifica el contenido del APK. La apertura de la base con SecureStore se probó después en Android con el APK de prueba (abajo).
- **Cómo llega la llave.** En el código instalado de `@powersync/react-native`, el adaptador de op-sqlite pasa `sqliteOptions.encryptionKey` a op-sqlite al abrir la base.
- **Licencias.** SQLCipher Community Edition, licencia BSD de Zetetic (incluida en op-sqlite); OpenSSL 3, licencia Apache 2.0.

**Base cifrada en el HONOR, con una app de prueba aislada (comprobado):**

- **Destino.** El emulador del SDK (`Medium_Phone`, API 37, x86_64) no arranca: la PC no tiene hipervisor y la virtualización está apagada en el firmware (`emulator -accel-check` y Windows lo confirman). Por eso la copia se compiló con otro paquete, `com.mitsu.companion.prueba` («Companion prueba 5.7»), y se instaló junto a la app sin tocarla.
- **Cambios, solo en la copia.** El paquete; el complemento de Google, omitido porque con él la compilación fallaba («No matching client found for package name 'com.mitsu.companion.prueba'») y la prueba no inicia sesión; la variante release marcada como depurable, con el JavaScript dentro del APK (no usa Metro) y legible con `run-as`; sin el permiso de internet, así que la app de prueba no puede conectarse a nada; sin el esquema `companionmitsu`, para no competir por los enlaces de la app; y una entrada propia, solo con la prueba, en lugar de la app. Mismas versiones de PowerSync y op-sqlite con SQLCipher. APK de 40.2 MB, arm64-v8a, SHA-256 `6146ac89e3f48644bb18f1cd80e0fba5d72658dc7826cb66782dbf6e56092514`. Al instalarlo, Play Protect ofreció enviar la app a Google para revisarla y se eligió «No enviar».
- **Primera apertura.** Una llave de 32 bytes aleatorios se guardó en SecureStore y se leyó de vuelta igual; para esta prueba salió del generador de SQLite (`randomblob`). Con ella se creó una base aparte, `companion_prueba_cifrado.db`, con un esquema de PowerSync de una tabla (`productos`); se insertó un registro ficticio y quedó su operación en cola (`ps_crud`: 1, `PUT productos <id>`). PowerSync nunca se conectó. `PRAGMA cipher_version` respondió «4.19.0 community».
- **Reapertura en frío, sin conexión.** Con la app de prueba detenida y vuelta a abrir, la base abrió con la llave de SecureStore y devolvió el mismo registro, con el mismo id, y la misma operación en cola. En el mismo teléfono, op-sqlite no la abre sin llave ni con una llave equivocada: «file is not a database».
- **Copia del archivo cifrado.** Con la app de prueba detenida se copiaron con `run-as` el `.db`, el `-wal` y el `-shm`. SQLite 3.50.4 (el de Python) no los lee: `sqlite_master`, `ps_crud` y `ps_data__productos` dan «file is not a database», la cabecera no es la de SQLite y ni el texto ficticio ni el nombre de la tabla aparecen en ningún archivo, tampoco en el `-wal`, donde seguían los datos. Las copias se borraron después.
- **Sin rastro de la llave.** La prueba solo mostró su longitud; nunca su valor.
- **La app principal no cambió:** la misma instalación, su sesión y sus tres bases.

**Lo que esta prueba no cubre:** la llave definitiva vendrá de una fuente segura, no del generador de SQLite; el esquema completo de la app; la conexión, la descarga y la subida de la cola con una base cifrada; y el rendimiento. Las tres primeras se probaron después con la app completa (siguiente apartado). Ese APK sin conexión se conserva como referencia, instalado en el HONOR y guardado fuera del repositorio.

**App completa con base cifrada, contra `dev` (comprobado el 2026-12-20):**

- **Compilación aislada.** Desde la misma copia c57, con otro paquete, `com.mitsu.companion.cifrada` («Companion cifrada 5.7»), instalado junto a las otras dos sin tocarlas. Es la app completa, con su esquema de PowerSync entero. Cambios, solo en la copia:
  - la variante release, depurable y con el JavaScript dentro;
  - el complemento de Google omitido (por la misma razón que antes);
  - sin el esquema `companionmitsu`;
  - con permiso de internet, pero con una configuración de red que solo permite conexiones a `localhost` y `127.0.0.1`. Esas direcciones llegan a la API, a PowerSync y al emulador de Firebase de la PC por `adb reverse`.

  El paquete solo lleva las variables de `dev`: la API local en el puerto 8010, el proyecto ficticio `demo-companion` del emulador de Firebase y la cuenta de prueba `prueba@example.com`, Propietaria de Papelería Josué en `dev`. No se tocó Firebase real.

  APK de 43.4 MB, arm64-v8a, SHA-256 `e644927229cf6627c9e9dc5dd3484c75c86cee37a75a77e83e5279774393f029`. Play Protect ofreció enviarlo a revisión y se eligió «No enviar».
- **La llave.** La copia usa `expo-crypto` 58.0.9, instalada solo en c57: `getRandomBytes(32)`, el generador seguro del sistema (en Android, `SecureRandom`). Cada base (persona y negocio) tiene su llave, guardada en SecureStore con el nombre `companion_llave_<archivo de la base>` y releída para confirmar que se guardó. `openDatabase` pasa la llave a PowerSync en `sqliteOptions.encryptionKey`. Además escribe en el registro una línea de diagnóstico con la versión de SQLCipher, los conteos, el precio del producto ficticio y el estado de conexión. De la llave solo dice si es nueva o salió de SecureStore; nunca su valor. Ese diagnóstico es de la prueba y no va a la app.
- **1. Descarga inicial en la base cifrada.** Inició sesión con el emulador de Firebase (`/auth/exchange/` 200, `/sync/token/` 200). Se creó `companion_dev_<negocio>_<persona>.db` con una llave nueva. `cipher_version` respondió «4.19.0 community». PowerSync terminó la descarga: 17 productos, cola vacía y el producto ficticio «PRUEBA FORMULARIO FASE 4» con precio 41.20.
- **2. Sin conexión, edición y reinicio.**
  - Se cortó el acceso a la API y a PowerSync: se reinició el servidor de adb, lo que cierra las conexiones reenviadas, y solo se volvieron a abrir Metro y el emulador. La PC no tenía conexiones establecidas en 8010 ni 8080, y la app reportó `conectada=false`.
  - En el formulario se cambió el precio de la presentación del producto ficticio de 41.20 a 43.10 y se guardó. La cola quedó con 2 entradas, la fila del producto y la de su variante, de una misma transacción.
  - Se detuvo la app y se abrió en frío sin conexión. La base abrió con la llave de SecureStore y conserva el precio 43.10 y las 2 entradas en cola. La sesión se restauró sin red («Hola, Prueba Local», en Papelería Josué).
  - La API seguía con 41.20.
- **3. Reconexión.**
  - Al volver a abrir los puertos, la app renovó la sesión (`/auth/refresh/` 200) antes de pedir el token de sincronización (`/sync/token/` 200) e hizo una sola subida (`/sync/upload/` 200). La cola local quedó vacía.
  - En la API, la misma variante (`335364ce-…`, SKU P000016) pasó a 43.10 y de la versión 3 a la 4. El producto no cambió (versión 1), porque solo cambió el precio.
  - Hay una sola llave de idempotencia nueva (de 3 a 4). Las dos entradas de la cola viajaron como una operación sobre el producto.
  - Sigue habiendo un solo producto con ese nombre, con una variante, y 17 productos activos: no hubo duplicados.
- **Copia del archivo.** Con `run-as` se copiaron el `.db` (4 KB) y el `-wal` (861 KB), donde estaban los datos. SQLite 3.50.4 no los lee («file is not a database»). En ninguno de los dos aparece en claro la cabecera de SQLite, el nombre del producto ni el nombre de la tabla. Las copias se borraron.
- **Las otras instalaciones no se tocaron.**
  - La app principal conserva la misma instalación (11:46:01), los mismos nombres de llave en SecureStore y sus tres bases (9 archivos, mismos tamaños). La hora de su `-wal` cambió de 18:13 a 18:28 por su propia sincronización: su proceso seguía abierto desde la prueba de la 5.6, con la sesión de almacén, y a las 18:28:05 renovó su token de PowerSync en la API. Esta prueba no la abrió.
  - La app de prueba sin conexión conserva su base y su llave.

**Cifrado en el código de la app, cierre de sesión y pérdida de la llave (comprobado el 2026-12-20):**

- **Lo que entró al código de companion-app (commit `8ee9345`, publicado el 2026-12-20).**
  - `expo-crypto` 58.0.9, autorizado por el propietario, con su fila en `docs/dependencias.md`.
  - Una variable, `EXPO_PUBLIC_LOCAL_DB_ENCRYPTION`. Vacía, todo sigue como antes. Con `sqlcipher` y solo en `dev`, `openDatabase` decide por cada base:
    - con su llave en SecureStore, abre cifrada;
    - sin llave, mira el archivo sin crearlo (op-sqlite abre sin `SQLITE_OPEN_CREATE`, con `failOnCreate`);
    - si comprueba que no existe, crea una llave con `getRandomBytesAsync(32)`, la guarda, la relee y abre la base cifrada (cómo lo comprueba, en el apartado siguiente);
    - si no puede comprobar qué hay, no abre la base ni crea llave, y conserva el archivo;
    - si existe en claro, la abre igual, sin migrarla;
    - si existe cifrado, no lo abre ni lo toca.
  - Si la compilación no trae SQLCipher, no abre la base y lo dice.
  - La llave de cada base se guarda con el nombre `companion_<entorno>_<negocio>_<persona>_key`.
  - `"op-sqlite": { "sqlcipher": true }` no está en el `package.json` del repositorio: solo en la copia de prueba. La compilación normal no lleva SQLCipher.
- **Al cerrar sesión con una base cifrada.**
  - Con guardados sin subir, la base se cierra y se conservan el archivo y su llave. Un aviso dice cuántos guardados quedaron; cuenta transacciones, no filas de la cola. Se suben cuando esa persona vuelve a entrar en ese negocio.
  - Con la cola vacía, se borran los datos, se cierra la base, se saca el diario del modo WAL para no dejar un `-wal` suelto, y se borran el archivo y después su llave. Si un paso falla, el archivo y su llave se quedan y la base sigue abriendo.
  - Una base en claro se borra como antes, aunque tenga cambios pendientes: no cambia la instalación principal.
- **Si la base no abre** (falta su llave, la llave no la abre o el almacén seguro falló), la app no se conecta ni sube nada y muestra el motivo en lugar de las pantallas. El archivo se conserva.
- **Pruebas y compilaciones.**
  - 20 pruebas nuevas (719 en total); lint y tipos sin errores.
  - La compilación normal de depuración (`com.mitsu.companion`, con el complemento de Google) compila con `expo-crypto` y sin SQLCipher. No se instaló, para no tocar la app principal del HONOR.
- **En el HONOR, con otra compilación de prueba**, `com.mitsu.companion.cifrada2` («Companion cifrada 5.7b»):
  - Es la de la copia c57 con el código del repositorio, SQLCipher, la variable activa y un diagnóstico propio de la copia que nunca muestra la llave. Tiene las mismas limitaciones de red y de entorno que la anterior, y Play Protect: «No enviar».
  - APK de prueba final con SHA-256 `fdc7772408ee6e7aa408c797f05111e97d61b5b908fb7b7956e4e7b8571323ab`.
  1. **Base nueva:** el archivo no existía, recibió su llave y la descarga terminó: 17 productos, cola vacía.
  2. **Salir con la cola vacía:** se borraron la base, su `-wal`, su `-shm` y su llave. En SecureStore no quedó nada.
  3. **Salir con un guardado pendiente:**
     - Sin conexión, el precio del producto ficticio pasó de 43.10 a 44.20 y se cerró sesión. Se conservaron la base y su llave, y apareció el aviso. Esa primera vez decía «(2)», porque contaba filas; se corrigió para contar guardados.
     - Al reconectar y entrar con la misma cuenta, la base abrió con su llave e hizo una sola subida. En la API, la presentación quedó en 44.20, de la versión 4 a la 5, con una sola llave de idempotencia nueva.
     - Con la versión corregida, otro guardado pendiente (45.30) dio el aviso «(1)».
  4. **Pérdida de la llave:**
     - Con la app detenida, se respaldó `SecureStore.xml` dentro de la propia app y se quitó solo la entrada de la llave de la base.
     - Al entrar, la app mostró «Falta la llave de la base cifrada…» y no pidió token de sincronización ni subió nada. Tampoco creó otra llave.
     - El `.db` y el `-wal`, donde están los datos y la cola, quedaron idénticos (SHA-256), también después de cerrar sesión desde esa pantalla. Solo cambió el `-shm`, el índice temporal que SQLite reconstruye al abrir.
     - Al restaurar la entrada y borrar el respaldo, la base abrió y subió su guardado pendiente una sola vez: 45.30, de la versión 5 a la 6.
  - No hubo duplicados: un producto con ese nombre, una presentación y 17 productos activos.
- **Las otras instalaciones no se tocaron.**
  - La app principal conserva su instalación, sus llaves y sus tres bases, con los mismos tamaños. Solo cambió la hora de los archivos de su base activa, por su propia sincronización.
  - Las apps de prueba anteriores (`.prueba` y `.cifrada`) quedaron igual.

**Un error al mirar el archivo no crea ni reemplaza la llave (comprobado el 2026-12-20):**

- **El hueco.** Sin llave guardada, la app miraba el archivo abriéndolo sin crearlo y tomaba cualquier error al abrir como «no existe». SQLite da el mismo error (`unable to open database file`) si el archivo falta y si existe pero no se deja abrir, por ejemplo por permisos. Así, un archivo con datos que no abría recibía una llave nueva.
- **El arreglo, en companion-app (commit `8ee9345`, publicado el 2026-12-20).**
  - `src/core/sync/databaseFile.ts`: si el archivo no abre, la app busca su nombre en la lista de la carpeta de bases. op-sqlite crea esa carpeta al intentar abrir. Solo cuenta como ausente si no están ni el archivo ni su `-wal` ni su `-journal`.
  - Si alguno aparece, o si la carpeta no se puede listar, es un error. `resolveEncryption` lo convierte en una base bloqueada: no genera llave, no escribe en SecureStore, no abre la base y conserva el archivo. La app muestra «No se pudieron abrir tus datos en este dispositivo».
  - Para listar la carpeta se usa `readDirectoryAsync` de `expo-file-system/legacy`, de `expo-file-system` 58.0.18, autorizado por el propietario. Ya venía con Expo y su código nativo ya estaba en el APK.
  - Se eligió esa función porque distingue una carpeta vacía de un fallo al listarla. Si Android no puede listar la carpeta (`listFiles()` devuelve `null`), lanza un error. `Directory.list()`, de la API nueva, entrega en ese caso una lista vacía y el archivo contaría como ausente. `File.exists` tampoco sirve: responde `false` también cuando el archivo existe y no hay permiso de lectura.
- **Pruebas.** 12 nuevas (731 en total), lint y tipos sin errores.
  - La regresión: con un archivo que existe y no abre, y también con un fallo al listar la carpeta, `resolveEncryption` queda bloqueada sin pedir bytes aleatorios ni escribir o borrar nada en SecureStore. La llave de otra base sigue igual.
  - Una carpeta que se lista sin archivos de esa base (vacía, o solo con otras bases o con su `-shm`) sí permite crear la llave, y la llave queda guardada.
  - Si el fallo al listar se tomara como carpeta vacía, como hacía `Directory.list()`, fallan dos de estas pruebas.
- **En el HONOR**, con `com.mitsu.companion.cifrada2` recompilada desde c57 con la primera versión del arreglo, que listaba con `Directory.list()` (APK SHA-256 `6c101542be3dfc978d9957815d403bde7885610cbd85bbd7eb9e5fb01bc3db12`), instalada como actualización:
  1. La base que ya tenía abrió con su llave: 17 productos, cola vacía, 45.30.
  2. **Base nueva, carpeta real:** al salir con la cola vacía se borraron la base y su llave. Al volver a entrar, el diagnóstico dio «archivo absent», se creó una llave y terminó la descarga.
  3. **Error de acceso:** con la app detenida se respaldó `SecureStore.xml` dentro de la app, se quitó solo la llave de la base y se dejó el `.db` sin permisos (`chmod 000`).
     - Al abrir, op-sqlite respondió «unable to open database file». La app mostró «No se pudieron abrir tus datos en este dispositivo», no creó llave y no pidió token de sincronización.
     - Con los permisos restaurados, el `.db`, el `-wal` y el `-shm` tenían el mismo SHA-256 que antes de la prueba.
     - Con el código anterior, ese archivo habría recibido una llave nueva.
  4. **Restauración:** se devolvió la entrada de la llave y se borró el respaldo. La base abrió con su llave: 17 productos, cola vacía, sin otra llave.
     - El respaldo traía el token de renovación de antes de la prueba, que la API ya había rotado. Por eso `/auth/refresh/` dio 401 y la sesión se abrió de nuevo con `/auth/exchange/` 200 y la cuenta del emulador.
- **Versión con `readDirectoryAsync`, en el HONOR (comprobado el 2026-12-20).** Solo con `com.mitsu.companion.cifrada2`, recompilada desde c57 con esta versión (APK SHA-256 `684c645816f00da2f094104be723641ca16f2b363a4f84eb8848568120201df3`), instalada como actualización:
  1. **Base nueva:** al salir con la cola vacía se borraron la base y su llave, y SecureStore quedó vacío. Al volver a entrar, `readDirectoryAsync` listó la carpeta sin archivos de esa base: el diagnóstico dio «archivo absent», se creó y guardó la llave y terminó la descarga (17 productos, cola vacía).
  2. **Android no puede listar la carpeta:**
     - Con la app detenida se anotaron los permisos (carpeta `databases` 771, archivos 600) y el SHA-256 del `.db`, el `-wal` y el `-shm`.
     - Se apartó, dentro de la app y sin mostrarla, la entrada de la llave de SecureStore. Se dejó el `.db` en 000 y la carpeta en 371: sin lectura para la app. Con `run-as`, `ls databases` respondió «Permission denied».
     - Al abrir, el archivo no abrió y `readDirectoryAsync` falló con «Location 'file:///data/user/0/com.mitsu.companion.cifrada2/databases/' isn't readable».
     - La app mostró «No se pudieron abrir tus datos en este dispositivo». No creó ni guardó llave: en SecureStore solo quedó la sesión. Tampoco pidió token de sincronización; la API solo recibió `/auth/refresh/`.
  3. **Restauración de los permisos de prueba:** con la app detenida, la carpeta volvió a 771 y el `.db` a 600. El `.db`, el `-wal` y el `-shm` tenían el mismo SHA-256 que antes.
     - Se devolvió la entrada de la llave al SecureStore vigente, con la sesión ya renovada, y se borró la copia apartada.
     - La base abrió con su llave (17 productos, cola vacía), con `/auth/refresh/` 200 y `/sync/token/` 200.
  - El error de Android salió de su revisión de permisos de lectura, antes de listar. El otro camino, que `listFiles()` devuelva `null` con la carpeta legible, no se puede provocar desde fuera de la app. Ese camino lo cubren las pruebas automáticas, porque `readDirectoryAsync` también lanza en ese caso.
  - Las otras tres instalaciones no se tocaron. La app principal conserva su instalación del 11:46 y sus bases sin cambios. Los cuatro `adb reverse` siguen activos.
- Las otras tres instalaciones no se tocaron.

**Varias transacciones, un rechazo y un conflicto, con la base cifrada (2026-12-20; el conflicto falló):**

- **Preparación.** Solo con `com.mitsu.companion.cifrada2` y datos ficticios de `dev`, con la cuenta `prueba@example.com`, Propietaria de Papelería Josué.
  - Por la API, con esa cuenta, se crearon una marca «PRUEBA 57 MARCA BAJA», dos categorías («PRUEBA 57 CATEGORIA EDITAR» y «PRUEBA 57 CATEGORIA CON PRODUCTO») y un producto en la segunda.
  - El HONOR los bajó con conexión: 18 productos, cola vacía.
  - Se quitaron los `adb reverse` de la API (8010) y de PowerSync (8080), y se reinició adb para cerrar las conexiones abiertas. La app mostró «Sin conexión» y se eligió «Seguir trabajando».
- **Sin conexión, cinco transacciones en la cola cifrada** (el diagnóstico contó 6 filas, porque la del producto lleva dos):
  1. Alta de la marca «PRUEBA 57 MARCA NUEVA». El teclado del HONOR cambió las mayúsculas a «Prueba 57 Marca NUEVA».
  2. Inactivación de «PRUEBA 57 MARCA BAJA».
  3. Cambio de nombre de la categoría «PRUEBA 57 CATEGORIA EDITAR» a «PRUEBA 57 CATEGORIA EDITADA».
  4. Inactivación de «PRUEBA 57 CATEGORIA CON PRODUCTO». La app la permite sin conexión, pero la API no deja inactivar una categoría con productos activos.
  5. Precio de «PRUEBA FORMULARIO FASE 4» de 45.30 a 46.40.
- **Edición desde la web, con el HONOR todavía sin conexión.** En un Chrome aparte, sin ventana y manejado por CDP, se entró a la web con la misma cuenta por la ventana del emulador. Se cambió el precio del mismo producto a 47.50. La API lo aplicó: la presentación pasó de la versión 6 a la 7, con una llave de idempotencia.
- **Al reconectar** (volvieron 8010 y 8080):
  - **Peticiones:** cinco `POST /sync/upload/`, todas 200, una por transacción, y la cola quedó vacía. Cada operación dejó una sola llave de idempotencia, `<cliente>:1` a `:5`, sin duplicados.
  - **Lo que aplicó la API:**
    - La marca nueva existe una sola vez.
    - «MARCA BAJA» quedó inactiva, en la versión 2.
    - La categoría quedó «EDITADA», en la versión 2.
    - La inactivación de «CON PRODUCTO» se rechazó con `categoria_en_uso`: la categoría sigue activa y su llave guarda el motivo. En el HONOR volvió a aparecer en la lista.
    - Los productos activos siguen en 18.
  - **Lo que mostró el HONOR:** un solo aviso, «El servidor no guardó el cambio: La categoría tiene productos o subcategorías activos. Muévelos antes.».
- **El conflicto de versión no se detectó.** El precio del HONOR (46.40) se aceptó sin rechazo y reemplazó el de la web: la presentación pasó de la versión 7 a la 8. La web mostró después 46.40 sin aviso, y el HONOR no mostró el aviso de conflicto. El 47.50 de la web se perdió sin que nadie se enterara. La bitácora tiene el antes y el después de las dos ediciones.
  - **Causa, en companion-api (sin cambiar código):**
    - El precio vive en la presentación (`ope_variante`). La app y la web lo guardan dentro de la operación del producto, con sus presentaciones anidadas.
    - `BaseService.update` solo compara la versión del producto, que sigue en 1 porque ninguno de los dos cambió el producto.
    - `_set_variants` actualiza las presentaciones sin mirar su versión, y `ProductVariantSerializer` no la recibe.
    - Por eso, dos ediciones del precio de la misma presentación desde dos dispositivos terminan con «gana la última». Es independiente del cifrado: con la base en claro pasa lo mismo.
  - El conflicto sí se detectaría en un cambio de un campo del propio producto (por ejemplo, el nombre), que es lo que cubren las pruebas automáticas de la API. Eso no se probó en el teléfono.
- La app principal conserva su instalación y sus bases; quedó sin API unos 5 minutos mientras duró la prueba. Las otras apps de prueba no se tocaron. La sesión de la web se cerró, y se cerraron el Chrome de prueba y su perfil temporal. Los registros «PRUEBA 57» quedan en `dev`, y «PRUEBA FORMULARIO FASE 4» quedó en 46.40.
- Otro hallazgo: los botones y títulos de alta dicen «Nuevo marca» y «Nuevo categoría».

**Arreglo del conflicto en las presentaciones y prueba repetida (2026-12-20; commit local `753e8dd` de companion-api, sin push):**

- **Regla.** La versión del producto es la revisión de todo lo que guarda su formulario, presentaciones incluidas. No se agregó ninguna columna ni migración, y el contrato de `/sync/upload/` no cambió.
  - `ProductService.update` compara la versión con el producto ya bloqueado (`select_for_update`) y antes de escribir. Si el guardado no trae columnas del propio producto, no hay `UPDATE` del producto y la versión no subiría. En ese caso se guarda su mismo estatus, y el disparador de la base sube la versión. Así avanza una sola vez por guardado, aunque solo cambie una presentación. (Después esta regla pasó a `BaseService.update` para todos los recursos; ver el bloque siguiente.)
  - La edición directa de una presentación (`PATCH /variants/<id>/`) bloquea primero el producto, después la presentación (el mismo orden que el formulario), y sube la versión del producto. Un formulario abierto antes ya no puede pisarla.
  - La importación pasa por el mismo serializador y el mismo servicio que el formulario. Siempre manda el nombre, así que ya subía la versión del producto. Una prueba lo deja fijo.
- **Regresiones en `/sync/upload/`**, con datos ficticios y un producto con dos presentaciones. Las cuatro primeras fallaban antes del arreglo:
  - Dos clientes parten de la misma versión. La web guarda 47.50 y después llega la edición del HONOR con 46.40. La segunda vuelve `rejected` con `conflicto_version` y el registro vigente; queda 47.50 y la otra presentación no cambia.
  - Cada guardado sube la versión del producto exactamente una vez.
  - Un guardado reenviado con la misma llave se aplica una sola vez y la versión sube una sola vez.
  - Una edición directa de la presentación deja atrás al formulario.
  - Una importación deja atrás al formulario. Ya pasaba antes del arreglo.
- **Dos guardados sin conexión seguidos del mismo producto, desde un solo dispositivo. En ese momento no estaba resuelto: necesitaba un cambio en la app.** Se corrigió después; ver el bloque siguiente.
  - Las dos transacciones llevan la versión que el dispositivo conocía, la misma en las dos, porque sin conexión no baja nada. La cola arma las presentaciones con las filas locales al momento de subir, así que la primera ya lleva el último precio.
  - Con el arreglo, la primera se acepta y sube la versión. La segunda llega con la versión anterior y se rechaza con `conflicto_version`. El último precio sí queda guardado, pero la persona ve un aviso falso de conflicto.
  - Si la segunda cambió además un campo del propio producto (por ejemplo, el nombre), ese cambio se pierde.
  - La prueba quedó marcada como falla esperada estricta (`xfail(strict=True)`), para que el día que se corrija obligue a quitar la marca. Después se sustituyó por la comprobación explícita de que la API rechaza la segunda petición con la misma versión vencida.
  - Cambio mínimo propuesto en `uploadPending` (`src/core/sync/upload.ts`): recordar, solo durante la subida, la versión con la que se aceptó cada registro. Si la siguiente transacción del mismo registro trae esa misma versión capturada, se manda esa versión más uno, porque cada guardado aceptado sube la versión exactamente una vez. Nunca se toma la versión del servidor: si otro cliente cambió el registro entre las dos, el servidor va más adelante y el conflicto sigue saliendo.
  - Límite de la propuesta: lo recordado vive en memoria. Si la app se cierra entre las dos subidas, la segunda volvería a dar el aviso falso. Esperaba la decisión del propietario. Lo que se hizo, con la confirmación guardada en la base local, está en el bloque siguiente.
- **En el HONOR, solo con `cifrada2`, `dev` y datos ficticios** (la API recargó el cambio; no se recompiló la app):
  - Desde la web se dejó «PRUEBA FORMULARIO FASE 4» en 45.30. El producto pasó de la versión 1 a la 2 aunque solo cambió el precio; la presentación quedó en la versión 9.
  - El HONOR bajó 45.30 con la base cifrada y la cola vacía. Se quitaron 8010 y 8080 y se reinició adb. Sin conexión, el HONOR guardó 46.40: una transacción, con dos filas en la cola.
  - La web guardó 47.50: producto en la versión 3 y presentación en la 10.
  - Al reconectar hubo una sola `POST /sync/upload/` 200. La API la rechazó con `conflicto_version`, y la llave `<cliente>:7` guarda el motivo.
  - En la API siguió 47.50 y nada cambió: producto en la versión 3, presentación en la 10, 18 productos activos.
  - El HONOR mostró «Un cambio que hiciste sin conexión se descartó: otra persona cambió ese registro antes. Quedó guardada su versión.», bajó 47.50 y quedó con la cola vacía. La web también muestra 47.50.
  - La app principal conserva su instalación (última actualización 11:46:01) y sus bases. Se cerró la sesión de la web, el Chrome de prueba y su perfil temporal, y `cifrada2` quedó detenida. Siguen activos los cuatro `adb reverse`.
- Los textos «Nuevo marca» y «Nuevo categoría» no se cambiaron.

**Guardados seguidos sin conexión: la cadena de versiones en la app (2026-12-20; commit local `1893685` de companion-app, sin push):**

- **Regla.** Cuando la API acepta un guardado de este dispositivo, el siguiente guardado del mismo registro, hecho sobre la misma versión, se manda con la versión enviada por el anterior más uno. La confirmación se guarda en la base local, así que la cadena sigue aunque la app se cierre entre las dos subidas.
  - Nunca se toma la versión vigente del servidor. Si otro cliente cambió el registro entre los dos envíos, el servidor va más adelante y el conflicto sale.
  - Un rechazo no apunta nada, así que nunca hace avanzar la versión.
- **Dónde se guarda.** En dos tablas solo del dispositivo (`localOnly` de PowerSync). No suben ni bajan, no pasan por la cola y no se observan desde las pantallas.
  - `local_envio_pendiente` guarda las operaciones de cada transacción tal como salieron la primera vez, con las versiones capturadas. Se identifica por la primera entrada de la cola; `ps_crud` usa `AUTOINCREMENT`, así que ese número no se repite.
  - `local_version_aceptada` guarda, por registro, la versión capturada y la enviada en el último guardado aceptado.
  - No hizo falta migración de la API ni cambio del contrato de `/sync/upload/`. Al abrir, PowerSync crea las vistas de las dos tablas a partir del esquema. En la base cifrada existente de `cifrada2` abrió sin pasos extra.
- **Reintentos.** Una transacción ya mandada se repite tal cual, con la misma llave y el mismo contenido, aunque después cambien las filas locales. También si la API ya la había aceptado y la app se cerró antes de confirmarla: la API la reconoce por su llave y no da `llave_idempotencia_reutilizada`. Con la cola vacía se borran los envíos guardados.
  - Cambio de conducta: antes, la cola armaba las presentaciones con las filas del momento de subir. Ahora el contenido queda fijo desde el primer intento.
  - Observado en el HONOR: PowerSync intenta subir aunque no haya red, así que el envío queda armado justo después de guardar.
- **API.** `BaseService.update` guarda siempre una vez: si el cambio no trae columnas propias, guarda el mismo estatus, y la versión sube exactamente una vez por cambio aceptado, en todos los recursos. La cadena de la app depende de eso.
  - La edición directa de una presentación usa el mismo servicio genérico para subir la versión del producto.
  - Se sustituyó el `xfail` por dos pruebas: una segunda petición con la misma versión vencida se rechaza con `conflicto_version`, y una cadena con la versión más uno se acepta.
  - Otra prueba nueva: un cambio sin columnas propias también sube la versión una vez.
  - 449 pruebas en verde; ruff y mypy estricto, limpios.
- **Regresiones de la app** (`src/core/sync/upload.test.ts`), contra un servidor falso que compara la versión, la sube una vez por cambio aceptado y respeta la idempotencia:
  - Precio y después nombre del mismo producto sin conexión, con la app cerrada entre las dos subidas: se conservan los dos, sin aviso, y la segunda sale con la versión más uno.
  - Si la web guarda entre los dos envíos: se conserva lo de la web y sale el aviso de conflicto real. La cadena no toma la versión del servidor.
  - Si la API aceptó y la app se cerró antes de confirmar: el reintento es idéntico (misma llave y contenido) aunque en medio se guardó otro cambio, y no hay aviso.
  - Un rechazo no hace avanzar la versión: el siguiente sale con la versión capturada y también se rechaza.
  - Al quitar a propósito cada pieza (la cadena, la repetición del envío, el «solo lo aceptado»), fallan 3, 1 y 1 de estas pruebas.
  - Lint y tipos sin errores; 55 suites y 735 pruebas en verde.
- **En el HONOR**, solo con `cifrada2` recompilada desde c57 (SHA-256 `78d1991e…581e`), `dev` y datos ficticios. Para elegir el momento entre las dos subidas se usó un proxy temporal fuera del repositorio, entre el `adb reverse` de 8010 y la API. Solo actuaba sobre las subidas de «PRUEBA FORMULARIO FASE 4» y registraba la llave, la versión y un SHA-256 de cada operación, sin encabezados ni tokens.
  - **Aceptado y la app cerrada antes de confirmar.** Con la versión 3, sin conexión, se guardaron 48.10 y después el nombre (el teclado lo dejó en «Prueba Formulario Fase 4B»): dos transacciones.
    - Al reconectar, la API aceptó la primera (`<cliente>:9`, versión 3; el producto pasó a la 4). El proxy retuvo la respuesta y se cerró la app a la fuerza.
    - Al abrirla, se repitió `<cliente>:9` con el mismo contenido (mismo SHA-256) y la API lo reconoció. Después salió el nombre (`<cliente>:11`) con la versión 4 (capturada 3, más uno) y se aceptó.
    - Sin aviso. API: 48.10, nombre «…4B», producto en la versión 5, una llave por operación y 18 activos. HONOR: lo mismo, con la cola vacía.
  - **Edición web entre los dos envíos.** Sin conexión se guardaron 48.90 y después el nombre «…4C».
    - La API aceptó la primera (`<cliente>:13`, versión 5). La segunda (`<cliente>:15`, encadenada a la versión 6) recibió 503 del proxy 18 veces seguidas, siempre con el mismo contenido.
    - Mientras tanto, la web guardó 49.50 (producto en la versión 7). Al dejar pasar, la API rechazó `<cliente>:15` con `conflicto_version`.
    - El HONOR mostró «Un cambio que hiciste sin conexión se descartó: otra persona cambió ese registro antes. Quedó guardada su versión.» y bajó 49.50 con el nombre «…4B». La confirmación siguió en 5 → 5: el rechazo no la avanzó.
    - La web muestra «Prueba Formulario Fase 4B» y $49.50.
  - La app principal conserva su instalación (11:46:01) y sus bases; mientras duró la prueba, su API pasó por el proxy. Se cerraron la sesión web, el Chrome de prueba con su perfil y el proxy. `cifrada2` quedó detenida y los cuatro `adb reverse` volvieron a sus puertos. «PRUEBA FORMULARIO FASE 4» quedó en `dev` como «Prueba Formulario Fase 4B», 49.50.

**Rendimiento con y sin cifrado en una Galaxy Tab A7 Lite (2026-12-21):**

- **Equipo y datos.** Samsung Galaxy Tab A7 Lite (SM-T220, Android 14, arm64-v8a), por USB con `adb reverse` a la API, PowerSync y el emulador de Firebase de `dev`. Cuenta `prueba@example.com` (Papelería Josué, datos ficticios), el mismo conjunto en todas las mediciones: 374 filas en la primera descarga y 18 productos activos. Nadie cambió `dev` durante la prueba.
- **Dos compilaciones aisladas del mismo código** (copia c57, con el mismo paquete `com.mitsu.companion.cifrada2`), instaladas una después de la otra en la misma tablet. Solo cambian `"op-sqlite": { "sqlcipher" }` y `EXPO_PUBLIC_LOCAL_DB_ENCRYPTION`:
  - **A, cifrada:** SQLCipher 4.19.0 con OpenSSL y la base cifrada con su llave en SecureStore.
  - **B, en claro:** el SQLite de op-sqlite, sin cifrado.
  - Las dos son release **depurables**, con el JS dentro, como las demás compilaciones de prueba. Los tiempos absolutos no son los de una compilación de producción; la comparación sí vale, porque las dos comparten esa condición.
  - Se compararon los bundles de JS: son distintos entre A y B y repiten el de su configuración. En la tablet, A registró `cifrado=true` y `cipher_version` 4.19.0, y B `cifrado=false`.
- **Cómo se midió.** Solo en la copia c57 se agregaron marcas de tiempo `PRUEBA57T` alrededor de `openDatabase`, iguales en A y en B. Marcan el inicio, la base lista, la primera lectura del catálogo y el fin de la primera descarga (`waitForFirstSync`). El código del repositorio no cambió. Todos los tiempos salen del reloj de la tablet (logcat y `date` justo antes de `am start -W`).
  - **Descarga inicial:** datos y sesión borrados (`pm clear`), arranque en frío y entrada con la cuenta del emulador. Se mide de «base lista» a «descarga completa», e incluye pedir el token, conectar con PowerSync y guardar las 374 filas.
  - **Reapertura en frío:** con los datos ya descargados y la sesión abierta, se cierra la app a la fuerza y se abre. Se mide desde `am start` hasta que la base local abrió y la consulta del catálogo devolvió los 18 productos. **No es el tiempo hasta que el catálogo se pinta en pantalla:** la app abre en Inicio, y la lista de productos no se midió.
  - Siete mediciones de cada tipo en cada compilación, más una de calentamiento que no cuenta.
- **Resultados** (milisegundos; mediana y rango de 7 mediciones):

| Medición | A, cifrada | B, en claro | Diferencia |
| --- | --- | --- | --- |
| Abrir una base nueva (crear la llave y abrir) | 1815 (1769–1996) | 190 (178–230) | +1625 |
| Descarga inicial (base lista → descarga completa) | 631 (595–651) | 638 (594–667) | sin diferencia |
| Base nueva más descarga | 2458 (2376–2635) | 831 (816–845) | +1627 |
| Reapertura: abrir la base existente | 1720 (1690–1761) | 190 (152–233) | +1530 |
| Reapertura: `am start` → base lista | 7909 (7800–8016) | 6402 (6327–6630) | +1507 (+24 %) |
| Reapertura: `am start` → catálogo local leído | 7911 (7803–8020) | 6425 (6341–6646) | +1486 (+23 %) |
| Primer cuadro de la app (`am start -W`), reapertura | 2653 (2628–2716) | 2667 (2640–2734) | sin diferencia |

- **Tamaño del APK** (arm64-v8a, empaquetado desde cero para que no queden huecos del empaquetado incremental):
  - A: 43 427 991 bytes (SHA-256 `fdf27bdb…5f85`).
  - B: 38 365 263 bytes (SHA-256 `82f64965…9940`).
  - A pesa 5 062 728 bytes más (+13,2 %). Casi todo es `libcrypto.so` de OpenSSL (4 978 952 bytes, que B no trae), más `libop-sqlite.so` (1 676 536 frente a 1 601 064).
  - Una compilación incremental anterior había dado tamaños casi iguales, porque el empaquetado conservaba el espacio de los archivos quitados. Esa cifra se descartó.
- **Lectura.**
  - El cifrado no cambia la descarga ni el arranque nativo. El costo está en abrir la base: unos 1,5 s más cada vez que se abre, nueva o existente.
  - Hipótesis sin comprobar: la llave son 64 caracteres hexadecimales y op-sqlite la entrega a `sqlite3_key_v2` como contraseña, no como llave cruda (`x'…'`). Así, SQLCipher deriva la llave con PBKDF2 (256 000 iteraciones por defecto) en cada conexión que abre PowerSync. *(Comprobada el mismo día: ver «Formato de la llave» abajo.)*
  - Probar la llave cruda es una medición pendiente. Cambiaría el formato de las bases ya cifradas en las compilaciones de prueba, que tendrían que crearse de nuevo.
- **Límites.** Son compilaciones de prueba depurables, en una sola tablet y con un conjunto de datos pequeño (374 filas). Con un catálogo grande, la descarga y las consultas pesarán más que la apertura. Para cerrar la 5.7 faltan las mismas cifras con una compilación no depurable y con más datos.
- **Evidencia y estado.**
  - Las dos compilaciones quedaron fuera del repositorio, en `%LOCALAPPDATA%\COMPANION\apk` (`…57f-medicion-cifrada…` y `…57f-medicion-clara…`). Las mediciones están en `c57\prueba57\mediciones-tablet-2026-12-21.csv`.
  - Al terminar, la tablet volvió a la `cifrada2` 57e, sin datos ni sesión.
  - La instalación principal no se tocó; en la tablet no está instalada.

**Formato de la llave: contraseña frente a llave cruda, en la misma tablet (2026-12-21):**

- **Qué se comparó.** Dos bases cifradas nuevas e independientes, en la misma Galaxy Tab A7 Lite, con la misma cuenta y los mismos datos ficticios de `dev` (374 filas, 18 productos):
  - **Actual:** la llave va como hoy, 64 caracteres hexadecimales que SQLCipher toma como contraseña.
  - **Cruda:** la misma clase de llave con el formato de llave cruda de SQLCipher, `x'<64 hex>'`.
  - En las dos, la llave son 32 bytes aleatorios de `expo-crypto`, guardados en SecureStore por el mismo `resolveEncryption` de la app. Cada base tiene su propio archivo (`…_k57actual.db` y `…_k57cruda.db`) y su propia entrada en SecureStore.
- **Una sola compilación** (copia c57, 57g, release depurable, SQLCipher 4.19.0; 43 432 675 bytes, SHA-256 `90aadcf0…55b0`), así que las dos variantes tienen las mismas versiones y la misma configuración. La variante se elige en la tablet con un archivo de la copia de prueba (`files/prueba57k.txt`, escrito con `run-as`). Solo la copia c57 lleva ese cambio y las marcas `PRUEBA57K`; ninguna marca registra la llave ni parte de ella. El código del repositorio no cambió.
- **Cómo pasa por PowerSync y op-sqlite.** PowerSync abre 6 conexiones a la base (una de escritura y cinco de lectura), y op-sqlite entrega la cadena tal cual a `sqlite3_key_v2` en cada una. SQLCipher reconoce `x'…'` al derivar la llave, así que el formato crudo pasa sin cambios en ninguna de las dos librerías. No se atoró en ningún punto.
- **Cómo se midió.** Siete reaperturas en frío por variante (cierre forzado y `am start`), alternando las variantes en cada ronda y con una ronda de calentamiento que no cuenta. Se midió por separado, con `performance.now()` en la app:
  - **Lectura de SecureStore:** la llamada a `resolveEncryption`, que en una reapertura solo lee la llave de SecureStore.
  - **Apertura e inicialización de PowerSync:** `new PowerSyncDatabase` más `init()`, hasta tener las 6 conexiones con su llave.
- **Resultados** (milisegundos; mediana y rango de 7 mediciones por variante):

| Medición | Actual (contraseña) | Cruda (`x'…'`) | Diferencia |
| --- | --- | --- | --- |
| Lectura de SecureStore | 44 (37–46) | 46 (38–52) | sin diferencia |
| Apertura e inicialización de PowerSync | 1640 (1622–1818) | 164 (150–180) | −1476 (−90 %) |
| `am start` → base abierta y catálogo local leído | 9004 (8878–9164) | 7493 (7345–7741) | −1511 (−17 %) |
| Primer cuadro de la app (`am start -W`) | 2654 (2641–2875) | 2644 (2637–2669) | sin diferencia |

  - En la primera apertura de cada base (una medición por variante, solo de referencia), PowerSync tardó 1657 ms con la llave actual y 241 ms con la cruda. Las dos descargaron completas las 374 filas.
  - La apertura con llave cruda (164 ms) quedó al nivel de la base en claro de la medición anterior (190 ms). El 1,5 s era la derivación de la contraseña en cada conexión, como suponía la hipótesis. La marca de «base abierta» de esta prueba va después de leer el catálogo y `cipher_version`, así que su total no se compara con el de la tabla anterior.
- **Comprobaciones de la base con llave cruda**, sin imprimir llaves:
  - **Sin conexión:** con el modo avión activo y sin los `adb reverse`, la app reabrió la base con su llave guardada, leyó los 18 productos (`conectada=false`) y mostró el catálogo («18 en total»).
  - **Llave incorrecta:** 32 bytes aleatorios nuevos en formato crudo, no guardados. SQLCipher respondió «hmac check failed for pgno=1» y «file is not a database» en 30 ms, y la app mostró «No se pudieron abrir tus datos… El archivo se conserva sin cambios». Un primer intento no dejó marca: la tablet mostró Ajustes en vez de la app, sin registro de fallo, y no cuenta. El segundo intento salió como se describe.
  - **La llave correcta en el otro formato:** la llave guardada, entregada como contraseña, también fue rechazada («file is not a database»).
  - Después de los rechazos, la base cruda volvió a abrir con su llave y sus 18 productos, y la base con la llave actual también.
- **Qué implicaría para las bases ya cifradas.**
  - Los dos formatos dan llaves de cifrado distintas a partir de los mismos 32 bytes. Una base cruda no abre con su llave como contraseña (comprobado arriba). Por lo mismo, una base ya cifrada con el formato actual no abriría con `x'…'` (no se probó en esa dirección). Si se cambia el formato sin más, cada base cifrada que ya existe quedaría en la pantalla de «No se pudieron abrir tus datos», con el archivo intacto pero inaccesible.
  - Hoy solo hay bases cifradas en las compilaciones de prueba (`cifrada2`), porque la instalación principal no cifra. Cambiar de formato antes de activar el cifrado en la instalación principal no afecta a ningún dato real.
  - Para las bases de prueba que ya existen hay tres caminos, ninguno probado:
    1. Guardar el formato junto a la llave y abrir las bases viejas como contraseña y las nuevas como llave cruda.
    2. Volver a cifrar una vez cada base vieja: abrirla con la contraseña y aplicar `PRAGMA rekey` con la llave cruda. Reescribe toda la base y habría que probar qué pasa si se interrumpe.
    3. Crearlas de nuevo, solo con la cola vacía.
  - **Seguridad.** PBKDF2 existe para que adivinar contraseñas humanas sea lento. Con una llave de 32 bytes aleatorios del generador del sistema no aporta protección, así que la llave cruda no la debilita. Esto es razonamiento, no una medición.
- **Evidencia y estado.**
  - APK en `%LOCALAPPDATA%\COMPANION\apk\app-release-cifrada2-57g-formato-llave-2026-12-21.apk`. Mediciones en `c57\prueba57\mediciones-formato-llave-2026-12-21.csv`, con capturas de la base sin conexión y de la llave incorrecta. El `database.ts` anterior de c57 está en `c57\prueba57\database-57f.ts`.
  - Al terminar, el modo avión y los tres `adb reverse` (8010, 8080, 9099) quedaron como estaban.
  - La tablet volvió a la `cifrada2` 57e, instalada encima para no borrar datos. Conserva las dos bases de prueba, sus llaves y la sesión de la cuenta ficticia. La 57e no abre esas bases, porque no lee el archivo de variante.
  - La instalación principal no se tocó.

**Los dos formatos juntos, en la copia c57 (2026-12-21, solo `dev`):**

- **Qué cambió**, solo en `databaseKey.ts` de la copia c57 (compilación 57h, release depurable, SQLCipher 4.19.0; 43 428 395 bytes, SHA-256 `5473cbe0…8d87`):
  - **Una base nueva** recibe los mismos 32 bytes aleatorios de `expo-crypto`. En su única entrada de SecureStore se guarda el valor exacto que recibe SQLCipher, en formato crudo: `x'<64 hex>'`.
  - **Una base existente** usa su entrada tal como se guardó. Las de antes son 64 caracteres hexadecimales y SQLCipher las sigue tomando como contraseña. No se reescribe ninguna entrada ni se vuelve a cifrar ninguna base (sin `rekey`).
  - **El mismo valor** va a PowerSync (`sqliteOptions.encryptionKey`) y a la ruta que abre el archivo directamente con op-sqlite: el borrado al cerrar sesión. `database.ts` ya lo pasaba tal cual y no cambió. La otra ruta directa, la que mira si el archivo existe, no usa llave.
  - **Una entrada inválida** (vacía, con otro texto, corta, en mayúsculas, cruda sin cerrar o con `X`) no abre la base ni se reemplaza. La base y su cola se conservan y la app muestra el estado de error de siempre («No se pudieron abrir tus datos…»).
  - El diagnóstico de c57 registra solo el formato (`formato=cruda` o `formato=anterior`), nunca el valor.
- **Pruebas automáticas en c57:** 57 de 57 en `src/core/sync`, con `tsc` y ESLint limpios. Cubren:
  - la llave cruda de una base nueva, guardada en una sola escritura;
  - el uso tal cual de una entrada cruda y de una del formato anterior;
  - seis entradas inválidas que quedan bloqueadas sin mirar el archivo, sin crear otra llave y sin tocar la entrada.
  - Al empezar, `sync.test.ts`, `upload.test.ts` y `databaseKey.test.ts` de c57 estaban atrasados frente a su código, que es el mismo del repositorio. Se copiaron del repositorio antes de cambiar nada.
- **En la tablet**, con la cuenta ficticia, bases separadas y una a la vez:
  1. **Base del formato anterior con una operación pendiente.**
     - La creó la `cifrada2` 57e con su propio código, con la llave de 64 hex.
     - Con la 57e recién abierta sin conexión (modo avión y sin `adb reverse`), se cambió el precio de «Prueba Formulario Fase 4B» a 52.75. La cola quedó con 2 operaciones (producto y presentación).
     - Encima se instaló la 57h. Abrió en frío y sin conexión la misma base con `formato=anterior`: 18 productos, cola 2, `conectada=false`.
     - Al reconectar, la cola subió y quedó en 0. En `dev`, el producto pasó a la versión 9 con 52.75, y la unidad de medida se conservó (1).
  2. **Cierre de sesión de esa base**, con la cola vacía. Se borraron el archivo y la entrada (`formato=anterior`), por la ruta que abre el archivo directamente. Al volver a entrar, la app no encontró llave, miró el archivo (ausente) y creó otra.
  3. **Base nueva con llave cruda.**
     - Se creó con `formato=cruda` y descargó las 374 filas.
     - Reabrió en frío dos veces con sus 18 productos; abrir la base tomó unos 210–240 ms.
     - Al cerrar sesión se borraron el archivo y la entrada (`formato=cruda`).
  - Las dos bases de la 57g (`…_k57actual` y `…_k57cruda`) quedaron idénticas, comparando listado y SHA-256 antes y después.
- **Rendimiento:** se reutilizan las cifras ya medidas, porque cada formato abre como en la prueba anterior: 1640 ms con contraseña y 164 ms con llave cruda.
- **Hallazgos de la prueba**, ajenos al formato de la llave:
  - Quitar un `adb reverse` no corta las conexiones que ya están abiertas. Un primer guardado hecho con la app ya abierta subió al instante (precio 51.25). Para probar sin conexión hay que abrir la app después de cortar.
  - Sin conexión y tras un arranque en frío, el formulario de producto muestra «Unidad de medida» sin opciones, y el detalle muestra «—». El guardado subió con la unidad intacta, pero la lista de unidades no está disponible sin conexión. Queda como pendiente aparte.
- **Qué faltaría para llevarlo al repositorio:**
  - La decisión del propietario de adoptar la llave cruda para las bases nuevas.
  - Pasar el cambio de `databaseKey.ts` y sus pruebas, sin tocar `database.ts`, y correr las pruebas, ESLint, `tsc` y Prettier del repositorio.
  - Actualizar este ADR (propuesta y consecuencias) y `docs/dependencias.md` si hiciera falta. No hay dependencias nuevas.
  - Repetir la comprobación en la tablet con una compilación del repositorio, no de c57.
  - Probar en el teléfono una entrada inválida: hoy solo la cubren pruebas automáticas.
  - Ninguna base de prueba ya cifrada se pierde: siguen abriendo con su entrada. Por eso no hace falta `rekey` ni migración, y la instalación principal no cambia, porque no cifra.
- **Estado.**
  - APK en `%LOCALAPPDATA%\COMPANION\apk\app-release-cifrada2-57h-dos-formatos-2026-12-21.apk`. Evidencia (capturas y huellas de las bases de la 57g) en `c57\prueba57`. Los archivos de la 57g quedaron guardados ahí como `.txt`.
  - La tablet volvió a la `cifrada2` 57e, sin sesión, con las dos bases de la 57g. El modo avión y los tres `adb reverse` quedaron como estaban.
  - En `dev`, «Prueba Formulario Fase 4B» quedó en 52.75. La instalación principal no se tocó.

**Integración en companion-app y comprobación con un APK del repositorio (2026-12-21; commit local `0d5a838`, sin push):**

- **Qué se integró.** El diff de la 57h, tal cual, sobre los cambios de sincronización que entonces no tenían commit, en `src/core/sync/databaseKey.ts` y `databaseKey.test.ts`. `database.ts` no cambió. También se ajustó una prueba de `databaseFile.test.ts`, que no existía en c57: esperaba una llave nueva de 64 caracteres y ahora espera `x'<64 hex>'`.
  - Esos tres archivos, y solo esos, quedaron en el commit local `0d5a838` de companion-app («ADD: usar llave cruda en bases cifradas nuevas de Android», 2026-12-21), autorizado por el propietario. El `pre-commit` corrió ESLint, Prettier y `tsc` sin errores. Sin push.
  - El cifrado sigue apagado por defecto. `EXPO_PUBLIC_LOCAL_DB_ENCRYPTION` vacía en `.env.dev.example`, solo se acepta en `dev`, y el `package.json` del repositorio no trae `"op-sqlite": { "sqlcipher" }`. La instalación principal no cifra.
  - Las bases nuevas guardan la llave cruda y las existentes usan su entrada tal como está. Una entrada inválida se conserva junto con la base, sin generar otra llave.
- **Pruebas del repositorio:** `npm run lint` (ESLint y Prettier) y `npm run typecheck` sin errores. La suite completa pasó: 742 de 742 en 55 suites.
- **APK aislado desde el repositorio (57r).** Se compiló en la copia c57 con `src/`, `package.json` y `package-lock.json` copiados del repositorio. Solo cambia lo necesario para la compilación aislada: `"op-sqlite": { "sqlcipher": true }`, el proyecto Android con el paquete `com.mitsu.companion.cifrada2` y `EXPO_PUBLIC_LOCAL_DB_ENCRYPTION=sqlcipher`.
  - El bundle no trae ninguna marca de diagnóstico `PRUEBA57`. Release depurable, SQLCipher 4.19.0; 43 422 251 bytes, SHA-256 `ec189e0a…6eea`.
  - Lo que tenía c57 antes quedó archivado en `c57\prueba57\c57-57h-src-y-config.tar`.
- **Cómo se vio sin marcas.** El APK no registra nada, así que el formato de cada entrada se leyó del archivo de SecureStore (`shared_prefs/SecureStore.xml`, con `run-as`) por la longitud del texto plano: la del cifrado menos la etiqueta GCM. 67 bytes es la llave cruda y 64 la anterior. No se descifró ni se imprimió ningún valor.
- **Apertura de control.** Con la cuenta ficticia, la base nueva guardó su entrada en formato crudo (67 bytes), descargó y mostró «18 en total» en Productos.
- **Entrada inválida con una operación pendiente**, en la base desechable:
  1. Con la app recién abierta sin conexión (modo avión y sin `adb reverse`), se cambió el precio de «Prueba Formulario Fase 4B» a 53.50. En `dev` seguía en 52.75.
  2. Con la app cerrada, se respaldó `SecureStore.xml` en el propio dispositivo y se tomó la huella SHA-256 de la base (`.db`, `-wal`, `-shm`).
  3. **La entrada inválida.** En la entrada de la llave se copió el contenido cifrado de la entrada de sesión. expo-secure-store cifra cada entrada con AES-GCM sin atarla a su nombre, así que la app la descifra sin error y obtiene un texto de 2562 bytes que no es llave. La copia se hizo en el dispositivo y no se imprimió ningún valor.
  4. Al abrirla, la app mostró «No se pudieron abrir tus datos en este dispositivo… El archivo se conserva sin cambios».
     - Al cerrarla, la base y SecureStore tenían la misma huella que antes del error: el archivo se conservó, la entrada inválida siguió ahí y no se creó otra llave.
     - Sin marcas no se distingue en el registro esta rama de un fallo al leer SecureStore, porque las dos muestran la misma pantalla. Pero la entrada se descifra igual que la sesión, que la app lee sin problema, así que la rama es la de una entrada inválida.
  5. **Restaurada la entrada original** desde el respaldo (misma huella que antes), la base abrió sin conexión y mostró 53.50.
     - Al reconectar, la operación subió: en `dev` el producto pasó a la versión 10 con 53.50 y la unidad intacta (1).
  6. Al cerrar sesión con la cola vacía se borraron la base desechable, su llave y la sesión. El respaldo temporal de SecureStore se borró del dispositivo.
- **Lo que no se repitió:** la reapertura de una base del formato anterior y su cierre de sesión ya se comprobaron con la 57h, con el mismo `databaseKey.ts`. Las cifras de rendimiento son las ya medidas.
- **Estado.**
  - APK en `%LOCALAPPDATA%\COMPANION\apk\app-release-cifrada2-57r-repositorio-2026-12-21.apk`. Capturas en `c57\prueba57`.
  - La tablet volvió a la `cifrada2` 57e, sin sesión. Las dos bases de la 57g quedaron idénticas (listado y SHA-256). El modo avión y los tres `adb reverse` quedaron como estaban.
  - En `dev`, «Prueba Formulario Fase 4B» quedó en 53.50.
  - No se tocó la instalación principal ni el formulario de unidades. Sin migraciones, `rekey`, commit ni push.

**Inactivación vencida en `/sync/upload/` (2026-12-21; commit local `7983ae4` de companion-api, sin push):**

- **El caso.** Un dispositivo encola una inactivación cuando el registro está en la versión N. Otro guarda una edición y la versión sube. Después, el primero sube su inactivación con N.
- **Qué pasaba.** La API la aceptaba e inactivaba el registro recién editado. La ruta mandaba la inactivación directo al servicio sin mirar la `version`, aunque la app ya la envía (`{ version }`). Solo las ediciones la comprobaban.
- **El arreglo.**
  - `modules/sync/services.py`: si la inactivación trae `version`, se valida igual que al editar y se comprueba con el registro bloqueado, antes de las reglas del recurso. Si ya no es la vigente, responde `conflicto_version` con el registro como quedó en `current`, y el registro sigue activo con la edición más reciente.
  - `common/services.py`: el bloqueo con comprobación de versión que ya tenía `update` (`select_for_update`) pasó a un método `lock`, y `update` lo usa. No hay lógica nueva.
  - `modules/sync/serializers.py`: solo la descripción del `payload`.
- **Qué se probó, y cómo.** Solo con pruebas automáticas y datos ficticios de la suite, en `modules/sync/tests/test_sync.py`. El orden probado es **edición → inactivación**: la edición ya está guardada cuando llega la inactivación vencida. No hay una prueba con dos transacciones simultáneas ni se probó en un dispositivo.

| Caso | Resultado |
| --- | --- |
| Inactivación con la versión N después de una edición (marca) | `conflicto_version`; sigue activa, con la edición y su versión. Reenviada con la misma llave, sigue rechazada |
| Lo mismo en un producto cuyo formulario cambió un precio | `conflicto_version`; sigue activo con el precio nuevo |
| Inactivación con la versión vigente | Aceptada; queda inactiva y la versión sube una vez |
| Categoría en uso, con la versión vigente | `categoria_en_uso`, sin `current`; sigue activa |
| Categoría en uso y además vencida | `conflicto_version`: la versión se revisa primero |
| Sin `version`, o con `version: null` | Aceptada como antes, aunque otro haya editado |
| `version` que no es un número | `datos_invalidos` en el campo `version`; sigue activa |

  - Antes del arreglo fallaban cuatro de estas pruebas: las dos vencidas, el orden frente a `categoria_en_uso` y la versión no numérica.
  - La versión no numérica es el único cambio de comportamiento fuera del caso: antes se ignoraba y ahora se rechaza, igual que en una edición. La app siempre manda un número o `null`.
  - Suite completa de companion-api: 456 de 456. `ruff check`, `ruff format --check` y `mypy` sin errores.
- **Contrato OpenAPI.** `docs/openapi.yaml` se regeneró con el comando del CI (`manage.py spectacular --file docs/openapi.yaml --validate`).
  - El diff es una sola descripción, la de `UploadOperationRequest`. Las 68 rutas y los 113 esquemas se conservan, y todo lo que no es descripción (campos, tipos, rutas) es idéntico al de antes.
  - Una segunda generación dejó el archivo idéntico.
  - En companion-app, `src/core/api/schema.ts` se genera de este contrato y conserva la descripción anterior en un comentario. En esa tarea no se regeneró. Después se regeneró con `npm run api:types` y el diff fue solo ese comentario; va en el commit local `1893685` de companion-app.

**Commits locales del 2026-12-21 (ninguno publicado):**

| Repositorio | Commit | Contenido |
| --- | --- | --- |
| companion-api | `753e8dd` | FIX: la versión del producto sube una vez por cada guardado aceptado (conflicto en las presentaciones) |
| companion-api | `7983ae4` | FIX: la inactivación sin conexión con una versión vencida se rechaza, con el contrato OpenAPI al día |
| companion-app | `0d5a838` | ADD: llave cruda en las bases cifradas nuevas de Android |
| companion-app | `1893685` | FIX: la cola encadena las versiones de los guardados seguidos sin conexión, con `schema.ts` regenerado |

- `753e8dd` se probó en su estado intermedio, sin el arreglo de la inactivación: 110 de 110 en las pruebas de sincronización y catálogo (27 de sincronización), con ruff y mypy sin errores y el contrato regenerado idéntico al publicado.
- Con `7983ae4`, la suite completa de companion-api pasó: 456 de 456. Con `1893685`, la de companion-app: 742 de 742 en 55 suites; el `pre-commit` corrió ESLint, Prettier y `tsc` sin errores.
- Este ADR y el README de companion-app van en un commit de documentación propio en cada repositorio.
- Quedan fuera de todo commit `scripts/` en los dos repositorios y `docs/entorno-local.md` en companion-api.

**Publicación de esos commits (2026-12-21):**

- Antes de publicar, `origin/main` seguía en el padre del primer commit de cada repositorio (`c9dfb3d` en companion-api y `8ee9345` en companion-app).
- **companion-api:** `origin/main` quedó en `142c799cc6ff8e946806a9b5f4824601412013f4`, que incluye `753e8dd` y `7983ae4`. Su CI pasó, con el paso «Contrato OpenAPI al día»: <https://github.com/AltairFer2/companion-api/actions/runs/50867413970>.
- **companion-app:** se publicó después, con el CI de la API ya en verde. `origin/main` quedó en `b600869bd900467bd1290479400763082d3ce07f`, que incluye `0d5a838` y `1893685`. Su CI pasó: <https://github.com/AltairFer2/companion-app/actions/runs/50868006797>.
- Los bloques de arriba dicen «commit local» y «sin push» porque describen cada sesión en su momento. El estado vigente es este: los seis commits están publicados.

**Unidades de medida al abrir sin conexión (2026-12-21; companion-app, sin commit):**

- Es el hallazgo de la prueba de los dos formatos de llave: tras un arranque en frío sin conexión, el formulario de producto no ofrecía unidades. No depende del cifrado. Se reprodujo con el código publicado (APK 57r) y una sesión nueva: el detalle mostraba «—» y el formulario «No hay opciones».
- **Causa.** Las unidades salen de `/catalogs/`, que la app solo tenía en memoria.
- **Arreglo.** La app guarda las unidades, que son públicas, con `expo-secure-store` en una entrada por entorno (`companion_<entorno>_units`), en cuanto las baja al entrar. Mientras la API no contesta usa esa copia; cuando contesta, usa lo que llegó y renueva la copia. Sin copia, el formulario no ofrece opciones y conserva la unidad que ya tenía el producto. Sin dependencia nueva ni migración; la API no cambió.
- **Pruebas.** Suite de companion-app: 760 de 760 en 58 suites, con lint y tipos sin errores.
- **En la Galaxy Tab A7 Lite** (APK 57u del repositorio, paquete `cifrada2`, base cifrada nueva): con solo iniciar sesión apareció la entrada de unidades; tras reiniciar sin red, el detalle mostró «Pieza» y el formulario ofreció las ocho unidades y dejó elegir otra, sin peticiones a la API; al reconectar volvió a pedir `/catalogs/`. Las dos bases de la prueba de formato quedaron idénticas.
- **Reconexión con el formulario abierto** (después, el mismo día; solo pruebas automáticas, sin repetirlo en la tablet): si la descarga de catálogos falló por abrir sin red, la app la repite cuando la sincronización avisa que volvió la conexión, sin esperar a otra pantalla. La regresión fallaba antes del cambio y pasa con él: aparecen las unidades vigentes, la copia se renueva y el formulario conserva la unidad elegida. Suite: 761 de 761.
- **Reconexión estando en Inicio** (después, el mismo día; solo pruebas automáticas): la petición de catálogos que la app hace al entrar ahora va dentro de `SyncProvider`, para recibir esa misma señal. Quien abre sin red y sin copia y se queda en Inicio baja las unidades al volver la conexión, con una sola petición más, y la copia queda guardada. La regresión fallaba antes del cambio y pasa con él. Suite: 762 de 762 en 59 suites. Ninguno de los dos casos de reconexión se probó en la tablet: el APK 57u es anterior a ambos. Se probaron después, con el APK 57v (abajo).
- **Los dos casos de reconexión en la Galaxy Tab A7 Lite** (después, el mismo día; sin cambios funcionales). APK aislado del árbol actual, 57v, con un paquete propio (`com.mitsu.companion.reconexion`) para no tocar `cifrada2`: `app-release-reconexion-57v-2026-12-21.apk`, SHA-256 `bccb44b52181cbec23524d956f5aa6f2b46903b295c12f5f49e310c2741cbced`. Sesión ficticia de `dev` con una base cifrada nueva; «sin red» fue quitar el acceso de la tablet a la API y a PowerSync, y las peticiones se contaron en el registro de la API.
  - **En Inicio y sin copia de unidades:** apertura en frío sin los dos servicios; ninguna petición llegó a la API y no se creó la copia. Al restablecerlos, sin salir de Inicio, llegó una sola `GET /catalogs/` (después de renovar la sesión y pedir el token de sincronización) y la copia quedó guardada. 25 s después seguía siendo una sola.
  - **Con el formulario abierto y la copia ya guardada:** sin los dos servicios, el formulario de producto ofreció las unidades de la copia y se eligió «Caja». Al restablecerlos con el formulario abierto llegó una `GET /catalogs/` y la selección se conservó. El catálogo de `dev` no cambió entre una y otra, así que las opciones son las mismas: el cambio de nombres y opciones lo cubre la regresión automática.
  - No se guardó nada en el servidor. Al cerrar la sesión de prueba se borraron su base y su llave. Las dos bases de la prueba de formato, en `cifrada2`, quedaron idénticas.
- El detalle está en la bitácora del README de companion-app.

**Rendimiento con APK no depurables y un catálogo de 1 000 productos (2026-12-21):**

- **Qué se comparó.** Dos APK aislados del commit `9bb1783` de companion-app, hechos en la copia c57 con su `src/`, `app/` y `package-lock.json` idénticos a ese commit: release, **no depurables** (`debuggable false`; `aapt2` no reporta `application-debuggable`), solo arm64-v8a y con la misma configuración de compilación. Entre una y otra solo cambian `"op-sqlite": { "sqlcipher": true }` y `EXPO_PUBLIC_LOCAL_DB_ENCRYPTION=sqlcipher`, más el paquete y la etiqueta, para instalarlas juntas en la tablet sin tocar `cifrada2` ni `reconexion`:
  - **Cifrada** (SQLCipher con llave cruda, la que el código crea para una base nueva): `app-release-m57cifrada-57w-2026-12-21.apk`, paquete `com.mitsu.companion.m57cifrada`, 40 118 041 bytes, SHA-256 `79892795b548e976c0770d608015170c4bf8431e9bb444a325ef504724b699b5`.
  - **En claro:** `app-release-m57clara-57w-2026-12-21.apk`, paquete `com.mitsu.companion.m57clara`, 35 055 313 bytes, SHA-256 `12ad5d12d06c0483703338bfbac7580e081133a91e45a10877c55e789b4a2e15`.
- **Tamaño.** La cifrada pesa 5 062 728 bytes más (+14,4 %), la misma diferencia que entre las compilaciones depurables. Sale de `libcrypto.so` (4 978 952 bytes, que la variante en claro no trae) y de `libop-sqlite.so` (1 676 536 frente a 1 601 064). El resto del contenido coincide en nombres y tamaños, salvo el manifiesto (el nombre del paquete); el JS pesa lo mismo en las dos (5 241 964 bytes) y difiere por la variable.
- **Datos.** El mismo negocio ficticio de `dev` (Papelería Josué, `prueba@example.com`). A sus 18 productos se sumaron 982 ficticios, «PRUEBA VOLUMEN 0001» a «0982», creados por la API con una a tres presentaciones cada uno. Volumen real: **1 000 productos activos, 1 982 presentaciones**, 1 000 impuestos de producto, 14 categorías y 25 marcas; 4 302 filas activas en las reglas de sincronización (274 de catálogos y 4 028 del negocio; ventas, 0). En cada primera descarga PowerSync registró 4 344 operaciones (4 343 altas y 1 baja) y 3,30 MB de datos, 346 kB comprimidos. Los 982 productos siguen activos en `dev`.
- **Cómo se midió.** El código es el del repositorio, sin marcas de tiempo, y un APK no depurable no deja leer su carpeta. Por eso los tiempos salen de una grabación de la pantalla (`screenrecord`), leída cuadro por cuadro con ffmpeg. **Todos son aproximados:** un instante es el primer cuadro en que algo se ve, la resolución es la separación entre cuadros (unos 17 a 50 ms mientras la pantalla cambia) y la grabación corre igual en las dos variantes. El recorrido lo hace un guion con los mismos toques y las mismas esperas; las variantes se intercalaron, alternando cuál iba primero. Diez muestras por variante en cada medición, más una de calentamiento que no cuenta.
  - **Primera sincronización.** Datos borrados (`pm clear`: base y llave nuevas en cada muestra), abrir la app, tocar «Continuar con Google» y entrar de inmediato a la lista de productos, que aparece vacía («0 en total»). Se mide desde que el botón de acceso reacciona hasta que aparecen las categorías (el primer dato sincronizado que se ve) y hasta que aparecen los mosaicos con «1000 en total». Incluye la entrada con el emulador de Firebase, crear la llave y la base, pedir el token, y bajar y guardar las 4 344 operaciones: no es el tiempo de la descarga sola. En las 20 muestras la lista vacía llevaba al menos 1,0 s en pantalla cuando llegaron los datos, así que la navegación no limita la medida.
  - **Arranque en frío.** Con la sesión abierta y los datos ya en la tablet: cerrar la app a la fuerza, abrirla y tocar «Productos» a los 8 s. Se mide desde el primer cuadro en que la app cubre el escritorio hasta Inicio completo (Inicio solo se pinta con la llave leída y la base abierta) y desde que la tarjeta reacciona al toque hasta los mosaicos. La suma deja fuera la espera fija entre los dos tramos.
- **Resultados** (milisegundos; mediana y rango de 10 muestras):

| Medición | Cifrada | En claro | Diferencia |
| --- | --- | --- | --- |
| Primera sincronización: acceso → categorías en la lista | 3268 (3130–3743) | 3169 (2906–3570) | +99 (+3 %) |
| Primera sincronización: acceso → productos en pantalla | 3911 (3742–4375) | 3788 (3510–4154) | +123 (+3 %) |
| Primera sincronización: de las categorías a los productos | 632 (518–682) | 617 (567–635) | +15 |
| Primera sincronización: acceso → Inicio (crea la llave y la base) | 1530 (1420–1714) | 1471 (1371–1649) | +59 |
| Arranque en frío: app visible → Inicio completo | 2539 (2477–2740) | 2521 (2387–2570) | +18 |
| Arranque en frío: toque en «Productos» → productos en pantalla | 1182 (1116–1221) | 1123 (1093–1147) | +59 (+5 %) |
| Arranque en frío: suma de los dos tramos | 3721 (3624–3921) | 3624 (3519–3701) | +97 (+3 %) |

- **Lectura.**
  - Con la llave cruda y 1 000 productos, el cifrado cuesta alrededor de 0,1 s tanto en la primera sincronización como en el arranque en frío hasta ver los productos (+3 %). Los rangos de las dos variantes se enciman en todas las filas, y las diferencias de menos de 50 ms no se distinguen con este método.
  - Abrir la base ya no cuesta 1,5 s: llegar a Inicio tarda lo mismo en las dos (+18 ms), frente a los +1,5 s de la medición anterior con la llave como contraseña.
  - La lista de 1 000 productos tarda algo más de un segundo en pintarse tras el toque, cifrada o no; de ese tiempo, unos 0,6 a 0,7 s pasan con «Cargando…» en pantalla cuando ya se ven las categorías. No depende del cifrado.
- **Límites.** Una sola tablet, por USB con `adb reverse` y los servicios en la misma PC: no hay latencia de red real. Al no ser depurables no se comprobó en el dispositivo que la base de la variante cifrada esté cifrada: se apoya en que su APK trae SQLCipher y OpenSSL y en que es la misma receta de las compilaciones 57r y 57v, donde sí se leyó. No se midió la memoria ni la batería.
- **Una primera tanda de sincronización se descartó** por el entorno, no por la app: el PostgreSQL de `dev` (50 conexiones) se llenó con 43 conexiones inactivas del servidor de desarrollo de la API, que respondió 500 y obligó a la app a reintentar a los 10 s en las dos variantes. Se reinició solo ese servidor con `COMPANION_BD_SEGUNDOS_CONEXION=0` y la tanda se repitió completa, sin errores. El código no cambió.
- Al terminar se cerró la sesión de prueba en las dos apps, que siguen instaladas. Las dos bases de la prueba de formato, en `cifrada2`, quedaron idénticas (SHA-256). La instalación principal no se tocó y el cifrado sigue apagado por defecto.

## Propuesta

### Android: llave del dispositivo en el almacén seguro

- La app genera una llave aleatoria de 32 bytes por cada base (persona y negocio) y la guarda con `expo-secure-store`, respaldado por el almacén de llaves de Android, igual que el token de renovación. Desde el 2026-12-21 (commit `0d5a838` de companion-app, publicado ese día), una base nueva guarda en su entrada el valor exacto que recibe SQLCipher, en formato crudo (`x'<64 hex>'`). Una base existente usa su entrada tal como está, y una entrada inválida deja la base bloqueada sin tocarla.
- Con la llave en el dispositivo, la base abre sin conexión: es lo que pide la operación sin internet.
- Al cerrar sesión con la cola vacía se borran la base y su llave. Con cambios sin subir se conservan las dos y la app lo avisa; suben cuando esa persona vuelve a ese negocio.
- Si falta la llave de una base que existe, la base no se abre ni se borra: la app muestra el estado y no sube nada.

### Android: paso de la base actual a una cifrada sin perder la cola

**Revisada el 2026-12-21** contra el código de `9bb1783`, con una sonda del punto de control y con tres pruebas de la vía pública en una copia aislada del servicio (abajo). Ese mismo día se implementó en companion-app, apagada tras una variable y probada solo en aislamiento (ver «Implementación», abajo). La transición se probó con bases ficticias aisladas; no se migraron bases de la instalación principal. La instalación principal no tiene el cambio y la transición no queda autorizada: lo que falta para autorizarla está al final de este apartado.

Hoy cada persona en cada negocio tiene `companion_<entorno>_<negocio>_<persona>.db` en claro, con su cola de cambios sin subir (`ps_crud`). Ni SQLCipher ni PowerSync cifran una base que ya existe: la base cifrada es otro archivo, con otro nombre. Sin la variable del paso, el código no lo hace: con el cifrado activo, una base nueva nace cifrada con el nombre de siempre y un archivo en claro que ya existe se sigue usando en claro.

La propuesta se limita al flujo con conexión. Sin conexión, la app sigue con la base en claro y lo intenta en otra apertura. Usa tres piezas por persona y negocio: la base en claro de hoy; la base cifrada, con otro nombre y su propia llave; y una **marca** en SecureStore con dos valores, `preparando` y `cifrada`. Una base que nació cifrada, como las de hoy, no tiene marca ni la necesita.

**Secuencia.** Corre al abrir, antes de entregar una base a las pantallas: mientras dura, nadie escribe.

1. **Subir la cola de la base en claro** por el flujo habitual. Cada rechazo queda anotado en el dispositivo antes de completar su transacción, porque una cola vacía por sí sola no demuestra que el servidor aceptó todas las operaciones; hoy un rechazo solo deja un aviso pasajero. Con rechazos sin confirmar, la app entrega la base en claro con su aviso y el paso sigue en otra apertura.
2. **Detener la base en claro.** Solo con la cola vacía y sin subida en curso se llama a `disconnect()`. Cuando regresa, se cuenta la cola otra vez y se cierra la base.
3. **Escribir la marca `preparando`** y solo entonces crear la llave y el archivo de la base cifrada.
4. **Descarga propia de la base cifrada.** La cola no se copia. Terminada la descarga inicial, la base cifrada pide un punto de control posterior a la última escritura aceptada y espera a tenerlo aplicado, por la vía pública del SDK (abajo). Como comprobación aparte, cada registro que la base en claro anotó como aceptado debe estar en la cifrada con una versión mayor que la enviada, o ya inactivo.
5. **Verificar la base cifrada.** Se cierra, se relee la llave, se reabre y se comprueba que es de la misma persona, negocio y entorno y que su cola está vacía. Queda anotada como verificada dentro de la propia base.
6. **Cambio de base.** Se confirma que la sesión sigue siendo la misma y se escribe la marca `cifrada`. Desde ese momento solo la base cifrada se entrega para escribir.
7. **Retirar la base en claro** con sus archivos auxiliares. Si falla, se reintenta en cada apertura.

**Si la app se cierra a medias,** la marca decide al abrir, antes de habilitar escrituras:

- **Sin marca y sin base cifrada:** la base en claro sigue activa con su cola, como hoy, y el paso empieza de nuevo.
- **`preparando`:** la base cifrada nunca estuvo activa. Se descartan la base cifrada, su llave y la marca, en ese orden, y sigue la base en claro.
- **`cifrada`:** la base cifrada es la activa. Lo que quede de la base en claro se retira.

**Marca ausente con la base cifrada presente.** El orden de los pasos 3 y 6 impide que un cierre de la app lo produzca: solo ocurre si SecureStore pierde la entrada, por ejemplo al restaurar un respaldo. Sin la marca no se sabe cuál de las dos bases estuvo activa, y su contenido no lo decide: una cola vacía o la anotación de verificada no prueban cuál recibió la última escritura.

| Base cifrada | Base en claro | Qué hace la app |
| --- | --- | --- |
| Existe, abra o no, con su llave o sin ella | Existe | **Estado ambiguo.** Conserva las dos bases, sus archivos auxiliares y la llave. No entrega ninguna a las pantallas, no escribe ni sube nada desde ninguna y no reescribe la marca. Muestra el estado. |
| Abre con su llave y está anotada como verificada | No existe | Conserva la base y su llave. No la entrega a las pantallas, no escribe ni sube nada desde ella y no reescribe la marca. Muestra el estado. Recuperarla es una decisión explícita: aunque sea la única base, la marca que falta indica que SecureStore perdió datos. |
| No abre, le falta la llave o no está verificada | No existe | Queda bloqueada y se conserva, como hoy una base cifrada sin llave. |

- Un fallo de SecureStore al leer no cuenta como marca ausente: la base queda bloqueada, se reintenta y no se decide nada.
- Cómo sale una persona del estado ambiguo y cómo recupera una base cifrada verificada que quedó sin marca son decisiones abiertas, que se suman a la decisión 1 (abajo). Ninguna ocurre sola: la app no reescribe la marca por su cuenta y, mientras no se decida, conserva las bases y la llave.

**Pérdida de la sesión durante la preparación** (cierre de sesión, cierre forzado o cambio de negocio entre los pasos 1 y 6):

- Toda espera se cancela en cuanto la sesión deja de ser la que empezó el paso.
- La base cifrada, que todavía no está activa, se desconecta, se cierra y se descarta con su llave; después se quita la marca `preparando`. La marca `cifrada` no se escribe.
- Cancelar el paso no lo termina. La siguiente apertura de esa base espera a que el paso cancelado acabe de cerrar y descartar la base cifrada; si no pudo, ese archivo queda bloqueado (2026-12-22, abajo).
- La base cifrada no pide token ni descarga con otra sesión: usa la misma comprobación de dueño que ya tiene la subida.
- La base en claro sigue las reglas de hoy: al cambiar de negocio se conserva con su cola; al cerrar sesión aplica lo que se resuelva en las decisiones 3 y 4.
- Si la sesión se pierde después de la marca `cifrada`, aplica la regla de cierre de una base cifrada, y lo que quede de la base en claro se retira también al salir.

**Plazos.** Vencer un plazo solo cancela el paso; nunca lo adelanta. Los plazos son por inactividad (la cola deja de bajar o la descarga deja de avanzar), no por duración total. La medición con 1 000 productos (arriba: unos 3,3 a 3,9 s hasta ver los datos de una primera sincronización) sirve de referencia para avisar que está tardando, no de límite de espera. Lo que pasa depende de dónde venza:

- **Antes de llamar a `disconnect()`** (la cola no baja o hay una subida activa): no se ha tocado nada. La app entrega la base en claro con su conexión intacta y la subida termina en esa misma base. La base cifrada no existe y no hay nada que deshacer.
- **Con la desconexión ya en curso** (`disconnect()` se llamó y no ha regresado): en `@powersync/common` 2.5.1, `disconnect()` espera a que termine el ciclo de subida, y la subida de la app no atiende la señal de cancelación. Puede quedar un envío viajando que no se puede cortar.
  - El paso se abandona en esa apertura: la base cifrada no se crea y la marca no se escribe.
  - Las escrituras siguen bloqueadas hasta que `disconnect()` termine. Mientras tanto la base en claro no se entrega a las pantallas ni se cierra, y la app muestra que está esperando.
  - Cuando termina, la app vuelve a conectar la base en claro y la entrega.
  - Si no termina, la app sigue esperando. Cerrarla no pierde nada: la cola está en la base en claro y la siguiente apertura empieza sin marca.
  - La respuesta que llegue tarde solo toca la base en claro. Si la app se cierra antes, el envío se repite con la misma llave de idempotencia.
- **Después de la desconexión** (descarga o verificación de la base cifrada): la base cifrada se descarta como en `preparando`, y la base en claro se reabre y se reconecta.

**Punto de control posterior a la última escritura aceptada: sonda del 2026-12-21.**

- **Qué se probó.** Si una segunda base puede pedir un punto de control después de que la API aceptó una escritura de otra base, y comprobar que lo alcanzó con la versión esperada. Se usaron el SDK instalado (`@powersync/react-native` 2.4.4, `@powersync/common` 2.5.1), el PowerSync local 1.23.0 y la Tab A7 Lite.
- **Cómo.** Un arnés que solo existió en la copia c57, en un APK aislado (`app-release-p57punto-57p-2026-12-21.apk`, paquete `com.mitsu.companion.p57punto`, 43 459 503 bytes, SHA-256 `86d9e02370b6118d427c036df3ba025fd6ec1b80b747cfd4af70824961d37e86`), abrió dos bases en claro creadas para la prueba. La primera subía ediciones del producto ficticio «PRUEBA VOLUMEN 0001» por `/sync/upload/`; la segunda solo descargaba. Dos corridas de seis rondas.
- **Vía pública, modo de peticiones** (`checkpointMode: 'requests'`): no está disponible. El servicio responde 404 (`PSYNC_S2002`) a `POST /sync/checkpoint-request` y la base ni siquiera queda conectada. El SDK documenta que ese modo requiere el servicio 1.24.0 o posterior y que es una API alfa.
- **Vía pública, modo anterior** (el que usa la app): `requestCheckpoint()` falla con «Connected with legacy checkpoint mode, cannot request checkpoints».
- **Ruta interna** (segunda corrida): la segunda base pidió su punto de escritura directo al servicio (`GET /write-checkpoint2.json?client_id=…`) y esperó a que el campo interno del estado `internal_last_applied_checkpoint_request_id` lo alcanzara.
  - Rondas 1 y 2: el punto quedó aplicado a los 32 y 30 ms, con la versión esperada.
  - Rondas 3 a 6: una escritura local de la segunda base, que no viaja, hizo que el SDK pidiera el punto por su cuenta. El campo avanzó de 3 a 6 y la versión coincidió en las cuatro.
  - El registro del servicio muestra un punto por ronda y cliente, cada uno con su posición de replicación.
- **La espera importa.** En 3 de las 12 rondas la segunda base seguía en la versión anterior cuando la API aceptó la escritura. Haber terminado la descarga inicial no prueba que la última escritura llegó.
- **Una aplicación por edición.** 12 ediciones, 12 `POST /sync/upload/` con 200 y ningún rechazo. La versión del producto pasó de 1 a 13 y su descripción quedó restaurada.
- **Límites.**
  - Solo la segunda corrida prueba el punto (6 rondas): la primera leyó una columna que este SDK no tiene.
  - No se forzó un retraso de replicación, y los servicios estaban en la misma PC, por USB.
  - La segunda base iba en claro y solo se probaron ediciones.
  - El objetivo interno del SDK no se pudo leer (`powersync_control` solo se puede llamar dentro de una transacción).
- Al terminar, el arnés borró sus dos bases, el APK se desinstaló y la copia c57 quedó igual que el repositorio. No se tocó ninguna base existente ni el código del repositorio.

**La ruta interna queda como diagnóstico.** La llamada directa a `/write-checkpoint2.json` y el campo `internal_last_applied_checkpoint_request_id` no son API pública y pueden cambiar sin aviso en una actualización. Sirven para sondas como esta y para investigar una falla; la transición no los usa como condición ni como sustituto de la vía pública.

**Qué tenía que demostrar la vía pública, en aislamiento.** El paso 4 necesita `requestCheckpoint()` y su `waitForSync()` en el modo de peticiones, que el servicio de `dev` no ofrece. Por eso se probó con una copia aparte del servicio en una versión compatible (1.24.0 o posterior, según el SDK), con bases ficticias y APK aislados, sin cambiar el servicio de `dev` ni las dependencias del repositorio. Actualizar cualquiera de los dos es otra decisión, posterior a estas pruebas. Para autorizar la transición tenía que demostrar:

1. **Que la espera no se resuelve antes de tiempo.** Con la replicación retenida un tiempo conocido después de que la API aceptó la escritura, `waitForSync()` sigue pendiente y la segunda base sigue en la versión anterior. Al soltarla, se resuelve y la segunda base ya tiene la versión esperada. Ninguna resolución anticipada en todas las rondas.
2. **Que la prueba detecta la falla.** Sin esperar el punto, el mismo recorrido encuentra a la segunda base atrasada.
3. **Que cubre lo que hace la transición.** La segunda base es nueva y cifrada con SQLCipher y llave cruda: descarga inicial y después el punto. Con ediciones, altas e inactivaciones, y con varias transacciones seguidas, pidiendo el punto después de la última.
4. **Que una interrupción no cuenta como punto alcanzado.** Sin red, con la app cerrada o con el plazo vencido durante la espera, el punto no se da por aplicado. Al reabrir se pide uno nuevo.
5. **Que el modo de peticiones no cambia el resto.** La descarga inicial, la subida de la cola con sus llaves de idempotencia y la reconexión funcionan igual, y cada operación aceptada se aplica una sola vez en la API.
6. **Con qué evidencia.** El número de rondas, las versiones del SDK y del servicio y el registro del servicio, con la posición de replicación de cada punto posterior a su escritura.

**Montaje común de las dos pruebas (2026-12-21).**

- **Servicio aislado.** PowerSync `v1.32.2`, compilado desde su código en una carpeta aparte, en el puerto 8092, con ranura de réplica y base de almacenamiento propias. El servicio de `dev` siguió en 1.23.0 en el 8080, sin tocar: al terminar todavía respondía 404 a `/sync/checkpoint-request`.
- **SDK.** El instalado: `@powersync/react-native` 2.4.4 y `@powersync/common` 2.5.1.
- **Dos bases ficticias en la Tab A7 Lite,** creadas por un arnés que solo existió en copias de prueba del proyecto. La base A, en claro, sube por `/sync/upload/` a la API de `dev`. La base B es nueva, cifrada con SQLCipher y una llave cruda propia, y solo descarga. Las dos se conectan al servicio aislado con `checkpointMode: 'requests'`.
- **Replicación retenida.** Un programa intermedio entre el servicio aislado y PostgreSQL guarda lo que PostgreSQL manda por la conexión de réplica de ese servicio hasta que se le pide soltarlo. La ranura del servicio de `dev` siguió avanzando.
- **Control sin espera.** Después de que la API acepta, y antes de pedir el punto, se lee B tal como está.
- **El archivo de B** no empieza con el encabezado de SQLite y sin su llave se reconoce como cifrado, en todas las corridas.

**Primera prueba: la espera con la replicación retenida (seis rondas).** APK `app-release-q57punto-57q-2026-12-21.apk`, paquete `com.mitsu.companion.q57punto`, 43 456 031 bytes, SHA-256 `fa6428aac33219e189b11fd6917e2356fab2cc94260b624c83fcb596dd06aa2b`. A subía ediciones del producto ficticio «PRUEBA VOLUMEN 0001». Dos corridas, con la replicación retenida 12 y 35 s:

| Corrida | Ronda | Versión esperada | B sin esperar | Muestras con la espera pendiente | Punto confirmado tras soltar |
| --- | --- | --- | --- | --- | --- |
| 1 (12 s) | 1, con B recién creada | 14 | 13 | 12 de 12 | 69 ms |
| 1 | 2 | 15 | 14 | 12 de 12 | 57 ms |
| 1 | 3, dos ediciones seguidas | 17 | 15 | 12 de 12 | 66 ms |
| 1 | 4 | 18 | 17 | 12 de 12 | 46 ms |
| 2 (35 s) | 2 | 22 | 21 | 35 de 35 | 60 ms |
| 2 | 3, dos ediciones seguidas | 24 | 22 | 35 de 35 | 53 ms |

- **Ninguna resolución anticipada.** En las seis rondas la espera siguió pendiente mientras duró la retención y, al confirmarse el punto, B tenía la versión esperada.
- **El control detectó el atraso** en las seis, con B mostrando `connected: true` y `hasSynced: true`. Estar conectada y con la descarga inicial terminada no prueba que la última escritura llegó.
- **Rondas sin retención,** para comparar: el punto se confirmó en 308, 294, 325 y 164 ms, sin atraso. La primera sincronización de una B nueva tardó 2,7 s.
- **Registro del servicio** (corrida 2, ronda 2, hora UTC): B pidió el punto 3 a las 23:08:22.502 con la posición `E35AA7B8`. La replicación se soltó a las 23:08:58.017 y el servicio anotó «Updated checkpoint: 4350 | write: 3» a las 23:08:58.056. Durante la retención la ranura aislada no avanzó.
- **El SDK repite la petición.** Volvió a mandar la petición pendiente cada 10 s, tres veces en 35 s, sin resolverla.
- **Una aplicación por edición.** 12 ediciones, ningún rechazo. La versión del producto pasó de 13 a 25 y su descripción quedó restaurada.
- **Observación sin causa determinada.** Con la replicación retenida desde antes de crear B, su primera sincronización tardó 21,4 s y terminó en la versión anterior. No se investigó.

**Segunda prueba: la espera interrumpida, con un alta, una edición y una inactivación (nueve interrupciones).** Paquete `com.mitsu.companion.s57punto`. El mismo servicio compilado, con otra ranura y otra base de almacenamiento. Todo lo nuevo se preparó en `D:\COMPANION\57s`.

- **Cada tanda.** Con la replicación retenida, A encola sin conexión tres transacciones sobre marcas ficticias («PRUEBA 57S …»): un alta, la edición de una marca que ya existía y la inactivación de otra. Al reconectar suben las tres y la API las acepta. B pide el punto, espera, y la espera se interrumpe.
- **Las tres interrupciones.**
  - **Corte de red:** se corta la conexión de B con el servicio.
  - **Cierre de la app:** `am force-stop` desde la PC; se comprobó que el proceso ya no existía antes de reabrirla.
  - **Plazo vencido:** se cancela la espera con la señal de `waitForSync({ signal })`.
- **Confirmación.** Lo único que escribe la marca de «confirmado» es la resolución de `waitForSync()`. Se guarda fuera de la base, para leerla después de un cierre.
- **Recuperación.** Con la replicación todavía retenida, B pide un punto nuevo. Se comprueba que sigue pendiente, se suelta la replicación y se leen los tres registros en B y en la API.
- **Tres corridas.** La primera con el orden corte, cierre y plazo, y el plazo a los 6 s. La segunda y la tercera con el orden plazo, cierre y corte, y el plazo a los 12 s.

| Interrupción | Veces | Qué pasó con la espera | Marca de confirmado | B al interrumpirse | Punto nuevo con la replicación retenida | Confirmado tras soltar |
| --- | --- | --- | --- | --- | --- | --- |
| Corte de red | 3 | Rechazada a los 3,1 a 4,1 s: «Sync error while waiting for checkpoint request» | Ausente en las 3 | Sin el alta, con el nombre anterior y con la marca por inactivar todavía activa | Pendiente en 16 de 16 muestras | 112, 233 y 109 ms |
| Cierre de la app | 3 | Se perdió con el proceso, 7 a 10 s después de pedirla | Ausente en las 3, leída al reabrir | Igual, leída al reabrir y antes de conectar | Pendiente en 16 de 16 | 116, 235 y 224 ms |
| Plazo vencido | 3 | Rechazada con el motivo de la cancelación a los 6,0 y 12,0 s; B siguió conectada | Ausente en las 3 | Igual | Pendiente en 16 de 16 | 122, 110 y 223 ms |

- **Ninguna espera interrumpida quedó confirmada:** 9 de 9. La petición seguía con `hasSynced: false` y B seguía en el estado anterior, también después de reconectar o de reabrir.
- **El control sin espera detectó el atraso** en las 9 tandas, otra vez con B conectada y con `hasSynced: true`.
- **El punto nuevo.** En las 9 siguió pendiente mientras la replicación estuvo retenida y se confirmó entre 109 y 235 ms después de soltarla.
- **Los tres registros después del punto nuevo.** En 8 de las 9 tandas B quedó con el alta en versión 1, la edición con su nombre nuevo y una versión más, y la marca inactivada fuera de sus datos activos, igual que la API. En la otra tanda la API rechazó la edición (abajo) y B quedó como la API: con el alta, con la inactivación y con el nombre anterior.
- **Una sola aplicación.**
  - 51 `POST /sync/upload/` para 51 transacciones, 17 por corrida: 4 altas de preparación, 9 de las tandas y 4 inactivaciones de limpieza. Interrumpir la espera y pedir puntos nuevos no repitió ningún envío.
  - En PostgreSQL quedaron 21 marcas de prueba, con 21 nombres y 21 identificadores distintos. La versión de cada una avanzó uno por operación aceptada: las editadas terminaron en 5, 4 y 5, y las demás en 2.
  - Todas quedaron inactivas. Las marcas activas de `dev` son 49, las mismas que antes.
- **Registro del servicio** (tercera corrida, hora UTC). El servicio solo anotó un punto de escritura de B con el número del punto nuevo:

| Interrupción | Punto interrumpido | El SDK lo repite | Punto nuevo | Se suelta la replicación y el servicio anota |
| --- | --- | --- | --- | --- |
| Plazo vencido | 3, a las 00:23:44.779 (`E3844D18`) | 00:23:59.790 y 00:24:09.933, ya cancelada la espera | 4, a las 00:24:11.212 | «write: 4» a las 00:24:17.491 |
| Cierre de la app | 5, a las 00:24:21.471 (`E3854518`); cierre a las 00:24:28.7 | 00:24:43.658, al reabrir | 6, a las 00:24:43.771 | «write: 6» a las 00:24:50.063 |
| Corte de red | 7, a las 00:24:54.094 (`E386A3C0`) | 00:25:11.809, al reconectar | 8, a las 00:25:13.473 | «write: 8» a las 00:25:19.744 |

- **La petición sobrevive a la interrupción; la espera no.** El SDK guarda la petición sin confirmar y la vuelve a mandar después de cancelar la espera, de reconectar y de reabrir la app. Por eso la transición no puede apoyarse en una petición anterior: solo cuenta un `waitForSync()` resuelto en la misma apertura y, después de cualquier interrupción, se pide un punto nuevo.
- **Un defecto del arnés en la segunda corrida.** En su primera tanda, A encoló la edición sin haber recibido la versión vigente de la marca que acababa de dar de alta: el arnés solo confirmaba la preparación en B. El registro del servicio muestra que el punto de A no se había confirmado cuando se retuvo la replicación. La edición viajó sin `version` y la API la rechazó (una respuesta de 255 bytes entre las de 126); la inactivación, que no exige versión, se aceptó. La respuesta de rechazo no se conservó. En la tercera corrida A confirma su propio punto antes de cada tanda y no hubo rechazos. La app completa llega a ese mismo orden por su cuenta: quedó reproducido en la tercera prueba (abajo).
- **APK.** Corridas 1 y 2: `app-release-s57punto-57s-2026-12-21.apk`, 43 632 087 bytes, SHA-256 `dd69ce8bb532d485766a37ea89cabc906be159113e7a6f0eeae33867e0540d51`. Corrida 3, con el arnés corregido: `app-release-s57punto-57s-b-2026-12-21.apk`, 49 080 824 bytes, SHA-256 `eca448cffec393cc3c986642c3950cd70e481af7bd865d2007e61a0a90dff97b`.
- **Al terminar,** el arnés borró sus bases y la llave de B, se cerró la sesión ficticia, el APK se desinstaló y se quitó la ranura aislada. La copia compilada del servicio y la evidencia se conservan fuera del repositorio. No se tocó ninguna base existente, el servicio de `dev` ni el código del repositorio.

**Tercera prueba: la app completa en el modo de peticiones (2026-12-21).** Para el punto 5, que las dos primeras dejaban a medias.

- **APK.** `app-release-t57completa-57t-2026-12-21.apk`, paquete `com.mitsu.companion.t57completa`, 43 425 927 bytes, SHA-256 `306a1c3f4681c57b18d72dbc922bd599ec85b46d42ef12caed3fe2e7ab3399dd`. Es la app de `b61d3c0` con una sola opción añadida al conectar, `checkpointMode: 'requests'`, y con el cifrado activo como en las otras copias de prueba. Se compiló en `D:\COMPANION\57s\c57`; el repositorio no cambió.
- **Montaje.** El mismo servicio aislado `v1.32.2`, con otra ranura y otra base de almacenamiento, y el mismo retenedor de la replicación. Además, un intermediario en la PC entre la tablet y la API de `dev`:
  - Reenvía todo sin cambiarlo, salvo `endpoint` en la respuesta de `/sync/token/`, que apunta al servicio aislado.
  - Registra cada `POST /sync/upload/` con su contenido, su SHA-256 y la respuesta de la API. No registra encabezados ni tokens.
  - Puede cortar la red hacia la API y retener una respuesta: la petición llega a la API, la API responde y la conexión con la tablet se cierra sin entregarla.
- **Recorrido.** Todo se hizo desde las pantallas de la app, con marcas ficticias («PRUEBA 57T …») del negocio de prueba.

| Paso | Qué se hizo | Resultado |
| --- | --- | --- |
| Descarga inicial | Inicio de sesión con la base recién creada | La app se conectó al servicio aislado y pidió su primer punto, que el servicio confirmó. La lista mostró 25 marcas, las mismas que están activas en PostgreSQL para ese negocio |
| Alta con conexión | «PRUEBA 57T BASE» | Aceptada con la llave `…:1`. Versión 1 |
| Guardado sin red | Con la red cortada hacia la API y hacia el servicio, se editó el nombre | La app avisó «Sin conexión» y guardó. Un intento de subida se cortó en el intermediario y no llegó a la API. El cambio se veía en la lista |
| Reconexión | Se restableció la red | La subida salió a los 1,4 s con la llave `…:2` y `version: 1`, y la API la aceptó. La sincronización se reanudó y el servicio confirmó el punto 3. Versión 2 |
| Reenvío forzado | Se editó otra vez y se retuvo la respuesta de la API | Abajo |
| Alta y edición antes de su primera versión | Dos variantes | Abajo: la API rechaza la edición |
| Inactivación | Las tres marcas de prueba, desde la app | Aceptadas con las llaves `…:8` a `…:10` |

- **El reenvío.**
  - Primer envío: llave `9a0d90b9-25b1-401a-bd8a-125497331774:3`, edición con `version: 2`, 211 bytes, SHA-256 `e14ba2ec44ef12b292212d9d9d283adcf0f72b56cc92a05bd2fd3e104c49911a`. La API respondió 200 «accepted» y la tablet no recibió esa respuesta.
  - Reintento de la app, 6,6 s después: la misma llave y el mismo contenido, byte por byte (el mismo SHA-256). La API respondió 200 «accepted».
  - En PostgreSQL la versión pasó de 2 a 3, una sola vez, y la hora de actualización quedó en la del primer envío.
  - Después el servicio confirmó el punto que la app pidió tras esa subida.
- **Una sola aplicación.** 11 `POST /sync/upload/` para 10 transacciones: la única repetida es la del reenvío. 8 aceptadas y 2 rechazadas. Versiones finales: 4 en la marca base (alta, dos ediciones e inactivación) y 2 en las otras dos. Las tres quedaron inactivas y las marcas activas de `dev` siguen en 49.
- **Puntos de control.** La app pidió diez puntos, al conectar y después de subir, y el servicio confirmó hasta el décimo. El quinto se pidió con la replicación retenida y quedó cubierto por el sexto, como en la segunda prueba.

**Defecto encontrado: editar un registro recién dado de alta antes de que baje su primera versión.** No lo causa el modo de peticiones: está en la subida de la app, que es la misma en los dos modos. Solo se ejecutó en este modo.

- **Con conexión y la replicación retenida.** La app dio de alta «PRUEBA 57T ALTA» y la API la aceptó. Antes de que bajara su versión, se editó el nombre. La app mandó:

  ```json
  {
    "key": "9a0d90b9-25b1-401a-bd8a-125497331774:5",
    "table": "ope_marca",
    "action": "update",
    "id": "8f3a17d3-f929-4542-98fe-3f1136bc0b18",
    "payload": { "name": "PRUEBA 57T ALTA EDITADA", "version": null }
  }
  ```

  La API respondió 200 con la operación rechazada:

  ```json
  {
    "status": "rejected",
    "error": {
      "code": "datos_invalidos",
      "message": "Revisa los datos enviados.",
      "fields": { "version": ["Este campo no puede ser nulo."] }
    }
  }
  ```

- **Sin conexión, sin retener nada.** Con la red cortada se dio de alta «PRUEBA 57T SINRED ALTA» y se editó. Al reconectar, el alta se aceptó y la edición, que salió 0,2 s después con `version: null`, se rechazó con el mismo error.
- **Lo que ve la persona.** Un aviso pasajero, «El servidor no guardó el cambio: Revisa los datos enviados.», que ya no estaba a los 6 s. La lista siguió mostrando el nombre editado hasta que bajó la versión del servidor; entonces volvió al nombre del alta. El cambio se pierde.
- **Por qué.** Una edición sale con la `version` que tenía la fila local al guardar. Una fila creada en el dispositivo no tiene versión hasta que baja la del servidor, y la cadena de versiones aceptadas solo se anota cuando el envío llevó una versión, así que un alta no la empieza. La API exige la versión al editar; al inactivar no, y por eso la inactivación sin versión sí se acepta.
- **Estado.** Esta prueba no cambió código. Se corrigió después, el mismo día, en companion-app (abajo).

**Corrección del alta editada (2026-12-21, en companion-app; commits locales `b4eaf46` y `0e6b43a`, sin publicar).**

- **Qué cambia.** La cadena de versiones aceptadas (`local_version_aceptada`) empieza también en el alta que la API aceptó. Lo que se guarde de ese registro antes de que baje su versión sale con la versión en que la API deja un alta, la 1, y cada guardado aceptado después, con la siguiente. Un alta rechazada no anota nada. Un envío ya preparado para reintento no se recalcula: sale con su llave y su contenido. Si la edición se guardó diciendo que la fila no tenía versión, no se toma después la de la fila: pudo bajar con el cambio de otro dispositivo, y mandarla lo pisaría sin conflicto. Una entrada que no dice nada (solo cambiaron presentaciones, o no trae metadatos) sigue saliendo con la versión de la fila, como antes. Una inactivación que se quedaría sin versión no se prepara ni se manda: la API inactiva sin comprobar nada cuando no la recibe, para los clientes que no la mandan, y eso pisaría lo que otro dispositivo haya cambiado. La app la da por atendida y avisa «No se inactivó un registro: este dispositivo no tenía confirmada su versión y pudo haber cambiado. Revisa cómo quedó y, si todavía corresponde, inactívalo de nuevo.»; al bajar, el registro vuelve a verse como está en el servidor y la persona repite la acción, ya con versión. Cambian `src/core/sync/upload.ts`, el aviso en `SyncProvider.tsx` y su texto, y un comentario de `schema.ts`. No cambian el esquema local, la API ni su contrato.
- **Por qué la 1.** La pone la base: el disparador `sis.llenar_auditoria` (migración 0002) fija `version = 1` al insertar y solo la sube al actualizar. Las tres tablas que la app sube (categorías, marcas y productos con sus presentaciones) se crean con una inserción, y el alta no vuelve a guardar el registro. En `dev`, los productos que la API creó con una a tres presentaciones están en versión 1. La respuesta de la subida no devuelve la versión; devolverla sería un cambio de contrato y no hizo falta.
- **Si eso dejara de cumplirse.** La edición llegaría con una versión que no es la vigente y saldría en `conflicto_version`: se pierde ese cambio, con aviso, y no se pisa nada. Para que no pase sin avisar, dos pruebas de companion-api (`modules/sync/tests/test_sync.py`, commit local `3e5b854`, sin publicar) fijan la versión 1 al crear una marca, una categoría y un producto con tres presentaciones, por la subida y por la API directa, y que una edición con esa versión se acepta.
- **Regresión.** `src/core/sync/uploadCreated.test.ts`: diecisiete pruebas que arman la cola con lo que escriben los guardados de la app y la suben contra una API simulada que responde como la real (exige versión al editar, compara versiones, repite por llave). De las nueve primeras, antes del arreglo fallaban 7 con `version: null`; con el arreglo pasan. Cubren: alta y edición sin conexión; edición después de aceptada el alta; alta, dos ediciones e inactivación seguidas (versiones 1, 2 y 3); app cerrada después de aceptada el alta; alta repetida idéntica cuando se perdió su respuesta; edición de otro dispositivo en medio (`conflicto_version`); alta rechazada (no inicia la cadena); envío preparado que se repite sin cambiarlo; y un producto al que solo le cambiaron una presentación. Otras cinco son de la versión que baja antes de subir: con el alta aceptada en versión 1 y la fila local ya en la versión 2 de otro dispositivo, la edición y la inactivación guardadas sin versión salían con la 2 y pisaban ese cambio; ahora salen con la 1, dan `conflicto_version` y queda lo del otro. Las tres restantes fijan que una entrada sin metadatos, con metadatos sin versión o ilegibles sale con la versión de la fila. Las tres últimas reproducen la cola que deja la versión publicada: alta ya confirmada y sin apuntar, e inactivación pendiente guardada sin versión. Antes salía con `version: null` y la API la aplicaba encima del cambio de otro dispositivo; ahora no se prepara ni se manda, se avisa, la cola sigue y, al repetirla con la versión que ya bajó, se aplica. La tercera es la inactivación sin versión que ya estaba preparada: tampoco se repite, se descarta con el mismo aviso y no queda en la tabla de envíos. Otra prueba, en `SyncProvider.test.tsx`, comprueba el aviso. Suite completa de la app: 780 pruebas en 60 suites; ESLint, Prettier y tipos, limpios. La de la API: 462 pruebas; ruff y mypy, limpios.
- **En la tablet.** APK `app-release-u57alta-57u-2026-12-21.apk`, paquete `com.mitsu.companion.u57alta`, 43 426 091 bytes, SHA-256 `a91972e6a25ab69994138863d3e2a46367d523ebcfd0964eddf54f52a2ec926a`: el código del repositorio con el arreglo, en el modo de siempre, contra el servicio habitual de `dev` (1.23.0) y sin cifrado, compilado en la copia de `D:`. Entre la tablet y la API, el mismo intermediario, que ahora también detiene una subida antes de que llegue a la API. Marcas ficticias «PRUEBA 57U …», todo desde las pantallas de la app; cliente `7ab39b12-6b9a-4c2f-bd66-702a0b1c26b4`.

| Caso | Qué se hizo | Qué subió la app | Resultado |
| --- | --- | --- | --- |
| A. Alta y edición sin red | Con la red cortada hacia la API se dio de alta la marca y se editó. Se restableció la red | `…:1`, alta. 0,25 s después `…:2`, edición con `version: 1` | Las dos aceptadas. Versión 2 con el nombre editado |
| B. App cerrada tras aceptar el alta | Igual, pero al volver la red la edición se detuvo antes de llegar a la API, con el alta ya aceptada y respondida. Se cerró la app a la fuerza y la edición detenida se tiró. Se abrió la app | `…:3`, alta. `…:4`, edición con `version: 1`, dos veces: la detenida y, 18 s después, la de la app reabierta, con la misma llave y el mismo SHA-256 `c10c388f3b27192fa633f25bf6d1997e1f8e039fec4f9882e5c6cce00accff7e` | Aceptada. La versión pasó de 1 a 2 una sola vez |
| C. Otro dispositivo edita en medio | Igual, y con la edición detenida otra sesión de la misma cuenta cambió el nombre por la API (versión 2). Se soltó la edición | `…:5`, alta. `…:6`, edición con `version: 1` | Rechazada con `conflicto_version`. Quedó el nombre del otro dispositivo, en versión 2. La app avisó «Un cambio que hiciste sin conexión se descartó: otra persona cambió ese registro antes. Quedó guardada su versión.» y la lista mostró ese nombre |
| D. Categoría: alta y edición sin red | Con el segundo APK (abajo). Igual que A, con «PRUEBA 57U CATEGORIA» | `…:1`, alta. 0,4 s después `…:2`, edición con `version: 1` | Las dos aceptadas. Versión 2 con el nombre editado |
| E. Producto con dos presentaciones: alta y edición sin red | Con el segundo APK. Alta de «PRUEBA 57U PRODUCTO» con «Rayas» a 35.00 y «Cuadros» a 40.00; edición del nombre y del precio de «Cuadros» a 42.00 | `…:3`, alta con las dos presentaciones. 0,4 s después `…:6`, edición con el nombre, las dos presentaciones y `version: 1` | Las dos aceptadas. Producto en versión 2; presentaciones en 42.00 y 35.00, con el SKU que les puso el servidor |

- **Segundo APK.** Los casos D y E se hicieron con `app-release-u57alta-57u-b-2026-12-21.apk`, 48 669 472 bytes, SHA-256 `2def3e522595f0750ff9401cd9989a084eb3f472440f17bd160ad9f9e95ac8b9`: el mismo montaje y el código del repositorio con los tres arreglos (la cadena desde el alta, la versión nula capturada y la inactivación sin versión). Cliente `8c077758-9faa-4406-a0df-8b9c2c93b93e`. 6 subidas para 6 transacciones, todas aceptadas; la categoría y el producto se inactivaron desde la app con `version: 2` y quedaron en versión 3.
- **Una sola aplicación.** En los casos A a C, 10 `POST /sync/upload/` para 9 transacciones: la única repetida es la del caso B, y su primera copia no llegó a la API. 8 aceptadas y 1 en conflicto. Las tres marcas se inactivaron desde la app, con `version: 2`, y quedaron en versión 3. Las marcas activas de `dev` siguen en 49.
- **Límites.** En la tablet, categoría y producto solo pasaron por el caso sin red (A); los casos B y C, solo con marcas. En el caso B la edición ya estaba en la cola al cerrar la app: editar después de reabrirla y antes de que baje la versión solo está en la regresión, igual que el alta rechazada, la versión que baja antes de subir y la inactivación sin versión comprobada. No se repitió en el modo de peticiones ni en el navegador; el código de la subida es el mismo. El aviso de la inactivación no nombra el registro, igual que el del conflicto.
- **La inactivación sin versión ya preparada.** Si la versión publicada ya la había mandado y su respuesta no llegó, la app no la repite: la descarta con el mismo aviso (decisión del propietario, 2026-12-21). Es la única excepción a que un envío preparado se repite con su llave y su contenido. Si la API ya la había aplicado, al bajar el registro llega inactivo; si no le llegó, sigue activo y la persona la repite. El aviso dice «No se inactivó» en los dos casos. No se encontró ninguna en un dispositivo; solo está en la regresión.

**Qué quedó demostrado y qué no.**

| Punto | Estado | Con qué |
| --- | --- | --- |
| 1. La espera no se resuelve antes de tiempo | Demostrado | 6 rondas de la primera prueba y 9 puntos nuevos de la segunda, todos pendientes mientras duró la retención |
| 2. La prueba detecta la falla | Demostrado | El control sin espera encontró a B atrasada en 15 de 15 |
| 3. Cubre lo que hace la transición | Demostrado con marcas y un producto | B nueva y cifrada con llave cruda; ediciones, altas e inactivaciones; tres transacciones seguidas y el punto después de la última |
| 4. Una interrupción no cuenta como punto alcanzado | Demostrado | 9 de 9, tres por cada interrupción |
| 5. El modo de peticiones no cambia el resto | Demostrado con marcas, en la app completa | Descarga inicial, guardado sin red, reconexión y un reenvío con la misma llave y el mismo contenido, aplicado una vez (tercera prueba). El defecto del alta editada no depende del modo |
| 6. Evidencia | Entregada | Rondas, versiones y registro del servicio, arriba |

**Límites de las pruebas.**

- Las dos primeras usan un arnés con dos bases; la tercera, la app completa. Ninguna es el código de la transición, que no existe.
- La retención se hizo entre el servicio y PostgreSQL: es un atraso controlado, no uno real. El corte fue de la conexión de B con el servicio, en la PC; no se apagó la red de la tablet. El cierre fue forzado desde la PC; no se probó un reinicio del dispositivo.
- La replicación estuvo retenida durante toda la interrupción. No se probó que los datos lleguen mientras B está cortada o cerrada.
- En las dos primeras la tanda ya estaba aceptada cuando empezó la espera. La tercera interrumpe una subida una sola vez, reteniendo la respuesta; no se cerró la app a media subida en este modo.
- La tercera solo usa marcas, un registro sin hijas: no cubre productos con presentaciones, ventas ni una sesión larga con renovación del token.
- No se observó qué muestra la petición interrumpida después de soltar la replicación.
- Una sola tablet, por USB y con los servicios en la misma PC. Tres corridas por interrupción y un solo recorrido de la app completa, manejada con toques desde la PC.
- Solo el servicio `v1.32.2`; la 1.24.0, la mínima según el SDK, no se probó.

**Lo que falta para autorizar la transición.** Las pruebas demuestran que la vía pública sirve para el paso 4 y que la app completa funciona en ese modo con marcas. No la autorizan:

- El modo de peticiones es alfa según el SDK. Depender de él es una decisión del propietario, y las pruebas se repiten al actualizar el SDK o el servicio.
- El servicio de `dev` sigue en 1.23.0, que no ofrece ese modo. Actualizarlo es otra decisión.
- El defecto del alta editada antes de su primera versión (arriba) está corregido en companion-app, en los commits `b4eaf46` y `0e6b43a`, publicados el 2026-12-22. No es del modo de peticiones, pero la transición depende de que la cola suba completa.
- La transición ya está implementada (abajo), en el commit `4cd8b17` de companion-app, y registrada en este ADR en el commit `2987a57`; los dos se publicaron el 2026-12-22. Se probó en aislamiento y solo con marcas; sus límites y las decisiones que tomó la implementación esperan la revisión del propietario.

**Pruebas que la transición debe pasar,** con datos ficticios (el resultado está en «Implementación», abajo):

- **Una sola aplicación.** Cada operación aceptada aparece una vez en la API, por su llave de idempotencia y su versión, en cada punto de corte de la secuencia.
- **Una sola base escribible.** En cada estado de la marca y de los archivos, la función que elige la base entrega exactamente una o ninguna.
- **Marca ausente.** La tabla de arriba, fila por fila. En el estado ambiguo no se borra ningún archivo, no sale ninguna petición de subida y no se acepta ninguna escritura. Con solo la base cifrada verificada, la base y su llave se conservan, la marca no se reescribe y no se acepta ninguna escritura sin la decisión explícita.
- **Pérdida de la sesión.** Inyectada durante la subida, durante la descarga de la base cifrada y entre la verificación y la marca: no queda la marca `cifrada`, la base cifrada y su llave quedan borradas, y la base cifrada no hace ninguna petición con la sesión nueva.
- **Plazo vencido antes de `disconnect()`.** Una API falsa retiene el `POST` más allá del plazo: la base en claro se entrega conectada, la base cifrada nunca se crea y, al soltar la respuesta, la operación queda aplicada una sola vez.
- **Plazo vencido con la desconexión en curso.** Un `disconnect()` retenido: mientras no regresa, no se cierra la base en claro, no se crea la base cifrada ni la marca y no se acepta ninguna escritura. Al regresar, la base en claro se entrega reconectada, con una sola conexión.

**Implementación en companion-app (2026-12-21).** Va en el commit `4cd8b17`, publicado el 2026-12-22. Solo corre en `dev` y solo si se pide: la instalación principal no tiene el cambio y el servicio habitual de `dev` sigue en 1.23.0, sin tocar. La transición se probó con bases ficticias aisladas; no se migraron bases de la instalación principal.

*Cómo se activa.* Con `EXPO_PUBLIC_LOCAL_DB_TRANSITION=requests`, que solo se acepta junto con `EXPO_PUBLIC_LOCAL_DB_ENCRYPTION=sqlcipher`. Sin ella nada cambia: una base en claro sigue en claro. Con el cifrado activo la marca se lee siempre, haya o no variable del paso, para no entregar la base equivocada.

*Nombres.* La base cifrada es `<base>_cifrada.db`, su llave `<base>_cifrada_key` y la marca `<base>_transition`, donde `<base>` es `companion_<entorno>_<negocio>_<persona>`.

*Qué ve la persona.* Mientras dura el paso, el marco de la app muestra «Protegiendo los datos de este dispositivo. Puede tardar un momento.» y las pantallas no existen: no hay dónde escribir. El aviso de «Sin conexión» calla durante el paso, porque la desconexión es deliberada; una pérdida real que siga en pie cuando el paso se deja para después sí se avisa.

*Decisiones que tomó la implementación.* Son propuestas: esperan la revisión del propietario.

1. **La base en claro no se cierra en el paso 2.** Después de `disconnect()` queda abierta y desconectada, sin entregarse a las pantallas, hasta que la marca dice `cifrada`. Así, si la sesión termina a medias, se le aplica la regla de cierre de hoy sin reabrirla, y si el paso se cancela, se reconecta la misma base. Es la única diferencia con la secuencia de arriba.
2. **La marca `cifrada` no se borra.** Significa «la base de esta persona en este negocio es el archivo `_cifrada`». Al cerrar sesión se retiran la base y su llave, como hoy con cualquier base cifrada, y la marca se queda: en la siguiente entrada la base nace cifrada con ese nombre.
3. **Los rechazos se anotan en una tabla del dispositivo** (`local_rechazo`), solo en una base en claro a la que se le ofrece el paso. Se muestran en un diálogo, «Cambios que no se guardaron», que la persona cierra con «Entendido»; hasta entonces el paso no empieza. Sin el paso, un rechazo sigue dejando el aviso pasajero de hoy.
4. **La anotación de verificada** vive en otra tabla del dispositivo (`local_paso_a_cifrada`) dentro de la base cifrada, con su dueño.
5. **Solo la conexión preparatoria de la base cifrada usa el modo de peticiones.** La base en claro y la base cifrada ya activa se conectan en el modo de siempre.
6. **Un solo plazo por inactividad, de 30 s,** revisado cada 250 ms.
7. **Sin conexión al abrir, el paso se deja para otra apertura** sin esperar el plazo, y la base en claro se entrega de inmediato.

*Pruebas automáticas.* Las seis de la lista de arriba, más las de cada pieza: 94 pruebas nuevas en cuatro archivos (`transition`, `SyncProvider.transition`, `database`, `transitionMark`) y las que se ajustaron. La suite completa pasa: 64 archivos, 885 pruebas; ESLint, Prettier y TypeScript, sin avisos. 28 mutaciones del código del paso (quitar una espera, una comprobación o un borrado, o cambiar un orden): las 28 hacen fallar alguna prueba.

| Prueba exigida | Cómo quedó cubierta |
| --- | --- |
| Una sola aplicación | Siete puntos de corte de la secuencia; en cada uno, la operación aparece una vez en la API falsa por su llave |
| Una sola base escribible | Cada combinación de marca y archivos entrega una base o ninguna |
| Marca ausente | La tabla, fila por fila: nada se borra, nada sube y nada se entrega |
| Pérdida de la sesión | Durante la subida, durante la descarga y entre la verificación y la marca: sin marca `cifrada`, sin base cifrada ni llave, y sin peticiones con la sesión nueva |
| Plazo antes de `disconnect()` | La base en claro se entrega conectada; la cifrada no se crea; la respuesta tardía se aplica una vez |
| Plazo con la desconexión en curso | No se cierra, no se crea ni se entrega hasta que regresa; después, una sola conexión |

*Prueba en la tablet* (Tab A7 Lite, por USB), con dos APK de la app completa compilados en `D:` con otro paquete: uno sin variables, que crea la base en claro como la instalación principal, y otro con el cifrado y el paso, instalado encima. El servicio fue la copia aislada `v1.32.2` de las pruebas de arriba; la API, la de `dev`, a través de un intermediario que cuenta los envíos. Todo con marcas ficticias, que al final quedaron inactivas.

| Caso | Resultado |
| --- | --- |
| Base en claro con dos operaciones en cola (alta y edición hechas sin API) | Las dos subieron una vez por la base en claro antes de desconectarla. La marca `preparando` apareció antes que la llave y el archivo |
| Réplica retenida: el punto de control no llega | A los 30 s el paso se canceló; la base cifrada, su llave y la marca se borraron y la base en claro volvió conectada |
| App cerrada a la fuerza con `preparando` | Al abrir se descartó lo que quedó y el paso empezó de nuevo |
| Réplica reanudada | Cambio completo: quedan solo `_cifrada.db` y sus diarios, la llave y la marca; el archivo ya no empieza con el encabezado de SQLite; la marca editada sin conexión se ve en la base cifrada, que solo pudo recibirla del servidor |
| Uso después del cambio | Recibe una edición hecha desde otro dispositivo. Un alta y una edición sin API, con cierre forzado, subieron una vez al reabrir. No vuelve a mostrar el paso |
| Cerrar sesión y volver a entrar | Se retiran la base y su llave y queda la marca; al entrar, la base nace cifrada |
| Sin API al abrir | La base en claro se entrega de inmediato y el paso queda para después |
| Edición vencida (otro dispositivo cambió el registro) | La API la rechaza una vez; queda anotada en la base, se muestra el diálogo y el paso no empieza. Tras un cierre forzado, el diálogo vuelve. Con «Entendido», la siguiente apertura hace el cambio |

En el servidor, cada operación aceptada quedó aplicada una sola vez: nueve envíos en total, seis aceptados (dos altas, dos ediciones y las dos inactivaciones de la limpieza) y tres rechazados por versión, que no cambiaron nada. Del arranque de la conexión de la base en claro a la conexión normal de la base ya cifrada pasaron unos 4,4 s en las tres veces que se completó, con el catálogo de `dev` (una base de 4,5 MB).

*Lo que la tablet encontró y ya está corregido.*

- **El descarte no borraba nada.** `deleteAsync` de `expo-file-system` pide permiso sobre `archivo/..`, que Android solo concede dentro de `files/` y `cache/`; la carpeta de bases queda fuera. El borrado fallaba, la marca `preparando` se quedaba y la siguiente apertura dejaba la base bloqueada, con todos los archivos intactos. Ahora borra con `File.delete()` y, como ese «existe» responde «no» también cuando no pudo mirar, al final lista la carpeta: si algo sigue ahí, el borrado no se da por hecho. Las pruebas automáticas no lo veían porque el sistema de archivos es simulado.
- **Aparecía «Sin conexión» durante el paso,** por la desconexión deliberada. Ya calla.

*Límites.*

- Una sola tablet, por USB, con todos los servicios en la misma PC, y solo marcas: no cubre productos con presentaciones, ventas ni un catálogo grande.
- En la tablet no se probaron la pérdida de la sesión a medias, el cambio de negocio, la marca ausente con la base cifrada presente, un reinicio del dispositivo ni un corte real de red. Esos casos solo tienen pruebas automáticas. *(El cierre de sesión mientras el paso espera en `preparando` se ensayó en la tablet el 2026-12-22, abajo.)*
- El atraso del punto de control fue una retención controlada entre el servicio y PostgreSQL, no uno real.
- Durante el primer intento del caso del rechazo alguien tocó «Entendido» en la pantalla de la tablet (el registro del sistema muestra un toque físico sobre el botón). El caso se repitió sin toques y es el que cuenta.
- **Ventana después de la marca `cifrada`.** Si la sesión se pierde en los milisegundos que siguen a escribirla, la base cifrada se queda en el dispositivo hasta la siguiente apertura de esa persona.
- **Una compilación sin cifrado después del cambio.** Crearía una base en claro nueva. La siguiente compilación con cifrado encontraba la marca `cifrada` y retiraba esa base en claro, como dice la recuperación de arriba, sin subir lo que tuviera en cola. Solo pasa si se apaga el cifrado después de activarlo, algo que hoy solo es posible en `dev`. Cerrado el 2026-12-22 (abajo): antes de retirarla se cuenta su cola.
- Solo el servicio `v1.32.2`.

Evidencia en `D:\COMPANION\57x`: los APK, los registros del servicio, del intermediario y de las mutaciones, y las capturas.

*Comprobación añadida el 2026-12-22,* aprobada por el propietario. Va en el mismo commit `4cd8b17`, publicado el 2026-12-22. Con la marca `cifrada` y una base en claro presente, la app abre la base en claro solo para contar su cola, la cierra y decide:

- **Cola vacía:** la retira y entrega la base cifrada, como antes. Es lo que deja el paso, que solo desconecta la base en claro con la cola vacía y ya no la entrega.
- **Con cambios sin subir:** es el estado ambiguo de la tabla de arriba. Se conservan las dos bases y la llave, no se entrega ninguna, no sube nada y la marca no se toca.
- **No se pudo abrir o contar:** la base queda bloqueada y todo se conserva. Sin saber qué guarda, no se retira.

Es la segunda diferencia con la secuencia de arriba, que retiraba la base en claro sin mirarla. Cómo sale una persona de ese estado es la misma decisión abierta del estado ambiguo; en `dev` basta volver a abrir la compilación sin cifrado para que la cola suba. Tres pruebas nuevas y tres mutaciones más: la suite queda en 887 pruebas en 64 archivos, con ESLint, Prettier y TypeScript sin avisos, y las 31 mutaciones hacen fallar alguna prueba.

Comprobado en la tablet ese mismo día, con el mismo arreglo de la prueba anterior y un APK nuevo del paso (SHA-256 `04d1de93…ee43`):

| Paso | Resultado |
| --- | --- |
| Base en claro, y cambio a la cifrada con el APK del paso | Quedan la base cifrada, su llave y la marca `cifrada` |
| Encima, el APK sin cifrado; un alta hecha sin API | Crea una base en claro nueva junto a la cifrada, con el alta en su cola |
| Encima, el APK del paso, con la API disponible | Base bloqueada con el aviso de las dos copias. Los seis archivos, la llave y la marca siguen ahí y no sale ningún envío |
| Encima, el APK sin cifrado | El alta sube una sola vez y la API la acepta |
| Encima, el APK del paso | Con la cola vacía, retira la base en claro y entrega la cifrada, que muestra el alta |

La marca de prueba quedó inactiva. No se probó en la tablet el caso de la cola que no se puede contar; solo tiene su prueba automática.

**Publicación del 2026-12-22:**

- Antes de publicar, `origin/main` seguía en `e412a06` (companion-api) y `b61d3c0` (companion-app).
- **companion-api:** `origin/main` quedó en `50d2b91f084b06c5274f59518ce4609a1d8b4ffd`, que incluye `3e5b854`, `083c978` y `2987a57`. Su CI pasó, con el paso «Contrato OpenAPI al día»: <https://github.com/AltairFer2/companion-api/actions/runs/51102671677>.
- **companion-app:** se publicó después, con el CI de la API ya en verde. `origin/main` quedó en `8c37d9ea461697c938e0b16040ffde3cb85091e4`, que incluye `b4eaf46`, `0e6b43a`, `1e86bce` y `4cd8b17`. Su CI pasó: <https://github.com/AltairFer2/companion-app/actions/runs/51103374365>.
- Se publicó por hash exacto y sin forzar.
- Los bloques fechados de arriba dicen «commit local» y «sin publicar» porque describen cada sesión en su momento. El estado vigente es este: los nueve commits están publicados.
- Publicar no activó nada. `EXPO_PUBLIC_LOCAL_DB_ENCRYPTION` y `EXPO_PUBLIC_LOCAL_DB_TRANSITION` siguen vacías en `.env.dev.example` y la compilación normal no trae SQLCipher. La transición se probó con bases ficticias aisladas; no se migraron bases de la instalación principal. Se validó contra una copia aislada de PowerSync `v1.32.2`; el servicio habitual de `dev` sigue en 1.23.0. La transición sigue sin autorizar.

**Ensayo en la tablet del 2026-12-22: cerrar sesión durante `preparando`.** Autorizado por el propietario como una sola corrida, con la acción real «Cerrar sesión» del menú y sin instrumentación nueva. Mismo arreglo que las pruebas de arriba: la tablet por USB, los APK que ya existían (el de la base en claro, SHA-256 `4052167f…ce05`, y el del paso, `04d1de93…ee43`; paquete `com.mitsu.companion.x57paso`), el servicio aislado `v1.32.2`, la retención controlada entre el servicio y PostgreSQL, el intermediario delante de la API de `dev` y una marca ficticia. Nadie tocó la pantalla.

| Paso | Resultado |
| --- | --- |
| Base en claro, API cortada: alta y edición de una marca ficticia | Dos operaciones en cola, del mismo registro. Ningún envío |
| Réplica retenida, API disponible y, encima, el APK del paso | Las dos suben una sola vez y la API las acepta. La cola queda en 0, con una versión aceptada anotada y ningún rechazo. Aparecen la base cifrada, su llave y la marca; la pantalla espera en «Protegiendo los datos de este dispositivo…» |
| «Cerrar sesión» en el menú, 15 s después de abrir | La API cierra la sesión. Un segundo después ya no están la base cifrada, su llave, la marca ni la sesión guardada. La base en claro conserva su archivo, con todas las tablas vacías. Pantalla de acceso. Ninguna otra petición a la API hasta volver a entrar |
| Réplica reanudada, misma cuenta | El paso corre de nuevo y termina: a los 4 s solo quedan la base cifrada, su llave y la marca. El archivo no tiene cabecera de SQLite. La marca editada aparece, no hay envíos nuevos y en PostgreSQL hay una sola fila, en la versión 2 |
| Limpieza | La marca se inactiva desde la app (un tercer envío, aceptado; versión 3) y el paquete se desinstala |

El resultado es el que pide la secuencia de arriba: con la marca en `preparando` la base cifrada nunca fue la vigente y se descarta, y a la base en claro se le aplica la regla de cierre de siempre. Desde fuera no se puede leer el valor de la marca: que era `preparando` se deduce de la pantalla de espera y de que la base cifrada no llegó a entregarse. Tampoco se ve el orden en que se retiraron los archivos, la llave y la marca; solo que un segundo después no estaba ninguno.

Tres observaciones, las tres abiertas:

- **Conexiones que tardaron en cerrarse.** Después de cerrar sesión, el servicio siguió con dos conexiones de sincronización del dispositivo abiertas. La de la base en claro se cerró 12 s después, a 19,0 s de haber empezado. La de la base cifrada en preparación se cerró 14 s después, a 20,3 s de haber empezado. Al volver a entrar se repitió: la conexión de la base en preparación siguió abierta unos 16 s después de terminado el paso y se cerró a 19,4 s de haber empezado; en cambio, la de la base en claro, que bajaba datos en ese momento, se cerró en 0,2 s. El servicio las anota como cerradas por el cliente. Una conexión más, por la que solo habían pasado dos peticiones cortas antes de cerrar sesión, siguió abierta 74 s en total, hasta 67 s después de cerrar sesión. **El ensayo no establece la causa.** Con la réplica retenida no había nada que bajar por ellas, así que tampoco dice si, con datos en camino, el dispositivo los habría recibido o aplicado. Lo que sí se vio: entre el cierre de sesión y el nuevo acceso ni la API ni el servicio recibieron una petición nueva del dispositivo, las tablas de la base en claro quedaron vacías y, al volver, el estado fue el esperado.
- **Texto legible en el archivo vaciado.** Con todas las tablas en 0 filas, el archivo de la base en claro (4,5 MB) y su diario (`-wal`, 4,9 MB) todavía guardan texto legible: en el archivo, nombres de otras marcas del catálogo; en el diario, además, el nombre de la marca de prueba. Vaciar las tablas no quitó ese texto. No lo trae el paso: es el cierre de sesión de la base en claro, el mismo de «La base anterior y su cola», abajo. Lo observado precisa esa regla: las tablas quedan vacías, pero el archivo todavía contiene texto de lo que hubo. En el ensayo el archivo desapareció al completarse el paso, que lo retira.
- **Sesión ficticia abierta en la API.** El paquete se desinstaló sin cerrar sesión antes. La última sesión de la cuenta ficticia quedó abierta en la API de `dev` hasta que venza; no se revocó.

Límites: una sola corrida, una tablet por USB, los servicios en la misma computadora y una sola marca. El atraso fue la retención controlada, no uno real. Al cerrar sesión la API estaba disponible y la cola ya estaba vacía: cerrar sesión a medio paso sin API o con cambios sin subir no se ejerció. El cambio de negocio a medio paso sigue sin probarse en un dispositivo: mientras el paso corre, la pantalla de espera no deja llegar a «Tus negocios».

Evidencia privada en `D:\COMPANION\57y`, fuera del repositorio: los registros del servicio, del intermediario y de la retención, las capturas y tres copias de la base en claro (antes del paso, durante y tras cerrar sesión). Al terminar se detuvo el servicio aislado y se retiró su ranura de réplica; el servicio habitual no se tocó y sigue en 1.23.0, y `dev` quedó con las mismas marcas activas que al empezar. La transición se probó con bases ficticias aisladas; no se migraron bases de la instalación principal. No cambió el código.

**Volver a entrar mientras la sesión anterior todavía suelta su base (2026-12-22, solo prueba automática).** Del análisis del ensayo anterior salió una duda del ciclo de vida de la base, aparte del transporte: al cerrar sesión nadie esperaba a que la base terminara de soltarse, y `disconnect()` no regresa mientras un envío viaja. Se reprodujo con el ciclo real de `SyncProvider`, la sesión y la subida, sobre el doble de pruebas (SQLite en memoria, con dos instancias sobre el mismo archivo). Sin servicios, dispositivos, cuentas ni bases de `dev`.

1. La sesión tiene un envío en curso, retenido.
2. Cierra sesión. La limpieza de su base queda esperando a ese envío.
3. La misma persona vuelve a entrar al mismo negocio. La app abría de inmediato otra instancia sobre el mismo archivo y la entregaba a las pantallas.
4. La sesión nueva guarda un registro y deja una operación en cola.
5. El envío anterior termina. La limpieza de la sesión cerrada vaciaba el archivo: el registro y la operación de la sesión nueva desaparecían, con la base nueva todavía abierta y entregada.

Si el envío retenido terminaba aceptado, la subida de la instancia anterior mandaba además la operación de la sesión nueva antes de vaciar; si terminaba fallando, esa operación se perdía sin haberse mandado.

Corrección mínima, en `src/core/sync/SyncProvider.tsx`: la app anota, por archivo, la liberación que sigue en curso, y la siguiente apertura de ese mismo archivo espera a que termine. Otro archivo, de otra persona o de otro negocio, no espera. La regla de cierre de sesión no cambia. Tres pruebas nuevas: las dos del caso (el envío anterior falla o se acepta) fallan sin la corrección y pasan con ella; la tercera comprueba que quien entra a otro negocio abre su base de inmediato. Tres mutaciones de la corrección hacen fallar alguna. La suite queda en 890 pruebas en 64 archivos, con ESLint, Prettier y TypeScript sin avisos. Sin commit.

Límites:

- **Es una prueba automática, no evidencia en un dispositivo.** No se reprodujo en la tablet ni con el SDK real. Que el SDK deja abrir dos instancias sobre el mismo archivo sale de leer su adaptador, que abre varias conexiones por nombre; no se vio en un dispositivo.
- El doble de pruebas cambió para poder verlo: admite varias instancias sobre un mismo archivo, y su `disconnectAndClear` espera la desconexión retenida y vacía las tablas de verdad. La espera de `disconnect()` al envío la ata la propia prueba.
- **Si el envío anterior nunca regresa,** esa cuenta no ve su base en esa ejecución de la app mientras no regrese: la pantalla queda sin contenido, como mientras abre. No se agregó un plazo. Es una decisión abierta.
- No toca el transporte ni las conexiones que tardan en cerrarse, que siguen abiertas como observación.

**Bloqueo cuando la base no terminó de soltarse (2026-12-22, solo prueba automática).** La revisión de la corrección anterior encontró un caso sin cubrir: si la liberación fallaba, el error se descartaba y la siguiente entrada abría el archivo igual, sin saber cómo había quedado. Ahora, si la liberación falla por cualquier motivo:

- El fallo se anota por archivo, sin dejar un rechazo sin manejar.
- La siguiente entrada lo revisa después de esperar la liberación anterior y antes de abrir. Si está anotado, no abre: la app muestra el estado de siempre de una base que no abrió («La base de esta cuenta en este dispositivo no abrió. El archivo se conserva sin cambios.») y nada toca sus archivos.
- Los intentos siguientes sobre ese archivo siguen bloqueados mientras dure esa ejecución de la app. No hay plazo, desbloqueo ni excepciones.
- Otros archivos, de otra persona o de otro negocio, abren como siempre.

Por decisión del propietario, la alternativa conservadora se aplica también cuando lo único que falló fue borrar el archivo de una base cifrada que ya estaba vacía y cerrada.

El registro de liberaciones y bloqueos dejó de ser del módulo. Ese día quedó con el almacén de sesión, que sobrevive a que `SyncProvider` se desmonte al cerrar sesión; después se pasó a la función que abre las bases (abajo), porque ese almacén no dura lo que la ejecución de la app.

Cuatro pruebas nuevas, escritas antes del cambio. Las dos del bloqueo fallaban sin él; las otras dos fijan protecciones que ya estaban en el código y no tenían prueba:

| Prueba | Qué comprueba |
| --- | --- |
| No se pudo borrar el archivo | No se vuelve a abrir, tampoco al reintentar; otro negocio sí abre |
| El vaciado falla después de esperar a un envío | Quien ya esperaba esa liberación tampoco abre; los datos y la cola que había se conservan |
| Dos liberaciones seguidas del mismo archivo | Al terminar la primera, la segunda sigue anotada: la apertura siguiente espera a la última |
| Cambio de negocio durante la espera, ida y vuelta | La apertura que esperaba abre tarde, no entrega su base a nadie y la suelta; la base vigente se abre con esa ya cerrada |

Once mutaciones de la corrección, contadas las tres de antes, hacen fallar alguna prueba. Ninguna prueba existente cambió. La suite queda en 894 pruebas en 64 archivos, con ESLint, Prettier y TypeScript sin avisos. Sin commit.

Límites:

- **Es una prueba automática, no evidencia en un dispositivo.** No se vio una liberación fallida en la tablet ni con el SDK real. En las pruebas, que el vaciado falle o que cerrar tarde se simula con espías sobre el doble.
- **La recuperación no está validada.** No se probó qué pasa con un archivo bloqueado después de reiniciar la app, ni cómo sale una persona de ese estado. El bloqueo vive en memoria; el archivo queda como lo dejó la liberación fallida.
- El aviso es el genérico de una base que no abrió: no dice que el motivo fue la liberación anterior.

**Alcance del registro: de almacén de sesión a función de apertura (2026-12-22).** Una revisión en lectura encontró que el almacén de sesión no es una instancia única durante toda la ejecución. Lo conserva el estado de `SessionProvider`, que vive lo que viva el árbol de React, no lo que viva el JavaScript de la app.

Ruta identificada por lectura, con React Native 0.88.2 y Expo 58.1.3. No se provocó en un dispositivo:

- Cuando Android destruye la actividad con el proceso vivo, React Native detiene la superficie y desmonta el árbol (`ReactDelegate.onHostDestroy`, `ReactFabric.stopSurface`), pero no destruye la instancia de JavaScript: `ReactHostImpl.onHostDestroy` solo cambia su ciclo de vida, y el host es uno por proceso.
- La actividad nueva monta otro árbol en ese mismo JavaScript, y `SessionProvider` crea otro almacén de sesión.
- El manifiesto que genera la compilación declara como cambios que la actividad maneja sola `keyboard|keyboardHidden|orientation|screenSize|screenLayout|uiMode|smallestScreenSize|assetsPaths`. Un cambio fuera de esa lista, como el idioma, el tamaño de letra o el tamaño de pantalla del sistema, recrea la actividad según la documentación de Android.

Con el registro por almacén, el segundo árbol no sabía de una liberación pendiente ni de un bloqueo del primero y abría el archivo. Cerrar sesión, volver a entrar, cambiar de negocio y reintentar no cambian el almacén: usan el mismo objeto.

Corrección: el registro va con la función que abre las bases (`WeakMap<OpenDatabase, Releases>`). En la app esa función es siempre la misma mientras corre su JavaScript, así que el registro lo comparten todos los árboles y almacenes. Las pruebas pasan cada una su función y siguen aisladas, sin una función para vaciar el registro. Las reglas no cambiaron: espera por archivo, bloqueo tras cualquier fallo de la liberación, revisión después de esperar y antes de abrir, y la apertura que llega tarde no se entrega.

Dos pruebas nuevas, escritas antes del cambio, con dos árboles y dos almacenes de sesión sobre la misma función de apertura y el mismo archivo. Las dos fallaban con el registro por almacén y pasan con la corrección:

| Prueba | Qué comprueba |
| --- | --- |
| El segundo árbol espera la liberación pendiente del primero | No abre mientras la base anterior espera a su envío; abre con ella ya vacía y cerrada |
| El segundo árbol respeta el bloqueo que dejó una liberación fallida | No llama a abrir y muestra que la base no abrió; borrar el archivo se intentó una sola vez |

Las mutaciones anteriores no se repitieron. Ninguna prueba existente cambió. La suite queda en 896 pruebas en 64 archivos, con ESLint, Prettier y TypeScript sin avisos. Sin commit.

Límites:

- **La ruta de Android está identificada por lectura; las pruebas son automáticas.** Las pruebas montan y desmontan árboles en jest: no recrean una actividad ni usan el SDK real.
- Recrear la actividad con la sesión abierta, donde el árbol anterior deja pendiente el cierre de su base, usa el mismo registro pero no tiene prueba propia.
- Una recarga del JavaScript dentro del mismo proceso reinicia el registro, como cualquier dato en memoria.
- Este cambio no resuelve dos casos, que quedan en «Pendiente» por separado: dos pestañas del navegador sobre la misma base y el cierre de la base cifrada dentro del paso.

**El paso cancelado y la apertura siguiente (2026-12-22, solo prueba automática).** Al perderse la sesión con el paso a medias, el paso se cancela, pero no termina en ese momento: todavía cierra su base cifrada y descarta el archivo, la llave y la marca. Nadie esperaba a eso. El registro de liberaciones solo seguía a la base en claro, y el descarte solo conoce el nombre de la base cifrada, que la apertura siguiente vuelve a usar.

Secuencia reproducida con el doble de pruebas, con el cierre de la base cifrada detenido por una promesa controlada:

| Momento | Qué pasó con el código anterior |
| --- | --- |
| Paso en `preparando` y cierre de sesión | El paso se cancela; su base cifrada sigue sin cerrar |
| La misma cuenta vuelve a entrar | Abre su base sin esperar; el paso nuevo termina y la base cifrada nueva se entrega a las pantallas |
| Termina la limpieza del paso anterior | El dispositivo queda sin marca, sin llave y sin la base cifrada, que la app sigue usando |

Por lectura del código, en un dispositivo eso dejaría sin archivo a la base vigente, y lo que tuviera sin subir no sobreviviría a cerrar la app. No se vio en un dispositivo ni con el SDK real: en el doble el cierre se detiene a propósito.

Corrección:

- El paso se anota junto a la liberación de la base en claro que lo empezó, en el mismo registro por archivo. La apertura siguiente espera a las dos cosas: la base en claro suelta y el paso terminado, con su cierre y su descarte hechos.
- La base en claro se sigue soltando de inmediato, sin esperar al paso: al cerrar sesión sus datos se borran como antes.
- No hay espera circular: ni el paso ni la liberación esperan a la apertura siguiente; solo ella los espera.
- El paso ya no se traga un fallo al cerrar o descartar la base cifrada a medias. Cierra y después descarta. Si el cierre no se confirma, no descarta: el archivo, su llave y la marca se conservan. Si cerrar o descartar falla, rechaza. Las pantallas siguen con la base en claro, como en cualquier cancelación, y el archivo queda bloqueado al soltarla, con el bloqueo que ya existía. Vale también para un paso que falló su limpieza sin haberse cancelado: antes, la apertura siguiente repetía el descarte; ahora no abre en esa ejecución.
- Otro archivo, de otra persona o de otro negocio, no espera.

Cuatro pruebas nuevas, cada una escrita antes de su cambio. Las dos primeras fallaban con el código anterior; la tercera fija una protección que ya estaba; la cuarta se añadió después, a pedido del propietario, y fallaba mientras el paso descartaba aunque no hubiera cerrado:

| Prueba | Qué comprueba |
| --- | --- |
| La misma cuenta vuelve con el cierre anterior detenido | No hay segunda apertura mientras dura; al soltarlo, el cierre y el descarte anteriores terminan antes de la apertura nueva, y el paso nuevo conserva su base, su llave y su marca |
| El paso anterior no pudo descartar su base cifrada | El archivo queda bloqueado y la base cifrada, su llave y la marca se conservan |
| Otro negocio durante esa limpieza | Abre su base de inmediato |
| El paso anterior no pudo cerrar su base cifrada | El descarte no se llama; la base cifrada, su llave y la marca se conservan, y la siguiente apertura queda bloqueada |

Sin el rechazo del paso, la segunda prueba falla. Las mutaciones anteriores no se repitieron.

El doble de pruebas cambió en una cosa: reiniciar el dispositivo de prueba entrega ahora una función de apertura nueva, porque el registro vive en memoria y se pierde al cerrar la app. Seis pruebas existentes que simulan el cierre de la app con el paso atorado reutilizaban la misma función y, con la corrección, se quedaban esperando a un paso de una ejecución que ya no existía. Ninguna expectativa existente cambió.

La suite queda en 900 pruebas en 64 archivos, con ESLint, Prettier y TypeScript sin avisos. Sin commit.

Límites:

- **Es una prueba automática, no evidencia en un dispositivo.** El ensayo en la tablet del 2026-12-22 salió conforme, pero no fija este orden.
- Un paso cancelado que nunca termina, por una petición que no regresa, deja a la misma cuenta sin abrir esa base mientras dure esa ejecución. No hay plazo.
- La recuperación de un archivo bloqueado sigue sin validar.

**Segunda publicación del 2026-12-22:**

- Antes de publicar, `origin/main` seguía en `50d2b91` (companion-api) y `8c37d9e` (companion-app).
- **companion-api:** `origin/main` quedó en `20e199ab83efd243885c515eb1a9efc7971ff590`, un commit de documentación con este ADR y el README. Su CI pasó, con el paso «Contrato OpenAPI al día»: <https://github.com/AltairFer2/companion-api/actions/runs/51144201814>.
- **companion-app:** se publicó después, con el CI de la API ya en verde. `origin/main` quedó en `5b9621fd4328c3749d8e8fe7decf1ad40a4af799`, que incluye `e484a475afdf9e3c996113e89ed3e925584e270e`, con las correcciones, y su registro en el README. Su CI pasó: <https://github.com/AltairFer2/companion-app/actions/runs/51145077569>.
- Se publicó por hash exacto y sin forzar.
- Los cuatro bloques fechados de arriba, desde «Volver a entrar mientras la sesión anterior todavía suelta su base», dicen «Sin commit» porque describen cada sesión en su momento. El estado vigente es este: sus correcciones van juntas en `e484a47` y están publicadas.
- Publicar no activó nada. `EXPO_PUBLIC_LOCAL_DB_ENCRYPTION` y `EXPO_PUBLIC_LOCAL_DB_TRANSITION` siguen vacías y el servicio habitual de `dev` sigue en 1.23.0. La transición sigue sin autorizar.

Estado después de esta publicación, en tres partes que no se mezclan:

- **Correcciones implementadas, probadas y publicadas** (commit `e484a47` de companion-app). Están comprobadas solo con pruebas automáticas, 900 en 64 archivos, sin evidencia en un dispositivo:
  - La apertura espera a que la base anterior del mismo archivo termine de soltarse.
  - Si esa liberación falla, el archivo queda bloqueado en esa ejecución de la app.
  - El registro de esperas y bloqueos va por la función que abre las bases, no por el almacén de sesión.
  - La espera incluye al paso a cifrada cancelado, hasta que cierra y descarta su base.
  - Sin el cierre confirmado de la base cifrada a medias, no se descarta.
- **Decisiones del propietario que este ADR deja abiertas en Android.** Publicar las correcciones no decide ninguna:
  - Las propuestas 1, 2 y 3 de «Android: decisiones abiertas» y la decisión 4, que todavía no tiene propuesta. Aceptar la propuesta 2 fija un orden: no activa nada.
  - La revisión de las siete «Decisiones que tomó la implementación» del paso.
  - Del ciclo de liberación: si la espera lleva un plazo y cómo sale una persona de un archivo bloqueado.
  - De la marca ausente: cómo sale una persona del estado ambiguo y cómo recupera una base cifrada verificada que quedó sin marca.
- **Condiciones para activar en la instalación principal.** Esta publicación no cumple ni autoriza ninguna:
  - Las de «Lo que falta para autorizar la transición»: depender del modo de peticiones, que es alfa según el SDK, y la versión del servicio de `dev`.
  - Los pasos de la propuesta 2 de «Android: decisiones abiertas», en su orden y cada uno con su autorización. El primero es terminar lo que falta en «Pendiente».

Si se requiere convertir una base sin red, `sqlcipher_export` queda como alternativa por evaluar con datos ficticios. Antes de considerarla para PowerSync, hay que comprobar que conserva las operaciones pendientes, las llaves de idempotencia y el comportamiento al reconectar. Comparar el número de filas no basta.

### Android: decisiones abiertas (propuestas de implementación, 2026-12-20)

Las tres primeras son propuestas. Ninguna está hecha y cada una espera la decisión del propietario. La cuarta, el cierre forzado de la sesión, es una decisión aparte y todavía no tiene propuesta.

*Actualización del 2026-12-24:* el propietario decidió la 3 y la 4. La 3 no se aprobó como está escrita aquí: con pendientes, la base en claro se conserva y no hay camino de descarte. El detalle está en «Decisión sobre la base en claro con pendientes». La 1 y la 2 siguen como propuestas.

**1. Qué ofrecer cuando falta la llave de una base cifrada.** Hoy la app conserva el archivo y muestra el estado, pero esa persona no puede trabajar en ese negocio en ese teléfono. Propuesta:

- La pantalla del estado ofrece «Descartar los datos de este teléfono y descargarlos de nuevo». Nunca ocurre solo.
- La opción solo aparece cuando falta la llave. Si el almacén seguro falló o la base no abrió por otra causa, el problema puede ser pasajero: la pantalla ofrece «Reintentar» y no ofrece descartar.
- Antes de descartar, un diálogo explica que los cambios que esa cuenta no subió desde este teléfono en este negocio se pierden y no se pueden recuperar. Sin la llave no se puede saber cuántos son. El diálogo pide confirmar con una acción distinta de «Aceptar».
- Pide conexión antes de borrar, para no dejar a la persona sin datos y sin poder bajarlos.
- Borra solo el archivo de esa persona y ese negocio, con su `-wal`, su `-journal` y su `-shm`. Después crea una llave nueva y abre una base nueva, que baja todo de la API. Las bases de otras cuentas y negocios no se tocan.
- Pruebas: automáticas para cada camino, y en el HONOR con la compilación de prueba, quitando la llave como en la prueba anterior.

**2. Cuándo activar el cifrado en la instalación principal.** Propuesta, en este orden y cada paso con su autorización:

1. Terminar en la compilación de prueba lo que falta en «Pendiente»: altas e inactivaciones, otras tablas, varias transacciones, rechazos, conflictos y el rendimiento.
2. Implementar y probar con datos ficticios el paso de la base en claro a la cifrada (arriba), con su cola.
3. Agregar `"op-sqlite": { "sqlcipher": true }` al `package.json` del repositorio. El APK crece unos 5 MB. Instalar la compilación normal (`com.mitsu.companion`, con el complemento de Google) y probarla contra `dev`.
4. Activar la variable en `dev`, después en `test` y al final en producción. Hasta ese último paso, la configuración sigue rechazando el cifrado fuera de `dev`.

**3. La base en claro con cambios sin subir al cerrar sesión.** Hoy la base en claro se borra al salir aunque tenga cambios pendientes, y lo que no se subió se pierde sin aviso. Propuesta:

- Antes de cerrar sesión, la app cuenta los guardados pendientes de esa base. Sin pendientes, sale como hoy.
- Con pendientes, avisa cuántos son y que se perderán si sale, y ofrece tres caminos:
  - **Sincronizar y salir:** sube la cola ahora. Necesita conexión; sin ella, la app lo dice y deja elegir otro camino. Al terminar, vuelve a contar los pendientes:
    - Si quedan pendientes, porque se cortó la conexión o la subida falló, vuelve a avisar con los tres caminos.
    - **Si la cola quedó vacía pero la API rechazó algún cambio**, no sale. Hoy un cambio rechazado o en conflicto sale de la cola, y la app solo lo dice con un aviso pasajero, que se perdería al cerrar sesión. Por eso «cola vacía» no basta para salir.
      - La app muestra en un diálogo los cambios que la API no guardó, con su motivo: el mensaje de la API o, si es un conflicto de versión, que otro dispositivo cambió el registro antes.
      - Pide a la persona que decida antes de salir: «Quedarme para revisar», que cancela la salida, o «Salir de todos modos».
      - El diálogo aclara que esos cambios ya no se reintentan: el servidor no los guardó, y salir no los recupera ni los pierde.
      - Este diálogo también es una propuesta.
    - Si la cola quedó vacía y no hubo rechazos, sale como hoy.
  - **Cancelar la salida:** la sesión sigue abierta y no cambia nada.
  - **Confirmar el descarte:** una segunda confirmación, con una acción distinta de «Aceptar», que repite que esos cambios no se pueden recuperar. Después sale como hoy: borra los datos de la base, con su cola.
- La base en claro nunca se conserva al salir. Así, ningún dato queda sin cifrar en el teléfono después del cierre de sesión. La base cifrada sigue con su regla: con pendientes se conserva con su llave.
- El cierre forzado de la sesión no entra en esta propuesta: es la decisión 4.
- Pruebas: automáticas para los tres caminos, para la subida que deja pendientes y para el rechazo que deja la cola vacía; en el HONOR, con una edición sin conexión y con un cambio que la API rechace.
- Solo Android. La web conserva su comportamiento mientras no se decida la opción A o B.

**4. El cierre forzado de la sesión (decisión aparte, sin propuesta).** Es cuando la sesión termina sin que la persona la cierre: por ejemplo, la API rechaza la renovación o la cuenta deja de pertenecer al negocio. No hay a quién preguntar en ese momento.
- Hoy la base en claro se borra con su cola, sin aviso.
- La base cifrada se conserva con su llave si tiene pendientes.
- Falta decidir qué hacer con los pendientes de la base en claro en ese caso, y si la app debe avisar al volver a entrar. Se decide aparte de la propuesta 3.

### Web: la llave no puede quedarse en el navegador

La regla de la app es que la web solo recuerda la preferencia de tema: ni tokens ni llaves en `localStorage`, `sessionStorage` o IndexedDB. Por eso hay dos caminos:

| Opción | Cómo | Qué se gana | Qué cuesta |
|--------|------|-------------|------------|
| **A. La API entrega la llave con la sesión** (propuesta) | La API guarda una llave aleatoria por persona y negocio, cifrada en dos capas como cualquier dato sensible, y la entrega al abrir o renovar la sesión. La app la tiene solo en memoria. | La base en el navegador no se lee sin una sesión válida de esa persona en ese negocio. No cambia la regla de la web. | La web no abre la base sin conexión al recargar la página. Hoy tampoco puede: sin la API no hay sesión en el navegador. |
| **B. Web sin cifrar** | Se cifra solo en Android. | Nada que construir. | La copia local en el navegador queda en claro. |

La llave de A es aleatoria y se guarda, no se deriva de la llave maestra: así la rotación de llaves del servidor vuelve a cifrarla sin cambiar su valor, y la base del navegador sigue abriendo.

### Alcance de la protección de la opción A

**Protege:**

- La copia en el navegador mientras no haya una sesión abierta de su dueño: quien use la computadora después, copie el perfil del navegador o lea el disco no ve datos ni la cola.
- Las bases de otras personas o negocios que quedan en el mismo navegador (ver abajo): cada una con su llave, que solo recibe su dueño.

**No protege:**

- Lo que pasa con la sesión abierta. La llave está en la memoria de la pestaña: quien use esa pestaña, una extensión del navegador o un script inyectado ve lo mismo que la app.
- A quien ya tiene la sesión de la persona, por ejemplo con su cookie: la API le entregaría la llave.
- Los nombres de los archivos, que llevan el id del negocio y de la persona, ni su tamaño.
- Lo que ya salió de la app: lo que se ve en pantalla, se imprime o se exporta.
- El servidor: PostgreSQL tiene su propio cifrado en dos capas (plan técnico, sección 5) y no depende de esta llave.

**Costo para la cola:** sin su llave, la cola de una base tampoco se puede subir. Si la API deja de entregarla (la persona ya no pertenece al negocio, por ejemplo), lo que quedó sin subir en ese navegador se pierde.

## La base anterior y su cola (hecho y comprobado el 2026-12-18)

Una prueba en un mismo navegador encontró un cruce entre negocios: con una edición en cola, la cuenta 1 cerró el navegador sin salir y entró la cuenta 2 de otro negocio. La app abrió la misma base y **subió la edición de la cuenta 1 con la sesión de la cuenta 2**. La API la rechazó (`no_encontrado`, por el aislamiento entre negocios) y la cuenta 2 vio el aviso de un cambio que no era suyo. Si hubiera sido un alta, se habría creado en el negocio 2. Se corrigió así, sin depender del cifrado:

- **Una base por persona y negocio**: `companion_<entorno>_<negocio>_<persona>.db`. La app nunca abre, muestra ni sube la base de otra cuenta.
- **Cambiar de negocio** con la sesión abierta, en la misma pestaña: la base anterior se cierra y conserva sus datos y su cola, que suben cuando la persona vuelve a ese negocio. Desde el instante del cambio:
  - la app deja de entregar la base anterior a las pantallas, aunque la nueva todavía no termine de abrir;
  - el caché de datos en memoria de la app también es uno por persona y negocio: la pantalla empieza vacía y no muestra lo que el negocio anterior dejó en caché, ni siquiera mientras llega la consulta del nuevo;
  - la base anterior no pide token de sincronización ni sube su cola: justo antes de cada envío se confirma que la sesión sigue siendo de su dueño, y la transacción se queda en la cola sin darse por atendida;
  - la sesión cambia el token y el negocio en el mismo instante, para que esa revisión y el token con que sale la petición siempre coincidan;
  - una subida que ya viajaba cuando la persona cambió de negocio, y que la API rechaza porque cerró la sesión anterior, no se repite con el token nuevo después de renovar.

  Comprobado con pruebas automáticas de la app, no en un navegador: en `dev` ninguna cuenta de prueba pertenece a dos negocios. Al volver al negocio original, la operación pendiente sube una vez, con el token de ese negocio.
- **Cerrar el navegador sin salir** (o que la sesión venza con la app cerrada): la base se queda. Otra cuenta no la toca; la misma persona, al volver, sube su cola con su propia sesión. Comprobado: la edición en cola se aplicó una sola vez, con la cuenta 1.
- **Cerrar sesión** (o que la sesión termine con la app abierta): se borran los datos y la cola de esa base. **Lo que no se subió se pierde.** El archivo vacío queda en el navegador con su nombre.
- **Volver a entrar antes de que la base anterior termine de soltarse** (2026-12-22): la misma persona en el mismo negocio abre su base cuando la anterior terminó de vaciarse y cerrarse; otra persona u otro negocio no espera. Si la base anterior no terminó de soltarse porque su liberación falló, ese archivo no se vuelve a abrir en esa ejecución de la app y se conserva como quedó; la recuperación no está validada. La espera y el bloqueo se llevan por la función que abre las bases, no por el almacén de sesión, para que valgan también si Android recrea la pantalla sin reiniciar el JavaScript. La espera incluye al paso a cifrada que esa apertura haya empezado: cancelarlo no lo termina, y si no pudo cerrar o descartar su base cifrada el archivo queda bloqueado igual. Comprobado solo con pruebas automáticas (arriba); la ruta de Android está identificada por lectura.

Con la opción A, las bases que quedan de otras cuentas además van cifradas. Sin ella, quedan en claro hasta que su dueño vuelva y cierre sesión.

## Cierre documental de la subfase 5.7 (2026-12-22)

El propietario autorizó cerrar la subfase 5.7 de companion-app conforme a su alcance original: evaluar cómo cifrar el SQLite local y documentarlo en este ADR. El cierre es documental. No aprueba este ADR completo, no decide sus propuestas y no activa nada. Deja tres cosas distintas.

**1. Evaluación de Android: aceptada.** Queda aceptado que la evaluación está hecha y documentada aquí:

- Cómo se cifra: SQLCipher, compilado con `op-sqlite`, y una llave aleatoria por base (persona y negocio) guardada en el almacén seguro con `expo-secure-store` («Android: llave del dispositivo en el almacén seguro»).
- Qué se comprobó en dispositivos, con compilaciones de prueba aisladas y datos ficticios («Prueba local en Android»): la base cifrada reabre sin conexión con su llave y no se lee sin ella; la descarga inicial, la edición sin conexión, el reinicio y la subida de la cola funcionan sobre la base cifrada.
- Cuánto cuesta, medido en una sola tablet: alrededor de 0,1 s más hasta ver los productos y 5,06 MB más de APK.
- Qué no cubre: lo que sigue en «Pendiente».

Aceptar la evaluación significa que la subfase cumplió lo que pedía. No aprueba ninguna propuesta de este ADR ni autoriza usar el cifrado fuera de las compilaciones de prueba de `dev`.

**2. Decisiones operativas: siguen como propuestas.** Este cierre no aprueba ninguna, ni en bloque ni por separado. Cada una espera su propia decisión del propietario:

- Las cuatro de «Android: decisiones abiertas»: qué ofrecer cuando falta la llave (1), cuándo activar en la instalación principal (2), qué hacer con la base en claro con cambios sin subir al cerrar sesión (3) y el cierre forzado de la sesión (4), que todavía no tiene propuesta.
- Las siete «Decisiones que tomó la implementación» del paso de la base en claro a la cifrada. Están en el código, apagadas; cada una espera su revisión.
- Cómo sale una persona del estado ambiguo, cómo recupera una base cifrada verificada que quedó sin marca, cómo sale de un archivo bloqueado y si la espera de la apertura lleva un plazo.
- La opción A o B para la web.

Ningún descarte de datos queda autorizado: los que aparecen en las propuestas 1 y 3 son parte de esas propuestas.

**3. Activación en la instalación principal: sin autorizar.**

- El cifrado y el paso a la base cifrada siguen apagados: `EXPO_PUBLIC_LOCAL_DB_ENCRYPTION` y `EXPO_PUBLIC_LOCAL_DB_TRANSITION` están vacías.
- La instalación principal sigue sin cifrar, y no se migraron bases de la instalación principal.
- Activar requiere los pasos de la propuesta 2, cada uno con su autorización, y lo de «Lo que falta para autorizar la transición».

## Decisión sobre la base en claro con pendientes (2026-12-24)

El 2026-12-24 el propietario aprobó, junto con el diseño de la subfase 6.6 de companion-app (ventas sin conexión), qué pasa con una base en claro que tiene pendientes cuando la sesión termina o cambia. Resuelve la propuesta 3 y la decisión 4 de «Android: decisiones abiertas» y el punto 2 de «Pendientes que condicionan habilitaciones futuras». Vale para Android y para el navegador.

**Está decidido, no hecho.** Lo implementa la subfase 6.6 de companion-app. Mientras eso no ocurra, la app se sigue comportando como describe «La base anterior y su cola»: al cerrar sesión borra los datos y la cola.

Aquí «pendiente» es una transacción que sigue en la cola o una venta que la API rechazó y nadie ha atendido.

**1. Cierre de sesión voluntario.**

- Sin pendientes, sale como hoy y vacía la base.
- Con pendientes, la app dice cuántos son y ofrece tres caminos: «Sincronizar y salir», «Salir y dejar pendientes en este dispositivo» y «Cancelar».
- No hay camino de descarte.
- Si la persona deja los pendientes, la base se cierra y se conserva con su cola. Suben cuando esa misma cuenta vuelve a entrar a ese negocio en ese equipo.
- Cambiar de usuario es un cierre de sesión y sigue esta regla. La cola de cada persona solo sube con su propia sesión.

**2. Cierre forzado de la sesión.** Es cuando la sesión termina sin que la persona la cierre: vence, la API rechaza la renovación o la cuenta deja de pertenecer al negocio. No hay a quién preguntar, así que aplica la misma regla sin diálogo:

- Con pendientes, la base se cierra y se conserva. Sin pendientes, se vacía como hoy.
- La pantalla de acceso avisa cuántos cambios quedaron en el equipo y que subirán cuando esa cuenta vuelva a entrar.

**3. Cambio de negocio.** La base anterior ya se cierra con su cola y sube al volver; eso no cambia. Se agrega un aviso cuando hay pendientes: «Sincronizar antes», «Cambiar de todos modos» o «Cancelar».

**4. Constancia de las ventas rechazadas.** Hoy un cambio que la API rechaza sale de la cola con un aviso pasajero. Para una venta ya cobrada eso no basta:

- Antes de dar la transacción por atendida, la venta completa se guarda en una tabla que solo existe en el dispositivo, con el motivo que dio la API.
- La app muestra un aviso que no se va solo y una lista de ventas por atender, con la hora, el total cobrado, los pagos y el motivo.
- «Reintentar» vuelve a poner en la cola la misma venta, con el mismo identificador y una llave nueva.
- «Dar por atendida» pide el permiso `ventas.venta.cancelar` y una confirmación. Marca el registro; no lo borra.
- La lista no edita ventas. El rechazo de otros cambios (una marca o un producto, por ejemplo) sigue como hoy.

**5. Límite aceptado: una persona revocada con pendientes.** Si la persona deja de pertenecer al negocio, sus pendientes se quedan en el archivo de ese equipo y no hay forma de subirlos, porque la cola solo sube con la sesión de su dueño. No se borran, pero recuperarlos no está diseñado.

**Qué cambia frente a la propuesta 3:**

- No se aprueba «La base en claro nunca se conserva al salir». Con pendientes se conserva, que es la regla que ya tenía la base cifrada.
- No se aprueba el camino «Confirmar el descarte». Ningún descarte de datos queda autorizado.
- El diálogo de rechazos al salir se sustituye por la constancia del punto 4: una venta rechazada cuenta como pendiente.

**Costo aceptado.** Una base en claro con pendientes se queda sin cifrar en el equipo después de cerrar sesión, hasta que su dueño vuelva y suba la cola. Guarda el catálogo, los nombres de los clientes y las ventas de sus sucursales; no guarda teléfonos ni correos. Hoy ya ocurre lo mismo al cerrar el navegador sin salir y al cambiar de negocio.

**Lo que esta decisión no toca:**

- El cifrado sigue apagado. No se activa ni se autoriza el paso a la base cifrada.
- Siguen abiertas las propuestas 1 y 2, la salida de un archivo bloqueado, la opción A o B para la web y el caso de dos pestañas del navegador sobre la misma base.

## Pendientes que condicionan habilitaciones futuras

Es la lista que enlaza el tablero de companion-app. Agrupa por tema lo que sigue abierto después del cierre documental; el detalle de cada punto está en «Pendiente», abajo, y en las secciones que se citan. Cerrar la 5.7 y la Fase 5 de la app no resuelve ninguno. No hace falta resolverlos todos para empezar la Fase 6 de la app: cada uno condiciona solo lo que se indica.

**1. Recuperación de bases y llaves.**

- Qué falta:
  - decidir qué ofrecer cuando falta la llave de una base cifrada (propuesta 1);
  - decidir cómo sale una persona del estado ambiguo y cómo recupera una base cifrada verificada que quedó sin marca;
  - decidir cómo sale de un archivo bloqueado y si la espera de la apertura lleva un plazo; la recuperación de un archivo bloqueado no está validada, ni tras reiniciar la app;
  - los casos reales de pérdida de la llave: respaldo y restauración de Android en otro teléfono y un almacén de llaves invalidado.
- Condiciona: activar el cifrado o el paso a la base cifrada en una instalación con datos reales.
- La espera y el bloqueo por archivo también actúan con el cifrado apagado. No borran nada, pero lo que quede sin subir en un archivo bloqueado no tiene una salida validada. Por eso se cita en el punto 2.

**2. Cierre de sesión con operaciones pendientes y cierre forzado.**

- Hoy, con la base en claro: al cerrar sesión, o cuando la sesión termina con la app abierta, se borran los datos y la cola. Lo que no se subió se pierde sin aviso. Un cambio que la API rechaza o que entra en conflicto sale de la cola con un aviso pasajero.
- Decidido el 2026-12-24 («Decisión sobre la base en claro con pendientes»): con pendientes, la base en claro se conserva al cerrar sesión y en el cierre forzado, sin descarte; las ventas rechazadas dejan constancia en el dispositivo.
- Qué falta: implementarlo y probarlo en companion-app, dentro de la subfase 6.6. Hasta entonces vale lo que dice «Hoy».
- Condiciona: habilitar la venta sin conexión, la subfase 6.6 de la app. De esta lista, es el punto que afecta directamente a que una venta hecha sin conexión se conserve, y aplica con la configuración actual.
- No impide desarrollar la Fase 6. Es una condición antes de habilitar ese flujo.

**3. Dependencia alfa y versión del servicio.**

- Qué falta: decidir si se depende del modo de peticiones, que es alfa según el SDK, y si se actualiza el servicio de `dev`, que sigue en 1.23.0 y no ofrece ese modo («Lo que falta para autorizar la transición»).
- Condiciona: autorizar el paso de la base en claro a la cifrada. Con ese paso apagado, la app no usa el modo de peticiones.

**4. Pruebas pendientes en dispositivo.**

- Qué falta, del paso a la base cifrada: el cambio de negocio a medio paso y el cierre de sesión a medio paso sin API o con cambios sin subir.
- Qué falta, del ciclo de liberación de bases: volver a entrar mientras la base anterior todavía se suelta, la recreación de la actividad de Android y el cierre de la base cifrada dentro del paso. Sus correcciones están publicadas en `e484a47` y comprobadas solo con pruebas automáticas.
- Qué falta, del cifrado: la compilación normal de la app con SQLCipher activo, una llave que no abre su base con el formato actual, un conflicto en un campo del producto desde otro dispositivo, y el rendimiento en otro dispositivo, con un catálogo mayor y midiendo la memoria.
- También siguen abiertas las tres observaciones del ensayo del 2026-12-22.
- Fuera del cifrado, «Pendiente» conserva además la prueba de la inactivación vencida con dos transacciones simultáneas y en un dispositivo. No condiciona ninguna habilitación de esta lista.
- Condiciona: activar el cifrado en la instalación principal. Son parte de los pasos 1 y 3 de la propuesta 2.
- Las correcciones del ciclo de liberación ya actúan con el cifrado apagado. Verlas en un dispositivo no es requisito para empezar la Fase 6; queda anotado que hoy solo las respaldan pruebas automáticas.

**5. Decisión de cifrado web.**

- Qué falta: elegir la opción A o la B («Web: la llave no puede quedarse en el navegador»). Si se elige la A, faltan también su implementación y sus pruebas en el navegador.
- Condiciona: cifrar la base en el navegador. Mientras no se decida, esa base queda en claro. No condiciona Android.
- Aparte, no se analizó el caso de dos pestañas del navegador sobre la misma base. No se demostró ningún efecto. Queda anotado para cuando se habilite la venta sin conexión en el navegador.

## Escritorio de Windows (2026-12-26)

El escritorio usa el mismo motor web que el navegador ([ADR 0006](0006-powersync-en-tauri.md)). Su base queda en claro en `%LOCALAPPDATA%\<identificador>\EBWebView`: se comprobó que se leen textos del catálogo en sus archivos. Le aplica la misma decisión abierta de la web, la opción A o la B; no se probó cifrarla.

Dos ventanas del programa sobre la misma base, cada una con su propia conexión (`enableMultiTabs: false`), escribieron a la vez 200 filas cada una: quedaron las 400 y la base íntegra. Eso solo vale para el escritorio y para esa opción; las dos pestañas del navegador siguen sin analizarse.

## Pendiente

- Decisión del propietario sobre la web y el escritorio (A o B).
- Las decisiones de Android en «Propuesta». Dos siguen como propuestas: qué ofrecer cuando falta la llave y cuándo activar el cifrado en la instalación principal. Las otras dos, qué hacer con la base en claro que tiene cambios sin subir al cerrar sesión y el cierre forzado de la sesión, quedaron decididas el 2026-12-24 («Decisión sobre la base en claro con pendientes»). Falta implementarlas y probarlas en companion-app, en la subfase 6.6.
- **Conflictos en las presentaciones:** la falla del 2026-12-20 y el aviso falso con dos guardados seguidos desde un solo dispositivo quedaron corregidos ese mismo día, en companion-api y en la app, y comprobados en el HONOR con `cifrada2`. Commits `753e8dd` (companion-api) y `1893685` (companion-app), publicados el 2026-12-21. La instalación principal todavía no tiene el cambio.
- **Inactivación vencida:** corregida en companion-api el 2026-12-21 (commit `7983ae4`, publicado ese día) y probada solo con pruebas automáticas en el orden edición → inactivación (arriba). Falta una prueba con dos transacciones simultáneas y verla en un dispositivo. La app no cambió su código; su `schema.ts` generado ya trae la descripción nueva del contrato (commit `1893685`, publicado).
- Con la base cifrada ya se probaron en Android: altas, inactivaciones, otras tablas (marcas y categorías), varias transacciones en cola, una operación que la API rechaza y un conflicto de versión en el precio de una presentación. Falta un conflicto en un campo del propio producto desde otro dispositivo.
- La pérdida de la llave solo se simuló quitando su entrada de SecureStore. Faltan los casos reales: respaldo y restauración de Android en otro teléfono y un almacén de llaves invalidado.
- Una llave que no abre su base (por ejemplo, otra llave con el mismo nombre) está cubierta por pruebas automáticas. En la tablet solo se comprobó con la base de llave cruda de la prueba de formato (2026-12-21): se rechaza y el archivo se conserva. Falta con la llave en el formato actual.
- El rendimiento: ya hay una comparación con y sin cifrado en la tablet (2026-12-21, arriba), repetida ese día con dos APK no depurables de `9bb1783`, la llave cruda y un catálogo de 1 000 productos, hasta ver los productos en pantalla (arriba): alrededor de 0,1 s más con cifrado y 5,06 MB más de APK. Son tiempos aproximados, de una sola tablet y sin red real; faltan otro dispositivo, un catálogo mayor y la memoria. La llave cruda (`x'…'`) ya se probó: baja la apertura de PowerSync de 1640 a 164 ms (2026-12-21, arriba). La compatibilidad con las bases ya cifradas quedó resuelta en la copia c57: cada base usa su entrada tal como se guardó (2026-12-21, arriba). Ya está integrado en companion-app y comprobado con un APK del repositorio, incluida una entrada inválida con una operación pendiente (2026-12-21, arriba). Va en el commit `0d5a838`, publicado el 2026-12-21.
- **Unidades de medida sin conexión:** corregido en companion-app el 2026-12-21 (arriba). En la tablet se comprobaron la apertura en frío sin red y los dos casos de reconexión, con el formulario abierto y estando en Inicio (arriba). Commits `9bb1783` (companion-app) y `b106674` (companion-api, este ADR), publicados el 2026-12-21. Los demás catálogos fijos de la API siguen sin copia en el dispositivo.
- Instalar y probar la compilación normal de la app (con el complemento de Google y su paquete) con SQLCipher activo. Hoy solo se comprobó que compila sin él.
- Lo mismo en el navegador si se elige la opción A.
- El paso de la base actual a la cifrada (arriba). Está implementado en companion-app desde el 2026-12-21, apagado tras `EXPO_PUBLIC_LOCAL_DB_TRANSITION`, y probado con pruebas automáticas y en la tablet contra el servicio aislado (arriba). Commits `4cd8b17` (companion-app) y `2987a57` (companion-api, este ADR), publicados el 2026-12-22. La transición se probó con bases ficticias aisladas; no se migraron bases de la instalación principal. No está autorizado. Faltan: la revisión de las decisiones que tomó la implementación y de sus límites, la decisión sobre el modo de peticiones, que es alfa, y la actualización del servicio de `dev`. El cierre de sesión durante `preparando` se ensayó en la tablet el 2026-12-22 (arriba), con resultado conforme. De ese ensayo quedan abiertos: por qué el servicio siguió con conexiones de sincronización del dispositivo abiertas hasta 14 s después de cerrar sesión y si por ellas puede llegar algo cuando la réplica no está retenida; el texto legible que queda en el archivo en claro y en su diario después de vaciar las tablas; y la sesión ficticia que quedó abierta en la API de `dev`. Siguen sin ensayo en un dispositivo el cambio de negocio a medio paso y el cierre de sesión a medio paso sin API o con cambios sin subir. Volver a entrar con la misma cuenta mientras la base anterior todavía se suelta quedó corregido el 2026-12-22 solo con pruebas automáticas (arriba), en el commit `e484a47` de companion-app, publicado ese día: falta verlo en un dispositivo y decidir si la espera lleva un plazo. Si esa liberación falla, el archivo queda bloqueado mientras dure esa ejecución de la app (arriba, también solo con pruebas automáticas): la recuperación no está validada, ni tras reiniciar la app ni de otra forma, y cómo sale una persona de ese estado sigue sin decidirse.
- **Edición de un registro recién dado de alta:** si se edita antes de que baje su primera versión, con conexión o sin ella, la edición sale con `version: null`, la API la rechaza con `datos_invalidos` y el cambio se pierde con un aviso pasajero (2026-12-21, arriba). Reproducido en la app completa con marcas. Corregido en companion-app el 2026-12-21 (arriba): la edición sale encadenada al alta que la API aceptó, con la versión 1. Una inactivación que se quedaría sin versión comprobada ya no se manda: se avisa para repetirla. Probado con una regresión de diecisiete casos y, en la tablet, con marcas, una categoría y un producto con dos presentaciones. La versión inicial, de la que ahora depende la app, la fijan dos pruebas nuevas de companion-api. Commits `b4eaf46` y `0e6b43a` (companion-app) y `3e5b854` (companion-api), publicados el 2026-12-22. La que la versión publicada ya hubiera preparado sin versión se descarta con el mismo aviso.
- **Recreación de la actividad de Android con el proceso vivo:** identificada por lectura el 2026-12-22 (arriba). El registro de liberaciones y bloqueos ya no depende del almacén de sesión, comprobado con pruebas automáticas (commit `e484a47` de companion-app, publicado el 2026-12-22). Falta provocarla en un dispositivo.
- **Dos pestañas del navegador sobre la misma base:** cada pestaña corre su propio JavaScript, con su almacén de sesión y su registro, y las dos abren el mismo archivo. Ningún registro en memoria lo cubre, ni antes ni después del cambio del 2026-12-22. No se analizó cómo coordina el SDK web las pestañas ni se reprodujo un efecto.
- **Cierre de la base cifrada dentro del paso a cifrada:** revisado el 2026-12-22 (arriba). Al cancelarse el paso, su cierre y su descarte no pasaban por el registro y podían borrar la base, la llave y la marca de un paso nuevo de la misma cuenta. Corregido ese día solo con pruebas automáticas (commit `e484a47` de companion-app, publicado el 2026-12-22): la apertura siguiente espera también al paso anterior. Falta verlo en un dispositivo; el ensayo en la tablet del 2026-12-22 salió conforme, pero no fija ese orden. Un paso cancelado que nunca termina deja esa base sin abrir en esa ejecución: si esa espera lleva un plazo sigue sin decidirse.

## Consecuencias

- Con la opción A, la API guarda una llave por persona y negocio, cifrada en dos capas, y la entrega con la sesión; nunca va en un registro de errores.
- La llave de Android vive solo en el almacén seguro del sistema; no se sube a ningún lado.
- Una base cifrada que no abre (le falta su llave o la llave no la abre) no se descarta: se conserva el archivo y la app muestra el estado. Si se decide ofrecer descartarla y bajarla de nuevo, su cola se pierde y la app debe avisarlo antes.
