# ADR 0004: Sincronización sin conexión con PowerSync

**Estado:** aceptado (2026-12-18). El propietario eligió separar los datos cifrados y correr PowerSync desde su código, sin Docker.

## Contexto

La app trabaja sin internet: lee de una base SQLite en el dispositivo y escribe a una cola que se sube cuando vuelve la conexión. PowerSync hace las dos mitades:

- **Bajada.** Replica PostgreSQL con replicación lógica y le reparte a cada dispositivo solo lo suyo, según reglas (Sync Streams) que leen un token firmado por la API.
- **Subida.** La app sube su cola a la API. PowerSync no escribe en PostgreSQL: lo hace la API, con sus reglas.

Lo que dice la documentación y el código oficial de PowerSync, y que obligó a decidir:

1. **La copia inicial de cada tabla es `SELECT *`** (`modules/module-postgres/src/replication/SnapshotQuery.ts`). Un permiso por columna, como el que tenía `companion_lectura`, hace fallar la copia de cualquier tabla con una columna sin permiso.
2. El usuario de replicación necesita el atributo `REPLICATION`. No necesita saltarse el aislamiento entre negocios (`BYPASSRLS`) si una política le permite leer; la migración 0002 ya crea esa política (`lectura_replicacion`).
3. La publicación se llama `powersync` y puede listar tablas.
4. El token es un JWT con `kid`, `sub`, `aud`, `iat` y `exp`, de una hora o menos. Admite EdDSA (Ed25519), RS256 y ES256; HS256 es solo para desarrollo. PowerSync toma la llave pública de una dirección JWKS. Los datos propios del token se leen en las reglas con `auth.parameter('...')`.
5. Sync Streams reparte las filas por igualdad de parámetros (`=`, `IN`). No admite `>=` contra un parámetro, `ORDER BY`, `LIMIT` ni funciones de fecha.
6. La subida reenvía toda la transacción si no recibe respuesta: la API debe ser idempotente. Un rechazo (permiso, validación) se responde con éxito y su motivo, para que la app lo dé por atendido; un error inesperado se responde como error, para que la app reintente.

## Decisión

### Los datos sensibles no viven en una tabla que baja

Una tabla que baja a los dispositivos se publica completa. Por eso sus datos sensibles van en una tabla aparte que nunca baja (migración 0012):

| Antes | Ahora |
|-------|-------|
| `ope_cliente` con `telefono_cifrado`, `telefono_huella`, `correo_cifrado`, `correo_huella` e `id_llave_cifrado_fk` | `ope_cliente_contacto`, uno por cliente |
| `sis_dispositivo` con `hash_credencial` | `sis_dispositivo_credencial`, uno por dispositivo |

- El cifrado se ata al cliente, no a la fila del contacto (`encryption_owner_table` y `encryption_owner_field` en `EncryptedModelMixin`). Los datos ya cifrados y sus huellas siguen sirviendo sin volver a cifrarse.
- La API entrega el teléfono y el correo como antes, dentro del cliente.
- `sis.preparar_tabla(..., true)` llama ahora a `sis.publicar_para_dispositivos`, que otorga `SELECT` sobre la tabla completa, la agrega a la publicación y **se niega si la tabla tiene una columna sensible** (`_cifrado`, `_huella`, `hash_`, `id_llave_cifrado_fk`, `llave_envuelta`).
- `sis_usuario` todavía no se publica: guarda el correo cifrado y conserva su lectura por columnas hasta que se separe, cuando los usuarios se sincronicen.

### Qué baja (`powersync/sync-config.yaml`)

| Stream | Qué | Filtro |
|--------|-----|--------|
| `catalogos` | Los catálogos de `cat` y `sis_propiedad` | Solo lo activo |
| `negocio` | `sis_negocio`, sucursales, propiedades del negocio, categorías, marcas, impuestos, productos, sus impuestos, variantes, clientes y formas de pago | `id_negocio_fk = auth.parameter('tenant_id')`, solo lo activo |
| `ventas` | Ventas, partidas, sus impuestos y pagos | El negocio y `id_sucursal_fk IN auth.parameter('branch_ids')` |

Cada fila baja con una columna `id` de texto: su llave primaria. Los créditos no bajan todavía.

### El token (`POST /sync/token/` y `GET /sync/jwks/`)

- Firmado con **Ed25519**. La llave privada son 32 bytes en base64 en `COMPANION_LLAVE_SINCRONIZACION`, distinta en cada entorno. El `kid` es el inicio del SHA-256 de la llave pública: cambia solo si cambia la llave.
- Lleva `sub` (la persona), `aud` (`COMPANION_POWERSYNC_URL`), `tenant_id`, `branch_ids` (todas las sucursales activas si la persona entra a todas) y `device_id`. Dura `COMPANION_MINUTOS_TOKEN_SINCRONIZACION` minutos (15). El negocio y las sucursales salen de la sesión, nunca de la app.
- `/sync/jwks/` es público: solo trae la parte pública de la llave.

### La subida (`POST /sync/upload/`)

```json
{"operations": [{"key": "…", "table": "ope_marca", "action": "create", "id": "…", "payload": {"name": "…"}}]}
```

- `table` es el nombre de la tabla, el mismo de la base local de la app. `action` es `create`, `update` o `deactivate`. `payload` lleva los mismos campos que la API recibe para ese recurso; al editar, la `version` que la app conoce.
- Cada cambio pasa por el viewset de su recurso: **mismos permisos, mismo serializador y mismo servicio** que la API normal. Un recurso acepta cambios sin conexión solo si su viewset declara `syncable = True`: categorías, marcas, impuestos, productos, variantes, clientes, formas de pago y ventas. Se respeta lo que cada uno publica: una variante no se crea sola y una venta no se edita ni se inactiva.
- Cada cambio corre en su propio punto de guardado: uno rechazado se deshace solo y no detiene a los demás.
- `key` es la llave de idempotencia. Reenviar el mismo cambio devuelve el mismo resultado sin repetirlo; los rechazos también se recuerdan. La misma llave con otros datos se rechaza.
- Los cambios quedan en la bitácora con el origen `sincronizacion`.
- Hasta `COMPANION_OPERACIONES_POR_SUBIDA` cambios por petición (100).
- La respuesta trae, por cambio, `accepted` o `rejected`. Un rechazo trae `error` con la forma de error de la API (`code`, `message`, `fields`).
- **Venta cobrada sin conexión (2026-12-24).** Es la única diferencia entre subir un cambio y mandarlo a la API normal. La venta puede traer en cada partida `unit_price`, el precio que el dispositivo cobró, y en la venta `expected_total`, el total que cobró.
  - `unit_price` solo se respeta aquí, con el permiso `ventas.venta.crear`. En `POST /sales/` se ignora y el precio sale siempre del catálogo. Una partida que no lo trae toma el del catálogo. El costo y los impuestos salen siempre del servidor.
  - Si el total que calcula el servidor no es `expected_total`, la venta se rechaza con `total_distinto` y `error.data` trae los dos totales (`total` y `expected_total`). Pasa, por ejemplo, si cambió un impuesto. Nunca se registra en silencio con otro total. Vale igual en `POST /sales/`.
  - Sin migración: los dos campos son opcionales y no se guardan aparte.

### Conflictos

- **Gana el servidor y se informa.** Si la `version` que envía la app ya no es la guardada, el cambio se rechaza con `conflicto_version` y `current` trae cómo quedó el registro.
- Las ventas son de solo agregar: se registran y se cancelan, nunca se editan.

### El servicio, sin Docker

PowerSync se compila desde su código oficial (versión 1.23.0) y corre con Node, fuera de los repositorios, en `%LOCALAPPDATA%\COMPANION\PowerSync`. Su almacenamiento es otra base, `powersync_dev`, en el mismo PostgreSQL portátil, con su propio usuario. Las contraseñas llegan en variables de entorno `PS_*`, no en el archivo de configuración. Sin costo.

**Licencia:** el servicio de PowerSync usa la *Functional Source License 1.1* (cada versión pasa a Apache 2.0 a los dos años), no Apache 2.0. Permite usarlo, incluso comercialmente, salvo para ofrecer un servicio que compita con PowerSync. COMPANION es un punto de venta y usa PowerSync por dentro: es un uso permitido. Los SDK de la app tienen su propia licencia y se revisan en la Fase 5 de la app.

## Pendiente

- **Acotar las ventas que bajan.** El tablero pide solo las recientes (propiedad `ventas_recientes_en_dispositivo`). Sync Streams no admite "desde tal fecha"; hace falta repartirlas por un valor exacto, por ejemplo el día. Por ahora baja todo lo de las sucursales de la persona.
- **Créditos** y **usuarios** (para mostrar quién vendió) todavía no bajan.
- El correo de `sis_usuario` se separa cuando los usuarios se sincronicen.
- La base y el servicio de PowerSync en la nube se definen junto con el entorno `test`.

## Consecuencias

- Una tabla nueva que baje a los dispositivos se diseña sin datos sensibles; si los necesita, lleva una tabla aparte.
- La subida no tiene reglas propias: lo que valide o permita la API vale igual sin conexión.
- Cambiar la llave de sincronización obliga a todos los dispositivos a pedir un token nuevo; los tokens duran 15 minutos.
