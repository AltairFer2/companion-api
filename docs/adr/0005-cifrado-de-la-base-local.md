# ADR 0005: Cifrado de la base local de los dispositivos

**Estado:** propuesto (2026-12-18). La opción A para web queda como propuesta; falta la decisión del propietario. El cifrado no está activado: la base local de la app hoy se guarda sin cifrar. Lo que sí está hecho y comprobado es el trato de la base anterior y su cola (abajo).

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

   Cambia la compilación nativa: hace falta una compilación de desarrollo (ya hace falta para `op-sqlite`).
2. **Web.** `@powersync/web` cifra con SQLite3MultipleCiphers (ChaCha20 por omisión). La llave va dentro de `database`; puesta en otro lugar se ignora y se crea una base sin cifrar (docs.powersync.com, «JavaScript Web», sección de cifrado):

   ```ts
   new PowerSyncDatabase({ schema, database: { dbFilename, encryptionKey } });
   ```

3. La documentación no da cifras de rendimiento ni de tamaño para ninguno de los dos.

## Propuesta

### Android: llave del dispositivo en el almacén seguro

- La app genera una llave aleatoria de 32 bytes por cada base (persona y negocio) y la guarda con `expo-secure-store`, respaldado por el almacén de llaves de Android, igual que el token de renovación.
- Con la llave en el dispositivo, la base abre sin conexión: es lo que pide la operación sin internet.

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
- Avisar antes de cerrar sesión si hay cambios sin subir, en vez de perderlos sin decirlo.
- La compilación de desarrollo de Android, que también falta para la subfase 2.1 y el inicio de sesión de la 3.3.
- Al activar el cifrado, el archivo cambia de nombre: una base que ya existe sin cifrar no se convierte; la nueva baja completa de PowerSync. Antes de cerrar la subfase se comprueba en Android y en el navegador que el archivo no se lee sin la llave.

## Consecuencias

- Con la opción A, la API guarda una llave por persona y negocio, cifrada en dos capas, y la entrega con la sesión; nunca va en un registro de errores.
- La llave de Android vive solo en el almacén seguro del sistema; no se sube a ningún lado.
- Una base que no abre con su llave se descarta y se baja de nuevo; su cola se pierde y la app debe avisarlo.
