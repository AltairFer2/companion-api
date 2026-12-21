# ADR 0005: Cifrado de la base local de los dispositivos

**Estado:** propuesto (2026-12-18; Android revisado el 2026-12-20). La opción A para web queda como propuesta; falta la decisión del propietario. El cifrado no está activado: la base local de la app hoy se guarda sin cifrar. En Android se comprobó, con apps de prueba aisladas en el HONOR, que una base cifrada con SQLCipher reabre sin conexión con su llave de SecureStore y que no se lee sin ella; y, con una compilación de la app completa contra `dev`, que la descarga inicial, la edición sin conexión, el reinicio y la subida de la cola funcionan sobre la base cifrada (abajo). El cifrado ya está en el código de la app, apagado: solo se activa en `dev`, con una variable, en una compilación de prueba que traiga SQLCipher y para bases nuevas. La instalación principal sigue sin cifrar. Lo que sí está hecho y comprobado es el trato de la base anterior y su cola.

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

- **Lo que entró al código de companion-app (sin commit).**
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
- **El arreglo, en companion-app (sin commit).**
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

## Propuesta

### Android: llave del dispositivo en el almacén seguro

- La app genera una llave aleatoria de 32 bytes por cada base (persona y negocio) y la guarda con `expo-secure-store`, respaldado por el almacén de llaves de Android, igual que el token de renovación.
- Con la llave en el dispositivo, la base abre sin conexión: es lo que pide la operación sin internet.
- Al cerrar sesión con la cola vacía se borran la base y su llave. Con cambios sin subir se conservan las dos y la app lo avisa; suben cuando esa persona vuelve a ese negocio.
- Si falta la llave de una base que existe, la base no se abre ni se borra: la app muestra el estado y no sube nada.

### Android: paso de la base actual a una cifrada sin perder la cola

Hoy cada persona en cada negocio tiene `companion_<entorno>_<negocio>_<persona>.db` en claro, con su cola de cambios sin subir (`ps_crud`). Ni SQLCipher ni PowerSync cifran una base que ya existe: la base cifrada es otro archivo, con otro nombre. La propuesta, en este orden:

1. **Con cambios pendientes:** se mantiene la base en claro de esa persona y negocio. Su cola se sube por el flujo habitual al reconectar. Confirma los rechazos antes de continuar, porque una cola vacía por sí sola no demuestra que el servidor aceptó todas las operaciones.
2. **Al quedar la cola vacía:** espera a que termine cualquier subida en curso y detén las escrituras y la sincronización de la base en claro. Comprueba de nuevo que la cola esté vacía. Abre la base cifrada con su llave y espera a que PowerSync termine su descarga inicial. Verifica que la base cifrada se pueda reabrir con su llave y que corresponda a la misma persona, negocio y entorno.
3. **Cambio de base:** usa la base cifrada después de registrarla como lista. Retira la base en claro y sus archivos auxiliares cuando el cambio esté confirmado. Si se interrumpe antes de ese punto, la base original sigue disponible y la cola conserva su estado. Al reintentar, el proceso comprueba cuál de las dos bases quedó activa antes de habilitar escrituras.

Si se requiere convertir una base sin red, `sqlcipher_export` queda como alternativa por evaluar con datos ficticios. Antes de considerarla para PowerSync, hay que comprobar que conserva las operaciones pendientes, las llaves de idempotencia y el comportamiento al reconectar. Comparar el número de filas no basta.

### Android: decisiones abiertas (propuestas de implementación, 2026-12-20)

Las tres primeras son propuestas. Ninguna está hecha y cada una espera la decisión del propietario. La cuarta, el cierre forzado de la sesión, es una decisión aparte y todavía no tiene propuesta.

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

Con la opción A, las bases que quedan de otras cuentas además van cifradas. Sin ella, quedan en claro hasta que su dueño vuelva y cierre sesión.

## Pendiente

- Decisión del propietario sobre la web (A o B).
- Las decisiones de Android en «Propuesta». Tres tienen propuesta: qué ofrecer cuando falta la llave, cuándo activar el cifrado en la instalación principal y qué hacer con la base en claro que tiene cambios sin subir al cerrar sesión (incluido el diálogo ante un rechazo que deja la cola vacía). La cuarta, el cierre forzado de la sesión, todavía no tiene propuesta.
- Con la base cifrada, falta probar en Android:
  - altas e inactivaciones;
  - otras tablas;
  - varias transacciones en cola;
  - una operación que la API rechace;
  - un conflicto con un cambio hecho desde otro dispositivo.
- La pérdida de la llave solo se simuló quitando su entrada de SecureStore. Faltan los casos reales: respaldo y restauración de Android en otro teléfono y un almacén de llaves invalidado.
- Una llave que no abre su base (por ejemplo, otra llave con el mismo nombre) solo está cubierta por pruebas automáticas, no en el teléfono.
- El rendimiento: tiempo de la descarga inicial y de abrir la base, y el aumento del APK, con la app real y no con la variante de prueba.
- Instalar y probar la compilación normal de la app (con el complemento de Google y su paquete) con SQLCipher activo. Hoy solo se comprobó que compila sin él.
- Lo mismo en el navegador si se elige la opción A.
- El paso de la base actual a la cifrada (arriba), con sus pruebas, cuando se active el cifrado. No se ha probado: esta prueba empezó con una base nueva y no migró ninguna.

## Consecuencias

- Con la opción A, la API guarda una llave por persona y negocio, cifrada en dos capas, y la entrega con la sesión; nunca va en un registro de errores.
- La llave de Android vive solo en el almacén seguro del sistema; no se sube a ningún lado.
- Una base cifrada que no abre (le falta su llave o la llave no la abre) no se descarta: se conserva el archivo y la app muestra el estado. Si se decide ofrecer descartarla y bajarla de nuevo, su cola se pierde y la app debe avisarlo antes.
