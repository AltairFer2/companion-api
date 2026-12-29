# Convenciones de la base de datos

**Estado:** tercera versión, del 2026-12-13. El propietario confirmó los nueve puntos que estaban pendientes y agregó cuatro reglas: hora de los servidores, cifrado de la información sensible, bases por entorno y carpeta de migraciones. Quedan por confirmar los puntos de la [sección 21](#21-pendiente-de-confirmar). Nada de esto está implementado todavía.

Aplica a la base de operación `companion_pos_<entorno>`. El modelo tabla por tabla está en [erd.md](erd.md).

## 1. Reglas del propietario

Estas reglas no se discuten ni se cambian sin que el propietario lo pida.

1. Los esquemas de la base **no tienen que coincidir** con los módulos del backend ni del frontend.
2. **Todo en la base va en español.** Nada en inglés: esquemas, tablas, columnas, restricciones y valores guardados.
3. **Todo en minúsculas.**
4. Las tablas se llaman `[esquema]_[tabla]`.
5. La llave primaria se llama `id_[tabla]_pk` y cada llave foránea `id_[tabla]_fk`.
6. Toda llave lleva restricción con nombre: `[tabla]_pk` para la primaria y `[tabla]_fk[número]` para las foráneas.
7. La base está **siempre normalizada**.
8. Siempre existe un esquema `cat` con los catálogos, por ejemplo el de estatus.
9. Todas las tablas llevan cuatro campos de auditoría: `creado_por`, `creado_en`, `actualizado_por` y `actualizado_en`.
10. Existe una **bitácora de auditoría** que dice siempre quién modificó la base, cuándo y desde qué dirección IP. La escriben disparadores, con **un registro del antes y otro del después**; la API los junta y los muestra como uno solo.
11. Existe un esquema de propiedades del sistema, donde vive la regla de permisos que se asigna al dar de alta a un usuario.
12. Las conexiones a la base se configuran solo con variables de entorno.
13. Tres usuarios de base de datos: **supervisor** (todos los permisos), **solo lectura** y **lectura y actualización** (incluye insertar). El sistema se conecta únicamente con los dos últimos.
14. **Jamás se borra un registro**, salvo que lo haga el supervisor. Se maneja un estatus activo o inactivo, y el frontend muestra solo lo activo.
15. **No se crean índices** hasta que una tabla pase de un millón de registros.
16. **La hora de los servidores es siempre UTC-6.**
17. **Toda la información sensible se cifra dos veces:** con una llave maestra que vive en las variables de entorno y nunca cambia, y con una llave que se rota automáticamente cada vez que se decida. Las llaves que rotan se guardan en una tabla del esquema `sis`. Al rotar, el proceso descifra todo y lo vuelve a cifrar.
18. **La base de desarrollo es local. La de pruebas vive en la nube** y se define cuando exista.
19. **Los cambios a la base se escriben en SQL**, en la carpeta `migraciones` de la API, con un archivo numerado por cada commit. Si una migración ya se aplicó pero todavía no se hace commit, los cambios siguientes van en ese mismo archivo.

## 2. Esquemas

Son cuatro. El criterio es qué clase de dato guarda cada uno y quién puede tocarlo, no a qué módulo de código pertenece.

| Esquema | Qué guarda | Quién lo modifica |
|---------|-----------|-------------------|
| `cat` | Catálogos de valores fijos, iguales para todos los negocios: estatus, tipos, estados, unidades de medida | Solo el supervisor, por migración |
| `sis` | Propiedades del sistema: negocios, sucursales, usuarios, roles y permisos, dispositivos, sesiones, propiedades configurables, planes y llaves de cifrado | La API |
| `ope` | La operación de cada negocio: productos, inventario, ventas, caja, clientes, compras, finanzas y mensajería | La API |
| `aud` | La bitácora de auditoría | Nadie. La escribe la base sola (sección 10) |

Los dieciséis módulos de código siguen existiendo en el backend, pero no definen el nombre de las tablas. En [erd.md](erd.md) cada tabla indica qué módulo la administra.

## 3. Nombres

- **Todo en minúsculas**, con guion bajo, sin acentos ni `ñ` (`sesion`, `bitacora`, `direccion_ip`).
- **Esquema:** tres letras.
- **Tabla:** `<esquema>_<tabla>`, en singular. Ejemplos: `cat_estatus`, `sis_usuario`, `ope_producto`.
- **El nombre de la tabla sin su prefijo es único en toda la base.** No puede haber un `ope_movimiento` y un `sis_movimiento`, porque las llaves se nombran sin el prefijo.
- **Llave primaria:** `id_<tabla>_pk`. Ejemplo: `id_producto_pk`.
- **Llave foránea:** `id_<tabla>_fk`, con el nombre de la tabla a la que apunta. Ejemplo: `id_negocio_fk`.
- **Dos llaves foráneas a la misma tabla:** se agrega el papel antes del sufijo. Ejemplo: `id_sucursal_origen_fk` e `id_sucursal_destino_fk`. Igual cuando la tabla se apunta a sí misma: `id_categoria_padre_fk`.
- **Restricciones:**

| Restricción | Nombre | Ejemplo |
|-------------|--------|---------|
| Llave primaria | `<tabla>_pk` | `producto_pk` |
| Llave foránea | `<tabla>_fk<n>`, numeradas en el orden de las columnas | `producto_fk1` |
| Unicidad | `<tabla>_uq<n>` | `variante_uq1` |
| Validación | `<tabla>_ck<n>` | `impuesto_ck1` |

- **Columnas:** las fechas con hora terminan en `_en` (`ocurrida_en`, `vence_en`). Los booleanos se leen como afirmación (`controla_inventario`, `es_predeterminado`). Un dato cifrado termina en `_cifrado` y su huella de búsqueda en `_huella` (sección 16).

Ejemplo completo:

```sql
CREATE TABLE ope.ope_producto (
    id_producto_pk        uuid          NOT NULL,
    id_negocio_fk         uuid          NOT NULL,
    id_categoria_fk       uuid,
    id_tipo_producto_fk   smallint      NOT NULL,
    id_unidad_medida_fk   smallint      NOT NULL,
    nombre                varchar(150)  NOT NULL,
    descripcion           text,
    controla_inventario   boolean       NOT NULL,
    url_imagen            text,
    id_estatus_fk         smallint      NOT NULL,
    version               integer       NOT NULL,
    creado_por            uuid          NOT NULL,
    creado_en             timestamptz   NOT NULL,
    actualizado_por       uuid          NOT NULL,
    actualizado_en        timestamptz   NOT NULL,
    CONSTRAINT producto_pk  PRIMARY KEY (id_producto_pk),
    CONSTRAINT producto_fk1 FOREIGN KEY (id_negocio_fk)       REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT producto_fk2 FOREIGN KEY (id_categoria_fk)     REFERENCES ope.ope_categoria (id_categoria_pk),
    CONSTRAINT producto_fk3 FOREIGN KEY (id_tipo_producto_fk) REFERENCES cat.cat_tipo_producto (id_tipo_producto_pk),
    CONSTRAINT producto_fk4 FOREIGN KEY (id_unidad_medida_fk) REFERENCES cat.cat_unidad_medida (id_unidad_medida_pk),
    CONSTRAINT producto_fk5 FOREIGN KEY (id_estatus_fk)       REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT producto_fk6 FOREIGN KEY (creado_por)          REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT producto_fk7 FOREIGN KEY (actualizado_por)     REFERENCES sis.sis_usuario (id_usuario_pk)
);
```

## 4. Columnas comunes

Toda tabla lleva estas columnas, además de las propias:

| Columna | Tipo | Para qué |
|---------|------|----------|
| `id_<tabla>_pk` | `uuid` (`smallint` en `cat`) | Llave primaria |
| `id_estatus_fk` | `smallint` → `cat_estatus` | Activo o inactivo. Sustituye al borrado (sección 7) |
| `version` | `integer` | Empieza en 1 y sube en cada cambio. Decide los conflictos de la sincronización: gana el servidor |
| `creado_por` | `uuid` → `sis_usuario` | Quién creó el registro |
| `creado_en` | `timestamptz` | Cuándo se creó |
| `actualizado_por` | `uuid` → `sis_usuario` | Quién lo modificó por última vez. Al crear es igual a `creado_por` |
| `actualizado_en` | `timestamptz` | Cuándo se modificó por última vez. Al crear es igual a `creado_en` |

- Los cuatro campos de auditoría y `version` **los llena la base con un disparador**, a partir del usuario de la sesión (sección 10). La aplicación no puede olvidarlos ni falsearlos.
- `creado_en` y `actualizado_en` son la hora del servidor. La hora en que ocurrió una venta hecha sin conexión se guarda aparte, en `ocurrida_en`.
- Lo que hace un proceso automático queda a nombre del **usuario de sistema**, un registro sembrado en `sis_usuario`.
- Dos tablas no llevan `id_estatus_fk`: `cat_estatus` (no puede apuntarse a sí misma) y `aud_bitacora` (nunca se modifica).

## 5. Llaves

- En `sis`, `ope` y `aud` la llave primaria es un **UUIDv7** que genera quien crea el registro, incluido un dispositivo sin conexión. Así una venta hecha offline ya tiene su identificador definitivo y reenviarla no la duplica.
- En `cat` la llave primaria es un `smallint` con valores fijos que se siembran en la migración (por ejemplo, 1 es activo y 2 es inactivo). El código los referencia por constante y son iguales en todos los entornos.
- Cómo se genera UUIDv7 en el servidor y en cada cliente se confirma en el plan técnico (subfase 1.5).

## 6. Normalización

La base se diseña en tercera forma normal:

- Ningún valor repetido que pueda vivir en un catálogo. Los estados, tipos y unidades son tablas de `cat`, no textos sueltos.
- Ninguna lista dentro de una columna. Los atributos de una variante (color, talla) y los límites de un plan son tablas, no JSON.
- Ninguna referencia "a cualquier tabla" con un par tipo e identificador. Un movimiento de inventario apunta con una llave foránea propia a la partida que lo originó.

Excepciones, cada una con su motivo. Las cuatro primeras las aprobó el propietario el 2026-12-13; la quinta sale de su instrucción sobre la bitácora.

| Excepción | Motivo |
|-----------|--------|
| `id_negocio_fk` se repite en las tablas hijas (por ejemplo, en la partida de una venta), y también `id_sucursal_fk` donde aplica | El aislamiento entre negocios y las reglas de PowerSync filtran fila por fila y no pueden hacer un `JOIN` con la tabla padre |
| Una venta guarda el precio, la tasa de impuesto, el costo y sus totales | Son una foto del momento. Cambiar después el catálogo no debe alterar una venta pasada |
| `ope_existencia` guarda un saldo que podría calcularse sumando movimientos | El dispositivo necesita la existencia sin conexión y no recibe todo el historial |
| JSON en tres tablas técnicas: la copia del registro en `aud_bitacora`, el contenido de `sis_evento_pendiente` y la respuesta de `sis_llave_idempotencia` | Guardan una copia de un registro o de un mensaje cuya forma cambia según la tabla. No son datos del negocio que se consulten por campo |
| Los dos registros de un cambio en `aud_bitacora` (antes y después) repiten quién, cuándo y desde dónde | El propietario pidió un registro del antes y otro del después. Cada uno se entiende solo, sin depender del otro |

## 7. Nunca se borra

- "Borrar" desde la aplicación es poner `id_estatus_fk` en inactivo. Reactivar es volver a ponerlo en activo.
- El usuario con el que se conecta la API **no tiene permiso de `DELETE` ni de `TRUNCATE`**. Aunque el código tuviera un error, la base lo rechaza.
- Solo el supervisor puede borrar, a mano y fuera del sistema. Ese borrado también queda en la bitácora.
- El frontend muestra solo lo activo. La API filtra por activo de forma predeterminada.
- Las tablas de relación siguen la misma regla: quitarle un permiso a un rol inactiva la fila y devolvérselo la reactiva.
- Un valor único (por ejemplo, el SKU dentro de un negocio) sigue ocupado aunque su registro esté inactivo. Para reutilizarlo se reactiva el registro.
- **Estatus y estado no son lo mismo.** El estatus es activo o inactivo y lo tienen todas las tablas. El estado es la etapa de un documento (una venta completada o cancelada, un traspaso enviado o recibido) y tiene su propio catálogo: `cat_estado_venta`, `cat_estado_traspaso`.

## 8. Usuarios de base de datos y conexiones

| Usuario | Permisos | Quién lo usa |
|---------|----------|--------------|
| `companion_supervisor` | Todos. Es dueño de los esquemas y de las tablas, y no está sujeto al aislamiento entre negocios | Una persona, para aplicar migraciones y para mantenimiento. **No es una conexión del sistema** |
| `companion_escritura` | Lectura y actualización: `SELECT`, `INSERT` y `UPDATE` en `sis` y `ope`; solo `SELECT` en `cat` y `aud`. Sin `DELETE` ni `TRUNCATE` | La API y sus tareas en segundo plano |
| `companion_lectura` | Solo `SELECT`, y solo sobre las tablas de la publicación `powersync`, completas. Lleva además el atributo de replicación, que PowerSync exige | El servicio de PowerSync. Más adelante, el DWH |

- El sistema tiene exactamente dos conexiones: la de escritura y la de lectura.
- La conexión de lectura ve los datos de todos los negocios, porque PowerSync replica la base completa y reparte a cada dispositivo lo suyo con sus reglas de sincronización. Por eso **la API nunca atiende una petición con esa conexión**.
- `companion_lectura` no puede leer las tablas con secretos (PIN, sesiones, credenciales de dispositivo, llaves de cifrado) ni los datos cifrados: no se le otorgan.
- PowerSync copia cada tabla con `SELECT *`, así que el permiso es por tabla y no por columna. Por eso **una tabla que baja a los dispositivos no guarda datos sensibles**: van en una tabla aparte que no baja (por ejemplo `ope_cliente_contacto`). `sis.publicar_para_dispositivos`, que llama `sis.preparar_tabla(..., true)`, se niega a publicar una tabla con columnas `_cifrado`, `_huella`, `hash_`, `id_llave_cifrado_fk` o `llave_envuelta`. Ver [ADR 0004](adr/0004-sincronizacion-con-powersync.md).
- Cada entorno tiene sus propios usuarios y contraseñas. Todo se lee de variables de entorno y nada se sube al repositorio.

## 9. Aislamiento entre negocios

- Toda tabla que pertenece a un negocio lleva `id_negocio_fk`.
- Cada una tiene Row-Level Security activada y forzada:

```sql
ALTER TABLE ope.ope_producto ENABLE ROW LEVEL SECURITY;
ALTER TABLE ope.ope_producto FORCE ROW LEVEL SECURITY;

CREATE POLICY aislamiento_negocio ON ope.ope_producto
    TO companion_escritura
    USING (id_negocio_fk = current_setting('app.id_negocio', true)::uuid)
    WITH CHECK (id_negocio_fk = current_setting('app.id_negocio', true)::uuid);

CREATE POLICY lectura_replicacion ON ope.ope_producto
    FOR SELECT TO companion_lectura
    USING (true);
```

- Si `app.id_negocio` no está definido, la conexión de escritura no ve ninguna fila. Falla cerrado.
- La API define `app.id_negocio` al abrir cada transacción, con el negocio del token. Nunca con un valor que envíe el cliente.
- Unas pocas tablas son globales y no llevan `id_negocio_fk`: todo `cat`, y en `sis` las de `sis_negocio`, `sis_usuario`, `sis_identidad`, `sis_permiso`, `sis_propiedad`, `sis_plan`, `sis_plan_limite`, `sis_migracion`, `sis_llave_cifrado` y `sis_rotacion_llave`. Hacen falta antes de saber a qué negocio entra la persona o son de la plataforma.

## 10. Bitácora de auditoría

- Cada alta, cambio, inactivación o borrado en cualquier tabla queda en `aud.aud_bitacora`.
- **La escribe la base con un disparador**, no la aplicación. Así también queda registrado lo que haga el supervisor a mano, y ningún camino del código puede saltársela.
- **Un registro del antes y otro del después.** Cada uno guarda la copia completa del registro en ese momento:

| Operación | Registros que escribe |
|-----------|-----------------------|
| Alta | Uno: el después |
| Cambio, inactivación o reactivación | Dos: el antes y el después |
| Borrado (solo el supervisor) | Uno: el antes |

- Los dos registros de un mismo cambio comparten `id_operacion`. **La API los junta con ese dato y los entrega como un solo registro**, con su antes y su después.
- Al abrir cada transacción, la API le dice a la base quién está operando con variables de sesión: `app.id_usuario`, `app.direccion_ip`, `app.id_dispositivo`, `app.id_negocio` y `app.origen`. El disparador las lee.
- Si esas variables no existen (alguien conectado directo a la base), se registra el usuario de base de datos y la dirección IP de la conexión.
- Cada registro guarda: quién (`creado_por`), cuándo (`creado_en`), dirección IP, dispositivo, operación, si es el antes o el después, esquema, tabla, identificador del registro y la copia del registro.
- Nadie puede modificarla: la API solo tiene `SELECT` sobre `aud`. El disparador escribe con los permisos de su dueño.
- Los hashes (PIN, tokens) se excluyen de la copia. Los datos cifrados se copian tal cual, cifrados: la bitácora nunca guarda un dato sensible en claro.
- Un mismo disparador genérico sirve para todas las tablas. Otro llena los cuatro campos de auditoría y `version`.

## 11. Índices

- **No se crea ningún índice** hasta que una tabla pase de un millón de registros. Tampoco sobre las llaves foráneas ni sobre `id_negocio_fk`.
- La única excepción no se puede evitar: PostgreSQL crea un índice interno para cada llave primaria y cada restricción de unicidad, porque sin él no puede garantizarlas.
- Al llegar una tabla al millón, el primer índice a evaluar es el de `id_negocio_fk`, que es por donde filtra todo.

## 12. Tipos de datos

| Dato | Tipo | Ejemplo |
|------|------|---------|
| Importes | `numeric(14,2)` | Total de una venta |
| Precio y costo unitario | `numeric(14,4)` | Un tornillo de $0.3750 |
| Cantidades | `numeric(14,3)` | 1.250 kg |
| Tasas | `numeric(7,4)` | IVA 16 % se guarda como `0.1600` |
| Fechas con hora | `timestamptz` | Sección 13 |
| Textos cortos | `varchar(n)` | Nombres y claves |
| Textos libres | `text` | Notas y descripciones |
| Teléfonos que no son de una persona | `varchar(16)` en formato E.164 | El de una sucursal: `+5215512345678` |
| Dato cifrado y su huella | `bytea` | Sección 16 |
| Dirección IP | `inet` | Bitácora |

Nunca se usan tipos de punto flotante para dinero ni cantidades. Cada negocio opera en una sola moneda.

## 13. Hora de los servidores

- **Los servidores trabajan siempre en UTC-6**, fijo todo el año, sin horario de verano: PostgreSQL, la API y sus tareas en segundo plano.
- Se configura con la zona de desplazamiento fijo, no con el nombre de una ciudad, para que nunca dependa de un cambio de ley. En PostgreSQL y en Django esa zona se llama `Etc/GMT+6` (el signo va invertido por convención: `GMT+6` significa UTC-6).
- Las fechas con hora son `timestamptz`: guardan el instante exacto y la base las entrega en UTC-6.
- Una prueba verifica al arrancar que la base y la API estén en UTC-6.
- La app muestra cada hora en la zona de la sucursal (`cat_zona_horaria`), que puede no ser la del servidor.

## 14. Tablas de solo agregar

Ventas, partidas, pagos, movimientos de inventario, movimientos de caja y la bitácora no se editan después de creados. Un error se corrige con un registro nuevo que lo revierte: una devolución, un ajuste, una cancelación que cambia el estado. Así casi no hay conflictos al sincronizar y el historial es confiable.

## 15. Existencias

La verdad del inventario son los movimientos (`ope_movimiento_inventario`). La existencia por sucursal (`ope_existencia`) es el saldo de esos movimientos, guardado para consultarlo rápido y para bajarlo a los dispositivos.

## 16. Cifrado de la información sensible

### Dos capas

| Capa | Llave | Dónde vive | Cambia |
|------|-------|------------|--------|
| Primera | **Llave maestra** | Variable de entorno `COMPANION_LLAVE_MAESTRA`, distinta en cada entorno. Nunca en la base ni en el repositorio | Nunca |
| Segunda | **Llave de rotación** | Tabla `sis.sis_llave_cifrado` | Cada vez que se decida |

- Un dato sensible se cifra primero con la llave maestra y el resultado se vuelve a cifrar con la llave de rotación vigente. Para leerlo hacen falta las dos.
- **El cifrado lo hace la API**, antes de guardar. La llave maestra nunca llega a la base, ni en una consulta ni en un registro de errores.
- La llave de rotación se guarda en su tabla **cifrada a su vez con la llave maestra**. Quien obtenga solo una copia de la base no puede descifrar nada.
- Algoritmo: AES-256-GCM, con un valor aleatorio distinto en cada cifrado. Cada dato queda atado a su tabla, su columna y su registro, de modo que copiar un dato cifrado a otra fila se detecta al descifrar. La biblioteca se fija en el plan técnico (subfase 1.5).

### Cómo se ve en una tabla

| Columna | Tipo | Para qué |
|---------|------|----------|
| `<dato>_cifrado` | `bytea` | El dato con sus dos capas de cifrado |
| `<dato>_huella` | `bytea` | Solo donde hay que buscar por ese dato o exigir que sea único: una huella que permite comparar por igualdad sin descifrar. Se calcula con la llave maestra, así que no cambia al rotar |
| `id_llave_cifrado_fk` | `uuid` → `sis_llave_cifrado` | Con qué llave de rotación está cifrado el registro. Nulo si el registro no tiene ningún dato sensible |

Con la huella se puede buscar un cliente por su teléfono exacto, pero no por una parte del teléfono.

### Qué es información sensible

- **Se cifra:** los teléfonos y los correos de personas (clientes, usuarios, empleados, contactos de proveedores, invitaciones, el destino de cada ticket y el número de la cuenta de WhatsApp). La lista exacta de columnas está en [erd.md](erd.md).
- **No se cifra:** los nombres (hacen falta para buscar, ordenar y trabajar sin conexión), los importes, los datos públicos de una sucursal y los hashes, que ya son irreversibles.
- Ningún dato sensible se guarda en claro en otro lado: ni en la bitácora, ni en los eventos pendientes, ni en las respuestas guardadas para idempotencia.
- Qué entra en la lista necesita confirmación del propietario (punto N1 de la sección 21).

### Rotación automática

- La propiedad del sistema `dias_rotacion_llave_cifrado` dice cada cuántos días se rota. El supervisor también puede lanzar una rotación en cualquier momento.
- Una tarea diaria revisa si ya toca. Cuando toca:
  1. Crea una llave nueva en `sis_llave_cifrado` y abre un registro en `sis_rotacion_llave`. Desde ese momento todo dato nuevo se cifra con la llave nueva.
  2. Recorre por lotes cada tabla con datos sensibles. De cada registro **descifra las dos capas y vuelve a cifrar** con la llave nueva.
  3. Cuando ya ningún registro usa la llave anterior, la retira (queda inactiva) y cierra la rotación.
- Si el proceso se interrumpe, continúa donde se quedó: le basta buscar los registros que siguen apuntando a la llave anterior.
- La rotación no cuenta como un cambio del negocio: no sube `version` ni toca `actualizado_por` y `actualizado_en`. Sí queda en la bitácora, con el origen "rotación de llaves".
- **Las llaves retiradas no se borran.** La bitácora guarda copias cifradas con la llave que estaba vigente en su momento, y sin esa llave no podrían leerse.

### En los dispositivos

- Las columnas cifradas y las huellas **no bajan a los dispositivos**. La conexión de solo lectura no las puede leer.
- La app obtiene un dato sensible pidiéndolo a la API, con conexión y con permiso. Cómo captura un dispositivo sin conexión el teléfono de un cliente nuevo se define en el plan técnico.

## 17. Bases por entorno

| Entorno | Dónde vive la base | Estado |
|---------|--------------------|--------|
| `dev` | En el equipo local, con Docker | Se crea en la Fase 3 |
| `test` | En la nube | Se define cuando exista. Mientras tanto no se levanta |

- Cada entorno tiene sus tres usuarios de base de datos, su llave maestra y sus contraseñas, todo en variables de entorno.
- pytest crea y borra su propia base temporal. Nunca toca la de `dev` ni la de `test`.

## 18. Migraciones

La estructura de la base se escribe en SQL, en la carpeta `migraciones/` de la API. Las reglas de uso están en [migraciones/README.md](../migraciones/README.md):

- Un archivo numerado por cada commit que cambie la base: `0001_<descripcion>.sql`, `0002_<descripcion>.sql`.
- **Mientras el cambio no tenga commit, se sigue editando el mismo archivo.** Con el commit, el archivo queda cerrado y el siguiente cambio abre el número que sigue.
- Cada archivo tiene su reversa en `migraciones/reversa/`, con el mismo nombre.
- Las aplica un comando propio, con el usuario supervisor, y quedan registradas en `sis_migracion`.

## 19. Django y los esquemas

El propietario dejó a criterio cambiar de tecnología si Django no soportaba varios esquemas, y aceptó el resultado el 2026-12-13: **Django se queda.**

- **La estructura de la base se escribe en SQL** (sección 18). Solo así se controlan al detalle los nombres de las restricciones, los esquemas, los permisos, los disparadores y la ausencia de índices. Las migraciones automáticas de Django generan sus propios nombres e índices.
- Los modelos de Django solo **leen y escriben** tablas que ya existen. No las crean ni las alteran.
- Como el nombre de cada tabla ya incluye su esquema y es único en toda la base, la conexión declara los cuatro esquemas en su ruta de búsqueda y no hace falta ningún truco.
- Django no crea tablas internas en inglés: no se usan su panel de administración, sus sesiones ni sus migraciones.

Esto se demuestra con una prueba de concepto en la Fase 3, antes de construir sobre ello: migraciones, pruebas con base temporal, aislamiento entre negocios y replicación de PowerSync.

## 20. Base en español, código en inglés

- El código del backend y del frontend sigue en inglés, como fija el proyecto. Cada modelo declara a qué tabla y a qué columnas en español corresponde.
- Una prueba compara los modelos contra la base real y falla si alguno no coincide.
- Los valores que se guardan en la base también van en español: las claves de permisos (`catalogo.producto.inactivar`) y los tipos de evento (`venta.completada`).
- El nombre de la base, `companion_pos_<entorno>`, viene fijado desde el planteamiento y se conserva.

## 21. Pendiente de confirmar

Confirmado por el propietario el 2026-12-13:

| # | Punto | Respuesta |
|---|-------|-----------|
| P1 | Reparto en esquemas | Cuatro: `cat`, `sis`, `ope` y `aud` |
| P2 | Mayúsculas | Todo en minúsculas |
| P3 | Nombre de las restricciones | `<tabla>_pk`, `<tabla>_fk<n>`, `<tabla>_uq<n>` y `<tabla>_ck<n>` |
| P4 | Dos llaves foráneas a la misma tabla | `id_<tabla>_<papel>_fk` |
| P5 | Alcance de "lectura y actualización" | Incluye insertar |
| P6 | Cómo se escribe la bitácora | Con disparadores: un registro del antes y otro del después, que la API junta |
| P7 | Excepciones a la normalización | Aprobadas |
| P8 | Idioma de los valores guardados | Todo en español |
| P9 | Tecnología | Django se queda |

Nuevos, por las reglas 16 a 19. Están aplicados con la recomendación indicada; basta con señalar lo que se quiera cambiar.

| # | Punto | Aplicado |
|---|-------|----------|
| N1 | Qué es información sensible | Teléfonos y correos de personas. Los nombres y los importes no se cifran, porque dejarían de poder buscarse, ordenarse y usarse sin conexión |
| N2 | Cómo se guarda la hora | `timestamptz` con los servidores fijos en UTC-6. Cada hora se muestra en la zona de la sucursal |
| N3 | Cada cuánto se rota la llave | Propiedad `dias_rotacion_llave_cifrado`, con 90 días de inicio |
| N4 | Llaves retiradas | Se conservan inactivas, para poder leer las copias antiguas de la bitácora |
| N5 | La rotación y la bitácora | Volver a cifrar un registro sí escribe su antes y su después en la bitácora. Cada rotación la hace crecer en dos registros por cada dato sensible |
| N6 | Búsqueda por dato cifrado | Solo por valor exacto, con la huella. No se puede buscar por una parte del teléfono o del correo |

## 22. Lo que no existe en esta base

- Nada de facturación electrónica: sin RFC del cliente ni datos de timbrado. La única clave del SAT es la de `cat_forma_pago`, solo como catálogo (decisión del propietario del 2026-12-29).
- Nada del DWH: vive en otra base y está en pausa.
- Nada de Mitsu Asistente: vive en su propia base.
