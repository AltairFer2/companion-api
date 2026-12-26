# Modelo de datos de `companion_pos`

**Estado:** tercera versión, del 2026-12-13. Incorpora el cifrado de la información sensible, la bitácora con un registro del antes y otro del después, y el alcance completo: ya no hay "esqueleto", todas las tablas se construyen. Falta la confirmación de los puntos de [Pendiente de confirmar](#pendiente-de-confirmar). Nada de esto está implementado todavía.

Las reglas comunes (nombres, columnas comunes, usuarios de base de datos, bitácora, cifrado) están en [convenciones-bd.md](convenciones-bd.md). Toda tabla lleva su llave primaria `id_<tabla>_pk`, `id_estatus_fk`, `version` y los cuatro campos de auditoría; aquí solo se listan los campos propios.

## Resumen

| Esquema | Qué guarda | Tablas |
|---------|-----------|--------|
| `cat` | Catálogos de valores fijos | 38 |
| `sis` | Propiedades del sistema: negocios, usuarios, permisos, configuración, llaves de cifrado | 24 |
| `ope` | Operación del negocio | 53 |
| `aud` | Bitácora de auditoría | 1 |
| | **Total** | **116** |

- **Todas las tablas se construyen.** El objetivo es el sistema completo y funcional, no un esqueleto. La columna "Fase" de cada tabla dice en qué fase de companion-api se crea.
- Entre paréntesis, junto a cada grupo, va el módulo de código que lo administra.
- Los datos cifrados aparecen como `<dato>_cifrado`. Los que además se buscan o deben ser únicos llevan `<dato>_huella`. Toda tabla con un dato cifrado lleva también `id_llave_cifrado_fk` (sección 16 de las convenciones).

Columna "Baja al dispositivo":

- **Negocio:** bajan todas las filas del negocio.
- **Sucursal:** bajan solo las filas de las sucursales del usuario.
- **Usuario:** baja solo lo del propio usuario.
- **No:** nunca sale del servidor.

Los catálogos de `cat` bajan completos a todos los dispositivos. Los dispositivos reciben solo registros activos.

## Decisiones tomadas

| Fecha | Decisión del propietario |
|-------|--------------------------|
| 2026-12-13 | Las catorce reglas de la base, en la sección 1 de [convenciones-bd.md](convenciones-bd.md) |
| 2026-12-13 | Los esquemas no siguen a los módulos de código. Son obligatorios `cat` y uno de propiedades del sistema |
| 2026-12-13 | Ventas y clientes **sí se desarrollan** |
| 2026-12-13 | El envío por WhatsApp usa, por ahora, una cuenta personal que cada negocio configura desde la app |
| 2026-12-13 | Solo Android por ahora. iOS queda fuera |
| 2026-12-13 | Si Django no sirve para varios esquemas se puede cambiar de tecnología, a criterio de quien diseña. Resultado: Django se queda, y el propietario lo aceptó |
| 2026-12-13 | Confirmados los puntos P1 a P9 de las convenciones: cuatro esquemas, todo en minúsculas, nombres de restricciones, "lectura y actualización" incluye insertar, excepciones a la normalización y valores en español |
| 2026-12-13 | La bitácora la escriben disparadores, con un registro del antes y otro del después. La API los junta como uno solo |
| 2026-12-13 | La información sensible se cifra dos veces: con una llave maestra que vive en las variables de entorno y nunca cambia, y con una llave que rota y se guarda en una tabla de `sis` |
| 2026-12-13 | La hora de los servidores es siempre UTC-6 |
| 2026-12-13 | **No es un esqueleto:** la API y la app se construyen completas y funcionales. Todas las tablas del modelo se implementan, por fases |

## Pendiente de confirmar

Los puntos P1 a P9 ya están confirmados. Los nuevos de las convenciones (N1 a N6) están en su sección 21. Estos son los del modelo. Todo está aplicado con la recomendación indicada; basta con señalar lo que se quiera cambiar.

| # | Punto | Aplicado |
|---|-------|----------|
| M1 | Variantes de producto | Todo producto tiene al menos una variante. El producto es lo que se muestra; la variante es lo que se vende y se cuenta (SKU, precio, costo) |
| M2 | Precios con o sin impuesto | Con impuesto incluido, configurable por negocio con la propiedad `precios_incluyen_impuesto` |
| M3 | Folios de venta sin conexión | Serie del dispositivo más consecutivo local, por ejemplo `A1-000123` |
| M4 | Una persona en varios negocios | Usuario global con una membresía por negocio |
| M5 | Regla de permisos | **Un solo rol por usuario y negocio**, que se elige al darlo de alta. Seis roles iniciales (ver [Serie de permisos](#serie-de-permisos)) |
| M6 | Impuestos por producto | Un producto puede llevar varios impuestos (IVA más IEPS). La venta guarda el desglose por partida |
| M8 | Mesas y comandas de restaurante | Fuera por ahora. El pedido lleva una etiqueta libre |
| M9 | Cobro de la suscripción | Fuera del modelo por ahora. Se guarda el plan, el periodo y el consumo, no los pagos |
| M10 | Catálogos de estado | Uno por tipo de documento (`cat_estado_venta`, `cat_estado_compra`...), para que la llave foránea impida asignar a una venta un estado de compra |
| M11 | Almacenes | La sucursal es el almacén. No hay almacenes dentro de una sucursal |
| M12 | Columnas que se cifran | Teléfono y correo de clientes, usuarios, empleados y proveedores; el correo de identidades e invitaciones; el teléfono destino de cada ticket y el de la cuenta de WhatsApp. Los nombres no |

M7 (alcance del esqueleto) quedó resuelto: se construye todo.

## Diferencias al implementar

Lo que cambió respecto a este documento al escribir las migraciones. La base real es la referencia.

| Tabla | Diferencia | Motivo |
|-------|------------|--------|
| `sis_usuario` | Se crea en la migración 0001 (Fase 3), no en la Fase 5 | Los campos `creado_por` y `actualizado_por` de toda tabla apuntan a ella, y el usuario de sistema debe existir desde la primera tabla |
| `aud_bitacora` | `id_registro` es `varchar(36)` y no `uuid` | Los catálogos de `cat` tienen llave `smallint` y también se registran |
| `aud_bitacora` | `id_dispositivo_fk` no tiene restricción de llave foránea | La bitácora debe sobrevivir a cualquier registro al que apunte |
| `sis_dispositivo` | `serie` es única por negocio | Con ella se arman los folios de venta, únicos por negocio |
| `cat_moneda`, `cat_zona_horaria` | La clave de la moneda va en minúsculas (`mxn`); la de la zona horaria conserva su forma IANA (`America/Mexico_City`) | La zona se usa tal cual en las bibliotecas de fechas |
| `cat_tema`, `cat_tipo_archivo`, `sis_archivo` | Tablas nuevas (migración 0006) | Tema de la app por persona y registro de las imágenes que sube cada negocio. El contenido vive en disco; ver [ADR 0003](adr/0003-sesion-por-cookie-e-imagenes.md) |
| `sis_usuario` | Se agregan `url_foto`, `url_portada`, `icono_perfil` e `id_tema_fk` (oscuro por omisión) | Perfil que cada persona personaliza |
| `sis_negocio` | Se agregan `url_logotipo`, `telefono` y `direccion` | Datos del negocio que salen en la app y en el ticket |
| `ope_categoria` | Unicidad de `nombre` dentro del mismo padre, también en la raíz (`NULLS NOT DISTINCT`) | Evitar categorías repetidas |
| `ope_impuesto` | `tasa` es `numeric(7,4)` en porcentaje, entre 0 y 100 | |
| `ope_variante` | `precio` es `numeric(14,2)` y `costo` `numeric(14,4)` | El costo promedio necesita más decimales que el precio |
| `cat_tipo_metodo_pago` | Se siembra sin `crédito`: efectivo, tarjeta, transferencia y otro | La venta a crédito llega con las cuentas por cobrar de la Fase 15; hasta entonces no hay cómo saldarla |
| `ope_cliente_contacto` | Tabla nueva (migración 0012) con el teléfono y el correo cifrados del cliente y su `id_llave_cifrado_fk`; salen de `ope_cliente` | PowerSync copia las tablas completas (`SELECT *`): una tabla que baja a los dispositivos no puede guardar datos sensibles. Ver [ADR 0004](adr/0004-sincronizacion-con-powersync.md) |
| `sis_dispositivo_credencial` | Tabla nueva (migración 0012) con el `hash_credencial` del dispositivo; sale de `sis_dispositivo` | El mismo motivo: `sis_dispositivo` baja a los dispositivos |
| `ope_venta` | Lleva `consecutivo`, único por dispositivo | El folio es la serie del dispositivo más ese consecutivo; guardarlo evita interpretar el texto del folio |
| `ope_venta` | Lleva `cancelada_en` y `motivo_cancelacion` | La cancelación no borra ni edita partidas: deja constancia de cuándo y por qué |
| `ope_venta_partida` | `cantidad` es `numeric(14,3)` | Productos a granel vendidos por peso |
| `ope_envio_ticket_contenido` | Tabla nueva (migración 0013) con el teléfono destino cifrado y el texto que se mandó; no van en `ope_envio_ticket` | `ope_envio_ticket` baja a los dispositivos y no puede guardar datos sensibles, igual que `ope_cliente_contacto` |
| `ope_envio_ticket` | Un solo envío automático por venta, aunque la plantilla cambie; cada reenvío manual es otra fila (`es_manual`) | Con la regla anterior, por versión de plantilla, editar la plantilla entre dos entregas del mismo evento mandaba el ticket dos veces |
| `ope_envio_ticket` | Se agregan `id_motivo_omision_fk`, `es_simulado` y `ultimo_intento_en`; `error` se llama `ultimo_error` y solo guarda la clase del error | Decir por qué no salió un ticket, distinguir los de `LoggingGateway` y contar el límite del día |
| `cat_motivo_omision` | Catálogo nuevo (migración 0013) | Los motivos son un catálogo, no un texto |
| `ope_cuenta_whatsapp`, `cat_estado_vinculacion` | No se crean en la 0013: llegan con el Bloque B de la Fase 9 | La cuenta depende de cómo se vincule con el proyecto de WhatsApp, que todavía no se diseña |

## Esquema `cat`

Llave primaria `smallint` con valores fijos. Cada tabla tiene `clave` (texto corto, único) y `nombre`. Solo el supervisor los modifica, por migración.

| Tabla | Valores iniciales | Campos adicionales | Fase |
|-------|-------------------|--------------------|-----------|
| `cat_estatus` | activo, inactivo | | 3 |
| `cat_tipo_negocio` | papelería, ferretería, abarrotes, restaurante, otro | `palabras_servicio` (para reconocer un servicio por su nombre, en la 0011) | 4 |
| `cat_moneda` | MXN | `simbolo`, `decimales` | 4 |
| `cat_zona_horaria` | Las de México | | 4 |
| `cat_plataforma` | android, windows, web | | 5 |
| `cat_metodo_autenticacion` | google, pin | | 5 |
| `cat_proveedor_identidad` | google | | 5 |
| `cat_modulo` | Los dieciséis módulos, con su clave en español | | 4 |
| `cat_accion` | ver, crear, editar, inactivar, y las especiales (cancelar, abrir, cerrar, aplicar, configurar, enviar) | | 4 |
| `cat_operacion_bitacora` | alta, cambio, inactivación, reactivación, borrado, inicio de sesión, acceso rechazado | | 4 |
| `cat_origen_operacion` | api, sincronización, sistema, base de datos, rotación de llaves | | 4 |
| `cat_momento_bitacora` | antes, después | | 4 |
| `cat_estado_rotacion` | en proceso, completada, fallida | | 4 |
| `cat_tipo_dato` | texto, entero, decimal, booleano | | 4 |
| `cat_tipo_evento` | `venta.completada` | | 4 |
| `cat_resultado_operacion` | aceptada, rechazada | | 4 |
| `cat_metrica_consumo` | tickets de WhatsApp, sucursales, usuarios, dispositivos | | 16 |
| `cat_tipo_producto` | simple, con variantes, servicio, receta | | 6 |
| `cat_unidad_medida` | pieza, kilogramo, gramo, litro, metro, caja, paquete, servicio | `abreviatura`, `permite_decimales` | 6 |
| `cat_tipo_impuesto` | IVA, IEPS | | 6 |
| `cat_categoria_sugerida` | Categorías que se proponen a cada giro al registrarlo | `id_tipo_negocio_fk`, `orden`, `palabras_clave` (para sugerir la categoría por el nombre del producto) | 6 |
| `cat_marca_sugerida` | Marcas comunes de cada giro (Scribe, Norma, Bic, Truper…) | `id_tipo_negocio_fk` | 6 |
| `cat_presentacion_sugerida` | Presentaciones de cada categoría sugerida (Profesional, Raya, 100 hojas…) | `id_categoria_sugerida_fk`, `orden` | 6 |
| `cat_tipo_movimiento_inventario` | venta, compra, ajuste de entrada, ajuste de salida, traspaso de salida, traspaso de entrada, conteo, devolución, merma | `signo` (suma o resta) | 11 |
| `cat_tipo_metodo_pago` | efectivo, tarjeta, transferencia, crédito, otro | | 7 |
| `cat_tipo_movimiento_caja` | entrada, salida | | 12 |
| `cat_tipo_descuento` | porcentaje, monto | | 12 |
| `cat_tipo_movimiento_puntos` | compra, canje, ajuste | | 12 |
| `cat_estado_venta` | completada, cancelada | | 7 |
| `cat_estado_envio` | pendiente, enviado, fallido, omitido | | 9 |
| `cat_motivo_omision` | sin teléfono, sin consentimiento, venta cancelada, venta tardía (más de 24 horas desde el cobro), límite diario | | 9 |
| `cat_estado_evento` | pendiente, publicado, fallido | | 4 |
| `cat_estado_vinculacion` | sin vincular, esperando código, vinculada, desconectada | | 9 (Bloque B) |
| `cat_estado_turno_caja` | abierto, cerrado | | 12 |
| `cat_estado_conteo` | borrador, aplicado, cancelado | | 11 |
| `cat_estado_traspaso` | borrador, enviado, recibido, cancelado | | 11 |
| `cat_estado_cotizacion` | borrador, enviada, aceptada, vencida, convertida, cancelada | | 13 |
| `cat_estado_pedido` | abierto, listo, entregado, cancelado, convertido | | 13 |
| `cat_estado_compra` | borrador, pedida, recibida, cancelada | | 14 |
| `cat_estado_cuenta` | pendiente, parcial, pagada, cancelada | | 15 |
| `cat_estado_suscripcion` | prueba, activa, vencida, cancelada | | 16 |
| `cat_estado_discrepancia` | abierta, resuelta | | 11 |

## Esquema `sis`

```mermaid
erDiagram
    sis_negocio ||--o{ sis_sucursal : tiene
    sis_negocio ||--o{ sis_usuario_negocio : admite
    sis_usuario ||--o{ sis_usuario_negocio : pertenece
    sis_rol ||--o{ sis_usuario_negocio : "es la regla de"
    sis_usuario_negocio ||--o{ sis_usuario_sucursal : "se limita a"
    sis_sucursal ||--o{ sis_usuario_sucursal : "da acceso en"
    sis_usuario ||--o{ sis_identidad : "se identifica con"
    sis_negocio ||--o{ sis_rol : define
    sis_rol ||--o{ sis_rol_permiso : otorga
    sis_permiso ||--o{ sis_rol_permiso : "se otorga en"
    sis_negocio ||--o{ sis_invitacion : emite
    sis_sucursal ||--o{ sis_dispositivo : "tiene enrolados"
    sis_usuario ||--o{ sis_pin_usuario : tiene
    sis_dispositivo ||--o{ sis_pin_usuario : "vale en"
    sis_usuario ||--o{ sis_sesion : abre
    sis_propiedad ||--o{ sis_propiedad_negocio : "se ajusta en"
    sis_negocio ||--o{ sis_propiedad_negocio : ajusta
    sis_plan ||--o{ sis_plan_limite : limita
    sis_plan ||--o{ sis_suscripcion : "se contrata en"
    sis_negocio ||--o{ sis_suscripcion : contrata
    sis_llave_cifrado ||--o{ sis_rotacion_llave : "entra o sale en"
```

### Negocios y sucursales (módulo `org`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `sis_negocio` | El negocio que contrata Mitsu. Tabla global. Inactivo significa suspendido | `nombre`, `id_tipo_negocio_fk`, `id_moneda_fk`, `id_zona_horaria_fk` | Usuario (solo su negocio) | 4 |
| `sis_sucursal` | Sucursal. También es el almacén | `id_negocio_fk`, `nombre`, `clave`, `direccion`, `telefono`, `id_zona_horaria_fk` | Negocio | 4 |

### Propiedades del sistema (módulo `org`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `sis_propiedad` | Definición de cada propiedad configurable. Tabla global | `clave` (única), `nombre`, `descripcion`, `id_tipo_dato_fk`, `valor_predeterminado`, `es_por_negocio` | Negocio | 4 |
| `sis_propiedad_negocio` | Valor que un negocio le da a una propiedad. Si no hay fila, vale el predeterminado | `id_negocio_fk`, `id_propiedad_fk`, `valor` | Negocio | 4 |

Propiedades iniciales: `precios_incluyen_impuesto` (sí), `permite_venta_sin_existencia` (sí), `ventas_recientes_en_dispositivo` (cuántas ventas recientes baja cada dispositivo), `limite_diario_tickets_whatsapp` y `dias_rotacion_llave_cifrado` (90; es de la plataforma, no de cada negocio).

Una propiedad nunca guarda un secreto: los secretos van en variables de entorno.

### Usuarios, roles y permisos (módulo `iam`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `sis_usuario` | Una persona. Tabla global. Incluye al usuario de sistema | `nombre`, `correo_cifrado` y `correo_huella` (nulos para cajeros sin cuenta de Google) | Negocio (solo el nombre, para mostrar quién vendió) | 4 |
| `sis_usuario_negocio` | Pertenencia de una persona a un negocio, con **su rol**. Inactiva significa acceso revocado | `id_usuario_fk`, `id_negocio_fk`, `id_rol_fk`, `es_propietario`, `todas_las_sucursales`, `ingreso_en` | No | 5 |
| `sis_usuario_sucursal` | Sucursales a las que entra, cuando no son todas | `id_negocio_fk`, `id_usuario_negocio_fk`, `id_sucursal_fk` | No | 5 |
| `sis_identidad` | La cuenta de Firebase de una persona. Tabla global | `id_usuario_fk`, `id_proveedor_identidad_fk`, `uid_firebase` (único), `correo_cifrado`, `correo_verificado`, `ultimo_acceso_en` | No | 5 |
| `sis_invitacion` | Invitación para entrar a un negocio | `id_negocio_fk`, `correo_cifrado`, `correo_huella`, `id_rol_fk`, `id_sucursal_fk` (nulo: todas), `hash_token`, `vence_en`, `aceptada_en`, `id_usuario_acepta_fk` | No | 5 |
| `sis_dispositivo` | Dispositivo enrolado por un administrador. Inactivo significa revocado | `id_negocio_fk`, `id_sucursal_fk`, `nombre`, `id_plataforma_fk`, `serie` (para los folios), `id_usuario_enrola_fk`, `enrolado_en`, `ultima_conexion_en` | Sucursal | 5 |
| `sis_dispositivo_credencial` | El hash de la credencial del dispositivo, uno por dispositivo | `id_negocio_fk`, `id_dispositivo_fk` (único), `hash_credencial` | No | 8 |
| `sis_sesion` | Sesión abierta. Inactiva significa cerrada o revocada | `id_negocio_fk`, `id_usuario_fk`, `id_dispositivo_fk` (nulo), `id_metodo_autenticacion_fk`, `hash_token_renovacion`, `vence_en`, `ultimo_uso_en` | No | 5 |
| `sis_permiso` | Cada permiso que existe. Tabla global, cargada desde lo que declara cada módulo | `id_modulo_fk`, `recurso`, `id_accion_fk`, `descripcion` | No | 4 |
| `sis_rol` | Regla de permisos de un negocio | `id_negocio_fk`, `nombre`, `descripcion`, `es_de_sistema` | No | 5 |
| `sis_rol_permiso` | Permisos que otorga un rol | `id_negocio_fk`, `id_rol_fk`, `id_permiso_fk` | No | 5 |
| `sis_pin_usuario` | PIN de un cajero en un dispositivo. Solo el hash (argon2) | `id_negocio_fk`, `id_usuario_fk`, `id_dispositivo_fk`, `hash_pin`, `intentos_fallidos`, `bloqueado_hasta` | No | 5 |

Notas:

- La clave de un permiso se arma con sus tres partes: `modulo.recurso.accion`, por ejemplo `catalogo.producto.inactivar`. No se guarda aparte.
- El resumen de permisos que usa la app sin conexión no es una tabla: la API lo calcula al iniciar sesión y la app lo guarda cifrado.
- El PIN es único por persona y dispositivo: solo vale en el dispositivo donde se dio de alta.
- Ningún hash ni dato cifrado baja a los dispositivos ni puede leerlo la conexión de solo lectura.
- Los hashes (PIN, tokens, credenciales) no se cifran: ya son irreversibles.

### Cifrado (módulo `common`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `sis_llave_cifrado` | Las llaves de rotación, que dan la segunda capa de cifrado. Activa es la vigente; inactiva es una retirada, que se conserva para leer la bitácora antigua. Tabla global | `numero` (único, consecutivo), `llave_envuelta` (la llave, cifrada con la llave maestra), `activada_en`, `retirada_en` (nulo) | No | 4 |
| `sis_rotacion_llave` | Cada rotación, con su avance. Tabla global | `id_llave_cifrado_anterior_fk`, `id_llave_cifrado_nueva_fk`, `id_estado_rotacion_fk`, `iniciada_en`, `terminada_en` (nulo), `registros_procesados`, `ultimo_error` (nulo) | No | 4 |

- La llave maestra no está en ninguna tabla: vive en la variable de entorno `COMPANION_LLAVE_MAESTRA`.
- Solo la API lee estas dos tablas. La conexión de solo lectura no tiene acceso.

### Planes y consumo (módulo `subscriptions`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `sis_plan` | Plan que vende Mitsu. Tabla global | `nombre`, `descripcion` | No | 16 |
| `sis_plan_limite` | Tope de un plan para una métrica | `id_plan_fk`, `id_metrica_consumo_fk`, `cantidad_maxima` | No | 16 |
| `sis_suscripcion` | Plan contratado por un negocio | `id_negocio_fk`, `id_plan_fk`, `id_estado_suscripcion_fk`, `inicia_en`, `termina_en`, `prueba_termina_en` | No | 16 |
| `sis_consumo` | Consumo medido por mes | `id_negocio_fk`, `id_metrica_consumo_fk`, `periodo`, `cantidad` | No | 16 |

### Infraestructura (módulos `sync` y `common`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `sis_evento_pendiente` | Eventos por publicar, escritos en la misma transacción que el cambio que los originó | `id_negocio_fk`, `id_tipo_evento_fk`, `id_registro_origen`, `contenido` (JSON), `ocurrido_en`, `id_estado_evento_fk`, `intentos`, `ultimo_error`, `publicado_en` | No | 4 |
| `sis_llave_idempotencia` | Cada operación recibida con su resultado. Reenviarla devuelve lo mismo sin repetirla | `id_negocio_fk`, `llave`, `id_origen_operacion_fk`, `id_dispositivo_fk`, `recurso`, `id_registro`, `hash_peticion`, `id_resultado_operacion_fk`, `motivo_rechazo`, `respuesta` (JSON) | No | 4 |
| `sis_migracion` | Qué archivos de migración se aplicaron. Tabla global | `numero` (único), `nombre`, `hash_contenido`, `aplicada_en` | No | 3 |

El módulo `sync` no tiene tablas propias: usa `sis_llave_idempotencia` y aplica cada operación con los servicios del módulo que corresponda.

## Esquema `ope`

Todas las tablas llevan `id_negocio_fk`.

### Catálogo (módulo `catalog`)

```mermaid
erDiagram
    ope_categoria |o--o{ ope_categoria : "contiene a"
    ope_categoria |o--o{ ope_producto : agrupa
    ope_marca |o--o{ ope_producto : fabrica
    ope_producto ||--o{ ope_producto_impuesto : "se grava con"
    ope_impuesto ||--o{ ope_producto_impuesto : grava
    ope_producto ||--|{ ope_variante : "se vende como"
    ope_variante ||--o{ ope_codigo_barras : "se lee con"
    ope_atributo ||--o{ ope_atributo_valor : tiene
    ope_variante ||--o{ ope_variante_atributo_valor : "se distingue por"
    ope_atributo_valor ||--o{ ope_variante_atributo_valor : describe
    ope_producto ||--o{ ope_receta_insumo : "se arma con"
    ope_variante ||--o{ ope_receta_insumo : "es insumo de"
    ope_lista_precios ||--o{ ope_precio : contiene
    ope_variante ||--o{ ope_precio : "tiene precio en"
```

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `ope_categoria` | Categoría, con subcategorías | `id_categoria_padre_fk` (nulo), `nombre`, `orden` | Negocio | 6 |
| `ope_marca` | Marca de los productos | `nombre` (único por negocio) | Negocio | 6 |
| `ope_impuesto` | Impuesto del negocio, por ejemplo "IVA 16 %" | `id_tipo_impuesto_fk`, `nombre`, `tasa`, `es_predeterminado` | Negocio | 6 |
| `ope_producto` | Lo que el negocio ofrece | `id_categoria_fk` (nulo), `id_marca_fk` (nulo), `id_tipo_producto_fk`, `id_unidad_medida_fk`, `nombre`, `descripcion`, `controla_inventario`, `url_imagen` | Negocio | 6 |
| `ope_producto_impuesto` | Impuestos que gravan un producto | `id_producto_fk`, `id_impuesto_fk` | Negocio | 6 |
| `ope_variante` | Lo que se vende y se cuenta | `id_producto_fk`, `nombre` (nulo en producto simple), `sku` (único por negocio), `precio`, `costo` | Negocio | 6 |
| `ope_codigo_barras` | Códigos de una variante, incluido el de la caja | `id_variante_fk`, `codigo` (único por negocio), `piezas` (cuántas representa) | Negocio | 10 |
| `ope_atributo` | Característica que distingue variantes: color, talla | `nombre` | Negocio | 10 |
| `ope_atributo_valor` | Valor posible: rojo, chico | `id_atributo_fk`, `valor` | Negocio | 10 |
| `ope_variante_atributo_valor` | Valores que tiene una variante | `id_variante_fk`, `id_atributo_valor_fk` | Negocio | 10 |
| `ope_receta_insumo` | Insumos de una receta o de un paquete | `id_producto_fk`, `id_variante_insumo_fk`, `cantidad` | Negocio | 10 |
| `ope_lista_precios` | Lista de precios: mayoreo, por sucursal | `id_sucursal_fk` (nulo: todas), `nombre` | Negocio | 10 |
| `ope_precio` | Precio de una variante en una lista | `id_lista_precios_fk`, `id_variante_fk`, `precio`, `cantidad_minima`, `vigente_desde`, `vigente_hasta` | Negocio | 10 |

Las tarifas de servicios que consultará Mitsu Asistente (impresión por tamaño, color y papel, con precio de mayoreo y vigencia) no necesitan tabla propia: son productos de tipo servicio, con variantes por atributo y precios por cantidad mínima.

### Inventario (módulo `inventory`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `ope_existencia` | Existencia actual por variante y sucursal | `id_sucursal_fk`, `id_variante_fk`, `cantidad`, `cantidad_minima` (alerta de existencia baja) | Sucursal | 11 |
| `ope_movimiento_inventario` | Cada entrada o salida. Solo agregar | `id_sucursal_fk`, `id_variante_fk`, `id_tipo_movimiento_inventario_fk`, `cantidad`, `costo_unitario`, `ocurrido_en`, `id_dispositivo_fk`, `notas`, y la partida que lo originó: `id_venta_partida_fk`, `id_compra_partida_fk`, `id_traspaso_partida_fk`, `id_conteo_partida_fk` o `id_devolucion_partida_fk` (a lo más una) | No (el dispositivo sube los suyos) | 11 |
| `ope_conteo` | Conteo físico | `id_sucursal_fk`, `id_estado_conteo_fk`, `id_usuario_cuenta_fk`, `aplicado_en` | Sucursal | 11 |
| `ope_conteo_partida` | Partida del conteo | `id_sucursal_fk`, `id_conteo_fk`, `id_variante_fk`, `cantidad_esperada`, `cantidad_contada` | Sucursal | 11 |
| `ope_traspaso` | Traspaso entre sucursales | `id_sucursal_origen_fk`, `id_sucursal_destino_fk`, `id_estado_traspaso_fk`, `enviado_en`, `recibido_en` | Sucursal | 11 |
| `ope_traspaso_partida` | Partida del traspaso | `id_traspaso_fk`, `id_variante_fk`, `cantidad` | Sucursal | 11 |
| `ope_discrepancia_inventario` | Venta sin conexión que dejó la existencia en negativo. La venta se acepta y se marca para revisión | `id_sucursal_fk`, `id_variante_fk`, `id_movimiento_inventario_fk`, `cantidad_resultante`, `id_estado_discrepancia_fk`, `id_usuario_resuelve_fk`, `resuelta_en` | No | 11 |

### Venta de mostrador (módulos `sales`, `cash` y `customers`)

```mermaid
erDiagram
    sis_sucursal ||--o{ ope_venta : vende
    sis_dispositivo ||--o{ ope_venta : registra
    ope_cliente |o--o{ ope_venta : compra
    ope_venta ||--|{ ope_venta_partida : contiene
    ope_variante ||--o{ ope_venta_partida : "se vende en"
    ope_venta_partida ||--o{ ope_venta_partida_impuesto : desglosa
    ope_impuesto ||--o{ ope_venta_partida_impuesto : "se cobra en"
    ope_venta ||--|{ ope_venta_pago : "se paga con"
    ope_metodo_pago ||--o{ ope_venta_pago : "es la forma de"
    ope_venta ||--o{ ope_envio_ticket : "manda su ticket en"
    ope_plantilla_ticket |o--o{ ope_envio_ticket : "se usó en"
    ope_envio_ticket ||--o| ope_envio_ticket_contenido : "mandó"
    ope_venta ||--o{ ope_devolucion : "se devuelve en"
    ope_caja ||--o{ ope_turno_caja : "se abre en"
    ope_turno_caja |o--o{ ope_venta : "se cobra en"
```

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `ope_cliente` | Cliente | `nombre`, `acepta_whatsapp`, `acepto_whatsapp_en`, `credito_activo`, `limite_credito`, `tasa_credito` (0 o de 2 a 30 %), `es_vip`, `porcentaje_descuento` (0 o de 5 a 50 %, solo VIP), `notas` | Negocio | 7 |
| `ope_cliente_contacto` | Teléfono y correo del cliente, cifrados. Uno por cliente | `id_cliente_fk` (único), `telefono_cifrado`, `telefono_huella`, `correo_cifrado`, `correo_huella`, `id_llave_cifrado_fk` | No: se piden a la API con conexión | 8 |
| `ope_metodo_pago` | Forma de pago del negocio | `nombre`, `id_tipo_metodo_pago_fk` | Negocio | 7 |
| `ope_venta` | Venta. Solo agregar | `id_sucursal_fk`, `id_dispositivo_fk`, `id_cliente_fk` (nulo), `id_usuario_vendedor_fk`, `folio` (único por negocio), `id_estado_venta_fk`, `subtotal`, `total_descuento`, `total_impuesto`, `total`, `total_pagado`, `cambio`, `ocurrida_en`, `notas` | Sucursal (por ahora todas; acotarlas a las recientes queda pendiente, ver ADR 0004) | 7 |
| `ope_venta_partida` | Partida, con la foto del producto al vender | `id_sucursal_fk`, `id_venta_fk`, `id_variante_fk`, `descripcion`, `cantidad`, `precio_unitario`, `importe_descuento`, `importe_impuesto`, `importe`, `costo_unitario` | Sucursal (recientes) | 7 |
| `ope_venta_partida_impuesto` | Desglose de impuestos de una partida | `id_sucursal_fk`, `id_venta_partida_fk`, `id_impuesto_fk`, `tasa`, `importe` | Sucursal (recientes) | 7 |
| `ope_venta_pago` | Pago de una venta. Puede haber varios | `id_sucursal_fk`, `id_venta_fk`, `id_metodo_pago_fk`, `importe`, `referencia` | Sucursal (recientes) | 7 |
| `ope_devolucion` | Devolución | `id_sucursal_fk`, `id_venta_fk`, `motivo`, `total_reembolso`, `ocurrida_en` | Sucursal (recientes) | 12 |
| `ope_devolucion_partida` | Partida devuelta | `id_sucursal_fk`, `id_devolucion_fk`, `id_venta_partida_fk`, `cantidad`, `importe_reembolso` | Sucursal (recientes) | 12 |
| `ope_descuento` | Descuento o promoción | `nombre`, `id_tipo_descuento_fk`, `valor`, `id_categoria_fk` o `id_producto_fk` (a lo más uno; ninguno: aplica a todo), `vigente_desde`, `vigente_hasta` | Negocio | 12 |
| `ope_caja` | Caja física | `id_sucursal_fk`, `nombre` | Sucursal | 12 |
| `ope_turno_caja` | Turno de caja, de la apertura al corte | `id_sucursal_fk`, `id_caja_fk`, `id_usuario_abre_fk`, `abierto_en`, `importe_apertura`, `id_usuario_cierra_fk`, `cerrado_en`, `importe_esperado`, `importe_contado`, `diferencia`, `id_estado_turno_caja_fk` | Sucursal | 12 |
| `ope_movimiento_caja` | Entrada o salida de efectivo que no es venta. Solo agregar | `id_sucursal_fk`, `id_turno_caja_fk`, `id_tipo_movimiento_caja_fk`, `importe`, `motivo`, `ocurrido_en` | Sucursal | 12 |
| `ope_movimiento_puntos` | Puntos de lealtad ganados o canjeados. Solo agregar | `id_cliente_fk`, `id_venta_fk` (nulo), `puntos`, `id_tipo_movimiento_puntos_fk` | No | 12 |

Notas:

- Desde la Fase 7 la venta se registra completa (partidas, impuestos y pagos) y dispara el envío del ticket. Descuenta inventario desde la Fase 11 y pertenece a un turno de caja desde la Fase 12, cuando `ope_venta` recibe `id_turno_caja_fk`.
- Cancelar una venta cambia su estado. Las partidas no se tocan.
- El saldo de puntos de un cliente es la suma de sus movimientos. No se guarda aparte.
- `ope_cliente` no tiene RFC ni datos fiscales.
- Un cliente se busca por su nombre o por su teléfono exacto (con la huella). No por una parte del teléfono.

### Cotizaciones y pedidos (módulo `quotes_orders`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `ope_cotizacion` | Cotización | `id_sucursal_fk`, `id_cliente_fk`, `folio`, `id_estado_cotizacion_fk`, `vigente_hasta`, `total` | Sucursal | 13 |
| `ope_cotizacion_partida` | Partida de la cotización | `id_sucursal_fk`, `id_cotizacion_fk`, `id_variante_fk`, `descripcion`, `cantidad`, `precio_unitario`, `importe` | Sucursal | 13 |
| `ope_pedido` | Pedido o apartado | `id_sucursal_fk`, `id_cliente_fk`, `folio`, `etiqueta` (mesa o nombre), `id_estado_pedido_fk`, `importe_anticipo`, `total`, `id_venta_fk` (cuando se cobra) | Sucursal | 13 |
| `ope_pedido_partida` | Partida del pedido | `id_sucursal_fk`, `id_pedido_fk`, `id_variante_fk`, `descripcion`, `cantidad`, `precio_unitario`, `importe` | Sucursal | 13 |

### Compras (módulo `purchasing`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `ope_proveedor` | Proveedor | `nombre`, `nombre_contacto`, `telefono_cifrado`, `correo_cifrado`, `notas` | Negocio (sin teléfono ni correo) | 14 |
| `ope_compra` | Compra | `id_sucursal_fk`, `id_proveedor_fk`, `folio`, `id_estado_compra_fk`, `subtotal`, `total_impuesto`, `total`, `esperada_en`, `recibida_en` | Sucursal | 14 |
| `ope_compra_partida` | Partida de la compra | `id_sucursal_fk`, `id_compra_fk`, `id_variante_fk`, `cantidad`, `costo_unitario`, `importe` | Sucursal | 14 |

Recibir una compra genera sus movimientos de inventario y actualiza el costo de la variante.

### Administración (módulos `employees`, `commissions` y `finance`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `ope_puesto` | Puesto de trabajo | `nombre` | Negocio | 15 |
| `ope_empleado` | Empleado, tenga o no acceso a la app | `id_sucursal_fk`, `id_usuario_fk` (nulo), `id_puesto_fk`, `nombre`, `telefono_cifrado`, `contratado_en` | Negocio (sin teléfono) | 15 |
| `ope_regla_comision` | Regla de comisión | `nombre`, `tasa`, `id_categoria_fk` o `id_producto_fk` (a lo más uno; ninguno: aplica a todo), `vigente_desde`, `vigente_hasta` | No | 15 |
| `ope_comision` | Comisión generada por una partida. Solo agregar | `id_sucursal_fk`, `id_empleado_fk`, `id_venta_partida_fk`, `id_regla_comision_fk`, `importe_base`, `tasa`, `importe`, `id_pago_comision_fk` (nulo hasta pagarse) | No | 15 |
| `ope_pago_comision` | Pago de comisiones de un periodo | `id_empleado_fk`, `periodo_inicio`, `periodo_fin`, `total`, `pagado_en` | No | 15 |
| `ope_categoria_gasto` | Categoría de gasto | `nombre` | Negocio | 15 |
| `ope_gasto` | Gasto | `id_sucursal_fk`, `id_categoria_gasto_fk`, `id_proveedor_fk` (nulo), `id_metodo_pago_fk`, `id_movimiento_caja_fk` (si salió de la caja), `importe`, `ocurrido_en`, `notas` | Sucursal | 15 |
| `ope_cuenta_por_cobrar` | Fiado | `id_sucursal_fk`, `id_cliente_fk`, `id_venta_fk`, `importe`, `vence_en`, `id_estado_cuenta_fk` | Negocio | 15 |
| `ope_abono_cuenta_por_cobrar` | Abono a un fiado. Solo agregar | `id_sucursal_fk`, `id_cuenta_por_cobrar_fk`, `id_metodo_pago_fk`, `importe`, `ocurrido_en` | Negocio | 15 |
| `ope_cuenta_por_pagar` | Deuda con un proveedor | `id_proveedor_fk`, `id_compra_fk`, `importe`, `vence_en`, `id_estado_cuenta_fk` | No | 15 |
| `ope_pago_cuenta_por_pagar` | Pago a un proveedor. Solo agregar | `id_cuenta_por_pagar_fk`, `id_metodo_pago_fk`, `importe`, `ocurrido_en` | No | 15 |

El saldo de una cuenta es su importe menos sus abonos. No se guarda aparte.

### Tickets por WhatsApp (módulo `messaging`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `ope_cuenta_whatsapp` | La cuenta personal de WhatsApp desde la que el negocio envía sus tickets. Se vincula desde la app | `id_sucursal_fk` (nulo: todo el negocio), `telefono_cifrado`, `id_estado_vinculacion_fk`, `vinculada_en`, `ultima_conexion_en` | Negocio (para mostrar si está vinculada, sin el teléfono) | 9 (Bloque B) |
| `ope_plantilla_ticket` | Plantilla del ticket. Cada negocio nace con la predeterminada y puede editarla | `nombre` (único por negocio), `encabezado`, `cuerpo`, `pie`, `version_plantilla` (sube al cambiar el texto), `es_predeterminada` | No | 9 |
| `ope_envio_ticket` | Cada envío, con su resultado | `id_sucursal_fk`, `id_venta_fk`, `id_plantilla_ticket_fk` y `version_plantilla` (nulos hasta que se arma el texto), `id_estado_envio_fk`, `id_motivo_omision_fk` (solo si se omitió), `es_manual`, `es_simulado`, `intentos`, `ultimo_intento_en`, `proximo_intento_en`, `enviado_en`, `id_externo`, `ultimo_error` (solo la clase del error), `llave_idempotencia` (única por negocio) | Sucursal (para mostrar si el ticket salió) | 9 |
| `ope_envio_ticket_contenido` | A quién se mandó y qué decía. Un registro por envío | `id_envio_ticket_fk` (único), `telefono_destino_cifrado`, `texto`, `id_llave_cifrado_fk` | No | 9 |

Notas:

- Hay un solo envío automático por venta, aunque la plantilla cambie. Cada reenvío manual es un envío aparte y cuenta para el límite diario.
- Una venta sin cliente no deja envío. Si falta el teléfono o el consentimiento, el envío queda omitido con su motivo.
- El texto se arma en el primer intento y cada reintento manda el mismo. El teléfono es siempre el vigente.
- `proximo_intento_en` cumple dos papeles: mientras el ticket sale lo mantiene apartado, y si falló dice cuándo reintentar.
- Un negocio puede tener más de una cuenta de WhatsApp: cada una es una fila de `ope_cuenta_whatsapp`. El propietario prevé enviar desde dos cuentas personales.
- La sesión de WhatsApp (lo que da acceso a la cuenta) **nunca se guarda en esta base**. Vive en el servicio de WhatsApp. Aquí solo se sabe si la cuenta está vinculada.
- El campo se llama `version_plantilla` porque `version` ya es la columna común de concurrencia.

## Esquema `aud`

| Tabla | Para qué | Campos propios | Baja al dispositivo | Fase |
|-------|----------|----------------|---------------------|-----------|
| `aud_bitacora` | Quién modificó qué, cuándo y desde dónde. La escribe la base con un disparador. Nadie la modifica | `id_negocio_fk` (nulo en tablas globales), `id_dispositivo_fk` (nulo), `direccion_ip`, `usuario_bd`, `id_operacion_bitacora_fk`, `id_origen_operacion_fk`, `id_momento_bitacora_fk` (antes o después), `id_operacion` (lo comparten el antes y el después de un mismo cambio), `esquema`, `tabla`, `id_registro`, `valores` (JSON: la copia del registro en ese momento), `id_peticion` | No | 4 |

- **Quién** es `creado_por` y **cuándo** es `creado_en`: en la bitácora, los campos de auditoría son el dato mismo.
- **Un registro del antes y otro del después.** Un alta escribe solo el después; un cambio, una inactivación o una reactivación escriben los dos; un borrado, solo el antes. La API los junta por `id_operacion` y los entrega como un solo registro.
- Los datos cifrados se copian cifrados. La bitácora nunca tiene un dato sensible en claro.
- También registra los inicios de sesión y los accesos rechazados, que escribe la API con una función de la base.
- Crecerá mucho. Partirla por mes se decide cuando haya datos que lo justifiquen.

## Serie de permisos

La regla de permisos de un usuario es **su rol**, y se elige al darlo de alta en el negocio. Un usuario tiene un solo rol por negocio. Cada negocio nace con estos seis y puede crear los suyos.

| Módulo (clave) | Propietario | Administrador | Gerente | Cajero | Almacenista | Consulta |
|----------------|-------------|---------------|---------|--------|-------------|----------|
| Usuarios, roles y dispositivos (`acceso`) | Todo | Todo | Ver | — | — | Ver |
| Negocio, sucursales y propiedades (`organizacion`) | Todo | Todo, salvo inactivar el negocio | Ver | — | — | Ver |
| Suscripción (`suscripciones`) | Todo | Ver | — | — | — | — |
| Catálogo (`catalogo`) | Todo | Todo | Todo | Ver | Ver | Ver |
| Inventario (`inventario`) | Todo | Todo | Todo | Ver existencias | Todo | Ver |
| Compras (`compras`) | Todo | Todo | Todo | — | Ver y recibir | Ver |
| Ventas (`ventas`) | Todo | Todo | Todo, incluido cancelar y devolver | Vender y ver sus ventas | — | Ver |
| Caja (`caja`) | Todo | Todo | Todo | Abrir y cerrar su turno, registrar movimientos | — | Ver |
| Clientes (`clientes`) | Todo | Todo | Todo | Ver, crear y editar | — | Ver |
| Cotizaciones y pedidos (`cotizaciones_pedidos`) | Todo | Todo | Todo | Ver, crear y editar | — | Ver |
| Empleados (`empleados`) | Todo | Todo | Ver | — | — | Ver |
| Comisiones (`comisiones`) | Todo | Todo | Ver | Ver las suyas | — | Ver |
| Finanzas (`finanzas`) | Todo | Todo | Gastos y ver cuentas | Registrar abonos | — | Ver |
| Tickets por WhatsApp (`mensajeria`) | Todo | Todo | Enviar y ver envíos | Enviar y ver envíos | — | Ver envíos |
| Bitácora (`auditoria`) | Ver | Ver | — | — | — | — |

- Acciones básicas de cada recurso: `ver`, `crear`, `editar` e `inactivar`. No existe "borrar".
- Acciones especiales donde hacen falta: `cancelar` (venta), `abrir` y `cerrar` (turno de caja), `aplicar` (conteo), `configurar` (cuenta de WhatsApp) y `enviar` (ticket).
- "Todo" significa todas las acciones de todos los recursos del módulo. La lista exacta de permisos la declara cada módulo al implementarse.
- Solo el propietario puede cambiar el plan, inactivar el negocio o nombrar a otro propietario.

## Qué baja a cada dispositivo

Base de las reglas de sincronización. Solo se sincronizan registros activos.

| Alcance | Tablas |
|---------|--------|
| Todos los dispositivos | Los catálogos de `cat` |
| Todo el negocio | Sucursales, propiedades, nombres de usuarios, catálogo completo (categorías, impuestos, productos, variantes, códigos, atributos, recetas, listas y precios), descuentos, formas de pago, clientes, proveedores, puestos y empleados, categorías de gasto, cuentas por cobrar y sus abonos, estado de la cuenta de WhatsApp |
| Solo sus sucursales | Dispositivos, existencias, conteos, traspasos, cajas, turnos y movimientos de caja, ventas recientes con sus partidas, impuestos, pagos y devoluciones, cotizaciones, pedidos, compras, gastos, estado de los tickets enviados |
| Solo el propio usuario | Su negocio y su resumen de permisos (este último no es una tabla) |
| Nunca | Identidades, sesiones, invitaciones, PIN, roles y permisos, membresías, llaves de cifrado y rotaciones, planes y consumo, movimientos de inventario históricos, discrepancias, puntos de lealtad, comisiones, cuentas por pagar, plantillas de ticket, el teléfono y el texto de los tickets enviados, bitácora, eventos pendientes, llaves de idempotencia y migraciones |

Las columnas cifradas y sus huellas nunca bajan: un dispositivo recibe el nombre de un cliente, pero no su teléfono ni su correo. Esos datos se piden a la API, con conexión y con permiso.

La sincronización empieza por el catálogo (Fase 8 de companion-api). Cada módulo agrega sus tablas al implementarse.
