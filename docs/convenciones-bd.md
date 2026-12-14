# Convenciones de la base de datos

**Estado:** segunda versión, rehecha con las reglas que dictó el propietario el 2026-12-13. Falta su confirmación de los puntos de la [sección 17](#17-pendiente-de-confirmar). Nada de esto está implementado todavía.

Aplica a la base de operación `companion_pos_<entorno>`. El modelo tabla por tabla está en [erd.md](erd.md).

## 1. Reglas del propietario

Estas reglas no se discuten ni se cambian sin que el propietario lo pida.

1. Los esquemas de la base **no tienen que coincidir** con los módulos del backend ni del frontend.
2. **Todo en la base va en español.** Nada en inglés: esquemas, tablas, columnas, restricciones y valores de catálogo.
3. Las tablas se llaman `[esquema]_[tabla]`.
4. La llave primaria se llama `id_[tabla]_PK` y cada llave foránea `id_[tabla]_FK`.
5. Toda llave lleva restricción con nombre: `[tabla]_PK` para la primaria y `[tabla]_FK[número]` para las foráneas.
6. La base está **siempre normalizada**.
7. Siempre existe un esquema `cat` con los catálogos, por ejemplo el de estatus.
8. Todas las tablas llevan cuatro campos de auditoría: `creado_por`, `creado_en`, `actualizado_por` y `actualizado_en`.
9. Existe una **bitácora de auditoría** que dice siempre quién modificó la base, cuándo y desde qué dirección IP.
10. Existe un esquema de propiedades del sistema, donde vive la regla de permisos que se asigna al dar de alta a un usuario.
11. Las conexiones a la base se configuran solo con variables de entorno.
12. Tres usuarios de base de datos: **supervisor** (todos los permisos), **solo lectura** y **lectura y actualización**. El sistema se conecta únicamente con los dos últimos.
13. **Jamás se borra un registro**, salvo que lo haga el supervisor. Se maneja un estatus activo o inactivo, y el frontend muestra solo lo activo.
14. **No se crean índices** hasta que una tabla pase de un millón de registros.

## 2. Esquemas

Son cuatro. El criterio es qué clase de dato guarda cada uno y quién puede tocarlo, no a qué módulo de código pertenece.

| Esquema | Qué guarda | Quién lo modifica |
|---------|-----------|-------------------|
| `cat` | Catálogos de valores fijos, iguales para todos los negocios: estatus, tipos, estados, unidades de medida | Solo el supervisor, por migración |
| `sis` | Propiedades del sistema: negocios, sucursales, usuarios, roles y permisos, dispositivos, sesiones, propiedades configurables, planes | La API |
| `ope` | La operación de cada negocio: productos, inventario, ventas, caja, clientes, compras, finanzas y mensajería | La API |
| `aud` | La bitácora de auditoría | Nadie. La escribe la base sola (sección 10) |

Los dieciséis módulos de código siguen existiendo en el backend, pero ya no definen el nombre de las tablas. En [erd.md](erd.md) cada tabla indica qué módulo la administra.

## 3. Nombres

- **Esquema:** tres letras en minúsculas.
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

- **Columnas:** en minúsculas con guion bajo, sin acentos ni `ñ` (`sesion`, `bitacora`, `direccion_ip`). Las fechas con hora terminan en `_en` (`ocurrida_en`, `vence_en`). Los booleanos se leen como afirmación (`controla_inventario`, `es_predeterminado`).
- **Mayúsculas:** PostgreSQL guarda en minúsculas todo nombre que no vaya entre comillas. Por eso `_PK` y `_FK` se escriben `_pk` y `_fk`. La regla es la misma; escribirlos en mayúsculas obligaría a entrecomillar cada consulta.
- **Sobre el punto 5:** el propietario escribió `[tabla]_FK` también para la llave primaria. Se toma como `[tabla]_PK`.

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

Excepciones, cada una con su motivo. Necesitan el visto bueno del propietario:

| Excepción | Motivo |
|-----------|--------|
| `id_negocio_fk` se repite en las tablas hijas (por ejemplo, en la partida de una venta), y también `id_sucursal_fk` donde aplica | El aislamiento entre negocios y las reglas de PowerSync filtran fila por fila y no pueden hacer un `JOIN` con la tabla padre |
| Una venta guarda el precio, la tasa de impuesto, el costo y sus totales | Son una foto del momento. Cambiar después el catálogo no debe alterar una venta pasada |
| `ope_existencia` guarda un saldo que podría calcularse sumando movimientos | El dispositivo necesita la existencia sin conexión y no recibe todo el historial |
| JSON en tres tablas técnicas: el antes y el después de `aud_bitacora`, el contenido de `sis_evento_pendiente` y la respuesta de `sis_llave_idempotencia` | Guardan una copia de un registro o de un mensaje cuya forma cambia según la tabla. No son datos del negocio que se consulten por campo |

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
| `companion_lectura` | Solo `SELECT`, y solo sobre las tablas publicadas para sincronizar. Lleva además el atributo de replicación, que PowerSync exige | El servicio de PowerSync. Más adelante, el DWH |

- El sistema tiene exactamente dos conexiones: la de escritura y la de lectura.
- La conexión de lectura ve los datos de todos los negocios, porque PowerSync replica la base completa y reparte a cada dispositivo lo suyo con sus reglas de sincronización. Por eso **la API nunca atiende una petición con esa conexión**.
- `companion_lectura` no puede leer las tablas con secretos (PIN, sesiones, credenciales de dispositivo): no se le otorgan.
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
- Unas pocas tablas son globales y no llevan `id_negocio_fk`: todo `cat`, y en `sis` las de `sis_negocio`, `sis_usuario`, `sis_identidad`, `sis_permiso`, `sis_propiedad`, `sis_plan`, `sis_plan_limite` y `sis_migracion`. Hacen falta antes de saber a qué negocio entra la persona o son de la plataforma.

## 10. Bitácora de auditoría

- Cada alta, cambio, inactivación o borrado en cualquier tabla escribe una fila en `aud.aud_bitacora`.
- **La escribe la base con un disparador**, no la aplicación. Así también queda registrado lo que haga el supervisor a mano, y ningún camino del código puede saltársela.
- Al abrir cada transacción, la API le dice a la base quién está operando con variables de sesión: `app.id_usuario`, `app.direccion_ip`, `app.id_dispositivo`, `app.id_negocio` y `app.origen`. El disparador las lee.
- Si esas variables no existen (alguien conectado directo a la base), se registra el usuario de base de datos y la dirección IP de la conexión.
- La bitácora guarda: quién (`creado_por`), cuándo (`creado_en`), dirección IP, dispositivo, operación, esquema, tabla, identificador del registro y los valores anteriores y nuevos.
- Nadie puede modificarla: la API solo tiene `SELECT` sobre `aud`. El disparador escribe con los permisos de su dueño.
- Los valores secretos (hashes) se excluyen de la copia que guarda la bitácora.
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
| Fechas con hora | `timestamptz` en UTC | Se muestran en la zona horaria de la sucursal |
| Textos cortos | `varchar(n)` | Nombres y claves |
| Textos libres | `text` | Notas y descripciones |
| Teléfonos | `varchar(16)` en formato E.164 | `+5215512345678` |
| Dirección IP | `inet` | Bitácora |

Nunca se usan tipos de punto flotante para dinero ni cantidades. Cada negocio opera en una sola moneda.

## 13. Tablas de solo agregar

Ventas, partidas, pagos, movimientos de inventario, movimientos de caja y la bitácora no se editan después de creados. Un error se corrige con un registro nuevo que lo revierte: una devolución, un ajuste, una cancelación que cambia el estado. Así casi no hay conflictos al sincronizar y el historial es confiable.

## 14. Existencias

La verdad del inventario son los movimientos (`ope_movimiento_inventario`). La existencia por sucursal (`ope_existencia`) es el saldo de esos movimientos, guardado para consultarlo rápido y para bajarlo a los dispositivos.

## 15. Django y los esquemas

El propietario dejó a criterio cambiar de tecnología si Django no soportaba varios esquemas. **Django se queda.** Con estas reglas el problema desaparece:

- **La estructura de la base se escribe en SQL**, en archivos numerados dentro del repositorio. Solo así se controlan al detalle los nombres de las restricciones, los esquemas, los permisos, los disparadores y la ausencia de índices. Las migraciones automáticas de Django generan sus propios nombres e índices.
- Los modelos de Django solo **leen y escriben** tablas que ya existen. No las crean ni las alteran.
- Como el nombre de cada tabla ya incluye su esquema y es único en toda la base, la conexión declara los cuatro esquemas en su ruta de búsqueda y no hace falta ningún truco.
- Las migraciones las aplica un comando propio, con el usuario supervisor, y quedan registradas en `sis_migracion`. Cada una trae su archivo para deshacerla.
- Django no crea tablas internas en inglés: no se usan su panel de administración, sus sesiones ni sus migraciones.

Esto se demuestra con una prueba de concepto en la Fase 3, antes de construir sobre ello: migraciones, pruebas con base temporal, aislamiento entre negocios y replicación de PowerSync.

## 16. Base en español, código en inglés

- El código del backend y del frontend sigue en inglés, como fija el proyecto. Cada modelo declara a qué tabla y a qué columnas en español corresponde.
- Una prueba compara los modelos contra la base real y falla si alguno no coincide.
- Los valores que se guardan en la base también van en español: las claves de permisos (`catalogo.producto.inactivar`) y los tipos de evento (`venta.completada`).
- El nombre de la base, `companion_pos_<entorno>`, viene fijado desde el planteamiento y se conserva.

## 17. Pendiente de confirmar

Todo está aplicado con la recomendación indicada. Basta con señalar lo que se quiera cambiar.

| # | Punto | Aplicado |
|---|-------|----------|
| P1 | Reparto en esquemas | Cuatro: `cat`, `sis`, `ope` y `aud` |
| P2 | Mayúsculas en los sufijos | En minúsculas (`_pk`, `_fk`), porque PostgreSQL no las conserva sin comillas |
| P3 | Nombre de la restricción de llave primaria | `<tabla>_pk`. Unicidad `<tabla>_uq<n>` y validación `<tabla>_ck<n>` |
| P4 | Dos llaves foráneas a la misma tabla | `id_<tabla>_<papel>_fk` |
| P5 | Alcance de "lectura y actualización" | Incluye insertar. La API usa esa conexión; PowerSync usa la de solo lectura; el supervisor no es conexión del sistema |
| P6 | Cómo se escribe la bitácora | Con disparadores de la base, con el antes y el después en JSON |
| P7 | Excepciones a la normalización | Las cuatro de la sección 6 |
| P8 | Idioma de los valores guardados | En español, incluidas las claves de permisos y los tipos de evento |
| P9 | Tecnología | Django se queda, con la estructura de la base escrita en SQL |

## 18. Lo que no existe en esta base

- Nada de facturación electrónica: sin RFC del cliente, claves del SAT ni datos de timbrado.
- Nada del DWH: vive en otra base y está en pausa.
- Nada de Mitsu Asistente: vive en su propia base y no se toca.
