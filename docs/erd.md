# Modelo de datos de `companion_pos`

**Estado:** segunda versión, rehecha con las reglas que dictó el propietario el 2026-12-13. Falta su confirmación de los puntos de [Pendiente de confirmar](#pendiente-de-confirmar). Nada de esto está implementado todavía.

Las reglas comunes (nombres, columnas comunes, usuarios de base de datos, bitácora) están en [convenciones-bd.md](convenciones-bd.md). Toda tabla lleva su llave primaria `id_<tabla>_pk`, `id_estatus_fk`, `version` y los cuatro campos de auditoría; aquí solo se listan los campos propios.

## Resumen

| Esquema | Qué guarda | Tablas | En el esqueleto |
|---------|-----------|--------|-----------------|
| `cat` | Catálogos de valores fijos | 36 | 22 |
| `sis` | Propiedades del sistema: negocios, usuarios, permisos, configuración | 22 | 18 |
| `ope` | Operación del negocio | 53 | 14 |
| `aud` | Bitácora de auditoría | 1 | 1 |
| | **Total** | **112** | **55** |

- La versión anterior tenía 67 tablas. Crece a 112 por la normalización: 36 son catálogos pequeños que antes eran textos sueltos, y lo que era JSON ahora son tablas.
- El esqueleto crea solo las tablas marcadas con ✔. Las demás son el diseño objetivo para cuando se implemente su módulo.
- Entre paréntesis, junto a cada grupo, va el módulo de código que lo administra.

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
| 2026-12-13 | Ventas y clientes **sí se desarrollan** en el esqueleto, lo necesario para que el envío del ticket funcione de punta a punta |
| 2026-12-13 | El envío por WhatsApp usa, por ahora, una cuenta personal que cada negocio configura desde la app |
| 2026-12-13 | Solo Android por ahora. iOS queda fuera |
| 2026-12-13 | Si Django no sirve para varios esquemas se puede cambiar de tecnología, a criterio de quien diseña. Resultado: Django se queda (sección 15 de las convenciones) |

## Pendiente de confirmar

Los puntos P1 a P9 están en la sección 17 de [convenciones-bd.md](convenciones-bd.md). Estos son los del modelo. Todo está aplicado con la recomendación indicada; basta con señalar lo que se quiera cambiar.

| # | Punto | Aplicado |
|---|-------|----------|
| M1 | Variantes de producto | Todo producto tiene al menos una variante. El producto es lo que se muestra; la variante es lo que se vende y se cuenta (SKU, precio, costo) |
| M2 | Precios con o sin impuesto | Con impuesto incluido, configurable por negocio con la propiedad `precios_incluyen_impuesto` |
| M3 | Folios de venta sin conexión | Serie del dispositivo más consecutivo local, por ejemplo `A1-000123` |
| M4 | Una persona en varios negocios | Usuario global con una membresía por negocio |
| M5 | Regla de permisos | **Un solo rol por usuario y negocio**, que se elige al darlo de alta. Seis roles iniciales (ver [Serie de permisos](#serie-de-permisos)) |
| M6 | Impuestos por producto | Un producto puede llevar varios impuestos (IVA más IEPS). La venta guarda el desglose por partida |
| M7 | Alcance del esqueleto | 55 tablas. Incluye la venta mínima y clientes; la venta del esqueleto todavía no mueve inventario ni caja |
| M8 | Mesas y comandas de restaurante | Fuera por ahora. El pedido lleva una etiqueta libre |
| M9 | Cobro de la suscripción | Fuera del modelo por ahora. Se guarda el plan, el periodo y el consumo, no los pagos |
| M10 | Catálogos de estado | Uno por tipo de documento (`cat_estado_venta`, `cat_estado_compra`...), para que la llave foránea impida asignar a una venta un estado de compra |
| M11 | Almacenes | La sucursal es el almacén. No hay almacenes dentro de una sucursal |

## Esquema `cat`

Llave primaria `smallint` con valores fijos. Cada tabla tiene `clave` (texto corto, único) y `nombre`. Solo el supervisor los modifica, por migración.

| Tabla | Valores iniciales | Campos adicionales | Esqueleto |
|-------|-------------------|--------------------|-----------|
| `cat_estatus` | activo, inactivo | | ✔ |
| `cat_tipo_negocio` | papelería, ferretería, abarrotes, restaurante, otro | | ✔ |
| `cat_moneda` | MXN | `simbolo`, `decimales` | ✔ |
| `cat_zona_horaria` | Las de México | | ✔ |
| `cat_plataforma` | android, windows, web | | ✔ |
| `cat_metodo_autenticacion` | google, pin | | ✔ |
| `cat_proveedor_identidad` | google | | ✔ |
| `cat_modulo` | Los dieciséis módulos, con su clave en español | | ✔ |
| `cat_accion` | ver, crear, editar, inactivar, y las especiales (cancelar, abrir, cerrar, aplicar, configurar, enviar) | | ✔ |
| `cat_operacion_bitacora` | alta, cambio, inactivación, reactivación, borrado, inicio de sesión, acceso rechazado | | ✔ |
| `cat_origen_operacion` | api, sincronización, sistema, base de datos | | ✔ |
| `cat_tipo_dato` | texto, entero, decimal, booleano | | ✔ |
| `cat_tipo_evento` | `venta.completada` | | ✔ |
| `cat_resultado_operacion` | aceptada, rechazada | | ✔ |
| `cat_metrica_consumo` | tickets de WhatsApp, sucursales, usuarios, dispositivos | | Después |
| `cat_tipo_producto` | simple, con variantes, servicio, receta | | ✔ |
| `cat_unidad_medida` | pieza, kilogramo, gramo, litro, metro, caja, paquete, servicio | `abreviatura`, `permite_decimales` | ✔ |
| `cat_tipo_impuesto` | IVA, IEPS | | ✔ |
| `cat_tipo_movimiento_inventario` | venta, compra, ajuste de entrada, ajuste de salida, traspaso de salida, traspaso de entrada, conteo, devolución, merma | `signo` (suma o resta) | Después |
| `cat_tipo_metodo_pago` | efectivo, tarjeta, transferencia, crédito, otro | | ✔ |
| `cat_tipo_movimiento_caja` | entrada, salida | | Después |
| `cat_tipo_descuento` | porcentaje, monto | | Después |
| `cat_tipo_movimiento_puntos` | compra, canje, ajuste | | Después |
| `cat_estado_venta` | completada, cancelada | | ✔ |
| `cat_estado_envio` | pendiente, enviado, fallido, omitido | | ✔ |
| `cat_estado_evento` | pendiente, publicado, fallido | | ✔ |
| `cat_estado_vinculacion` | sin vincular, esperando código, vinculada, desconectada | | ✔ |
| `cat_estado_turno_caja` | abierto, cerrado | | Después |
| `cat_estado_conteo` | borrador, aplicado, cancelado | | Después |
| `cat_estado_traspaso` | borrador, enviado, recibido, cancelado | | Después |
| `cat_estado_cotizacion` | borrador, enviada, aceptada, vencida, convertida, cancelada | | Después |
| `cat_estado_pedido` | abierto, listo, entregado, cancelado, convertido | | Después |
| `cat_estado_compra` | borrador, pedida, recibida, cancelada | | Después |
| `cat_estado_cuenta` | pendiente, parcial, pagada, cancelada | | Después |
| `cat_estado_suscripcion` | prueba, activa, vencida, cancelada | | Después |
| `cat_estado_discrepancia` | abierta, resuelta | | Después |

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
```

### Negocios y sucursales (módulo `org`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `sis_negocio` | El negocio que contrata Mitsu. Tabla global. Inactivo significa suspendido | `nombre`, `id_tipo_negocio_fk`, `id_moneda_fk`, `id_zona_horaria_fk` | Usuario (solo su negocio) | ✔ |
| `sis_sucursal` | Sucursal. También es el almacén | `id_negocio_fk`, `nombre`, `clave`, `direccion`, `telefono`, `id_zona_horaria_fk` | Negocio | ✔ |

### Propiedades del sistema (módulo `org`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `sis_propiedad` | Definición de cada propiedad configurable. Tabla global | `clave` (única), `nombre`, `descripcion`, `id_tipo_dato_fk`, `valor_predeterminado`, `es_por_negocio` | Negocio | ✔ |
| `sis_propiedad_negocio` | Valor que un negocio le da a una propiedad. Si no hay fila, vale el predeterminado | `id_negocio_fk`, `id_propiedad_fk`, `valor` | Negocio | ✔ |

Propiedades iniciales: `precios_incluyen_impuesto` (sí), `permite_venta_sin_existencia` (sí), `ventas_recientes_en_dispositivo` (cuántas ventas recientes baja cada dispositivo) y `limite_diario_tickets_whatsapp`.

### Usuarios, roles y permisos (módulo `iam`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `sis_usuario` | Una persona. Tabla global. Incluye al usuario de sistema | `nombre`, `correo` (nulo para cajeros sin cuenta de Google) | Negocio (solo el nombre, para mostrar quién vendió) | ✔ |
| `sis_usuario_negocio` | Pertenencia de una persona a un negocio, con **su rol**. Inactiva significa acceso revocado | `id_usuario_fk`, `id_negocio_fk`, `id_rol_fk`, `es_propietario`, `todas_las_sucursales`, `ingreso_en` | No | ✔ |
| `sis_usuario_sucursal` | Sucursales a las que entra, cuando no son todas | `id_negocio_fk`, `id_usuario_negocio_fk`, `id_sucursal_fk` | No | ✔ |
| `sis_identidad` | La cuenta de Firebase de una persona. Tabla global | `id_usuario_fk`, `id_proveedor_identidad_fk`, `uid_firebase` (único), `correo`, `correo_verificado`, `ultimo_acceso_en` | No | ✔ |
| `sis_invitacion` | Invitación para entrar a un negocio | `id_negocio_fk`, `correo`, `id_rol_fk`, `id_sucursal_fk` (nulo: todas), `hash_token`, `vence_en`, `aceptada_en`, `id_usuario_acepta_fk` | No | ✔ |
| `sis_dispositivo` | Dispositivo enrolado por un administrador. Inactivo significa revocado | `id_negocio_fk`, `id_sucursal_fk`, `nombre`, `id_plataforma_fk`, `serie` (para los folios), `hash_credencial`, `id_usuario_enrola_fk`, `enrolado_en`, `ultima_conexion_en` | Sucursal (sin el hash) | ✔ |
| `sis_sesion` | Sesión abierta. Inactiva significa cerrada o revocada | `id_negocio_fk`, `id_usuario_fk`, `id_dispositivo_fk` (nulo), `id_metodo_autenticacion_fk`, `hash_token_renovacion`, `vence_en`, `ultimo_uso_en` | No | ✔ |
| `sis_permiso` | Cada permiso que existe. Tabla global, cargada desde lo que declara cada módulo | `id_modulo_fk`, `recurso`, `id_accion_fk`, `descripcion` | No | ✔ |
| `sis_rol` | Regla de permisos de un negocio | `id_negocio_fk`, `nombre`, `descripcion`, `es_de_sistema` | No | ✔ |
| `sis_rol_permiso` | Permisos que otorga un rol | `id_negocio_fk`, `id_rol_fk`, `id_permiso_fk` | No | ✔ |
| `sis_pin_usuario` | PIN de un cajero en un dispositivo. Solo el hash (argon2) | `id_negocio_fk`, `id_usuario_fk`, `id_dispositivo_fk`, `hash_pin`, `intentos_fallidos`, `bloqueado_hasta` | No | ✔ |

Notas:

- La clave de un permiso se arma con sus tres partes: `modulo.recurso.accion`, por ejemplo `catalogo.producto.inactivar`. No se guarda aparte.
- El resumen de permisos que usa la app sin conexión no es una tabla: la API lo calcula al iniciar sesión y la app lo guarda cifrado.
- El PIN es único por persona y dispositivo: solo vale en el dispositivo donde se dio de alta.
- Ningún hash baja a los dispositivos ni puede leerlo la conexión de solo lectura.

### Planes y consumo (módulo `subscriptions`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `sis_plan` | Plan que vende Mitsu. Tabla global | `nombre`, `descripcion` | No | Después |
| `sis_plan_limite` | Tope de un plan para una métrica | `id_plan_fk`, `id_metrica_consumo_fk`, `cantidad_maxima` | No | Después |
| `sis_suscripcion` | Plan contratado por un negocio | `id_negocio_fk`, `id_plan_fk`, `id_estado_suscripcion_fk`, `inicia_en`, `termina_en`, `prueba_termina_en` | No | Después |
| `sis_consumo` | Consumo medido por mes | `id_negocio_fk`, `id_metrica_consumo_fk`, `periodo`, `cantidad` | No | Después |

### Infraestructura (módulos `sync` y `common`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `sis_evento_pendiente` | Eventos por publicar, escritos en la misma transacción que el cambio que los originó | `id_negocio_fk`, `id_tipo_evento_fk`, `id_registro_origen`, `contenido` (JSON), `ocurrido_en`, `id_estado_evento_fk`, `intentos`, `ultimo_error`, `publicado_en` | No | ✔ |
| `sis_llave_idempotencia` | Cada operación recibida con su resultado. Reenviarla devuelve lo mismo sin repetirla | `id_negocio_fk`, `llave`, `id_origen_operacion_fk`, `id_dispositivo_fk`, `recurso`, `id_registro`, `hash_peticion`, `id_resultado_operacion_fk`, `motivo_rechazo`, `respuesta` (JSON) | No | ✔ |
| `sis_migracion` | Qué archivos de migración se aplicaron. Tabla global | `numero` (único), `nombre`, `hash_contenido`, `aplicada_en` | No | ✔ |

El módulo `sync` no tiene tablas propias: usa `sis_llave_idempotencia` y aplica cada operación con los servicios del módulo que corresponda.

## Esquema `ope`

Todas las tablas llevan `id_negocio_fk`.

### Catálogo (módulo `catalog`)

```mermaid
erDiagram
    ope_categoria |o--o{ ope_categoria : "contiene a"
    ope_categoria |o--o{ ope_producto : agrupa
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

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `ope_categoria` | Categoría, con subcategorías | `id_categoria_padre_fk` (nulo), `nombre`, `orden` | Negocio | ✔ |
| `ope_impuesto` | Impuesto del negocio, por ejemplo "IVA 16 %" | `id_tipo_impuesto_fk`, `nombre`, `tasa`, `es_predeterminado` | Negocio | ✔ |
| `ope_producto` | Lo que el negocio ofrece | `id_categoria_fk` (nulo), `id_tipo_producto_fk`, `id_unidad_medida_fk`, `nombre`, `descripcion`, `controla_inventario`, `url_imagen` | Negocio | ✔ |
| `ope_producto_impuesto` | Impuestos que gravan un producto | `id_producto_fk`, `id_impuesto_fk` | Negocio | ✔ |
| `ope_variante` | Lo que se vende y se cuenta | `id_producto_fk`, `nombre` (nulo en producto simple), `sku` (único por negocio), `precio`, `costo` | Negocio | ✔ |
| `ope_codigo_barras` | Códigos de una variante, incluido el de la caja | `id_variante_fk`, `codigo` (único por negocio), `piezas` (cuántas representa) | Negocio | Después |
| `ope_atributo` | Característica que distingue variantes: color, talla | `nombre` | Negocio | Después |
| `ope_atributo_valor` | Valor posible: rojo, chico | `id_atributo_fk`, `valor` | Negocio | Después |
| `ope_variante_atributo_valor` | Valores que tiene una variante | `id_variante_fk`, `id_atributo_valor_fk` | Negocio | Después |
| `ope_receta_insumo` | Insumos de una receta o de un paquete | `id_producto_fk`, `id_variante_insumo_fk`, `cantidad` | Negocio | Después |
| `ope_lista_precios` | Lista de precios: mayoreo, por sucursal | `id_sucursal_fk` (nulo: todas), `nombre` | Negocio | Después |
| `ope_precio` | Precio de una variante en una lista | `id_lista_precios_fk`, `id_variante_fk`, `precio`, `cantidad_minima`, `vigente_desde`, `vigente_hasta` | Negocio | Después |

Las tarifas de servicios que consultará Mitsu Asistente (impresión por tamaño, color y papel, con precio de mayoreo y vigencia) no necesitan tabla propia: son productos de tipo servicio, con variantes por atributo y precios por cantidad mínima.

### Inventario (módulo `inventory`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `ope_existencia` | Existencia actual por variante y sucursal | `id_sucursal_fk`, `id_variante_fk`, `cantidad`, `cantidad_minima` (alerta de existencia baja) | Sucursal | Después |
| `ope_movimiento_inventario` | Cada entrada o salida. Solo agregar | `id_sucursal_fk`, `id_variante_fk`, `id_tipo_movimiento_inventario_fk`, `cantidad`, `costo_unitario`, `ocurrido_en`, `id_dispositivo_fk`, `notas`, y la partida que lo originó: `id_venta_partida_fk`, `id_compra_partida_fk`, `id_traspaso_partida_fk`, `id_conteo_partida_fk` o `id_devolucion_partida_fk` (a lo más una) | No (el dispositivo sube los suyos) | Después |
| `ope_conteo` | Conteo físico | `id_sucursal_fk`, `id_estado_conteo_fk`, `id_usuario_cuenta_fk`, `aplicado_en` | Sucursal | Después |
| `ope_conteo_partida` | Partida del conteo | `id_sucursal_fk`, `id_conteo_fk`, `id_variante_fk`, `cantidad_esperada`, `cantidad_contada` | Sucursal | Después |
| `ope_traspaso` | Traspaso entre sucursales | `id_sucursal_origen_fk`, `id_sucursal_destino_fk`, `id_estado_traspaso_fk`, `enviado_en`, `recibido_en` | Sucursal | Después |
| `ope_traspaso_partida` | Partida del traspaso | `id_traspaso_fk`, `id_variante_fk`, `cantidad` | Sucursal | Después |
| `ope_discrepancia_inventario` | Venta sin conexión que dejó la existencia en negativo. La venta se acepta y se marca para revisión | `id_sucursal_fk`, `id_variante_fk`, `id_movimiento_inventario_fk`, `cantidad_resultante`, `id_estado_discrepancia_fk`, `id_usuario_resuelve_fk`, `resuelta_en` | No | Después |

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
    ope_plantilla_ticket ||--o{ ope_envio_ticket : "se usó en"
    ope_venta ||--o{ ope_devolucion : "se devuelve en"
    ope_caja ||--o{ ope_turno_caja : "se abre en"
    ope_turno_caja |o--o{ ope_venta : "se cobra en"
```

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `ope_cliente` | Cliente | `nombre`, `telefono` (E.164), `correo`, `acepta_whatsapp`, `acepto_whatsapp_en`, `limite_credito`, `notas` | Negocio | ✔ |
| `ope_metodo_pago` | Forma de pago del negocio | `nombre`, `id_tipo_metodo_pago_fk` | Negocio | ✔ |
| `ope_venta` | Venta. Solo agregar | `id_sucursal_fk`, `id_dispositivo_fk`, `id_cliente_fk` (nulo), `id_usuario_vendedor_fk`, `folio` (único por negocio), `id_estado_venta_fk`, `subtotal`, `total_descuento`, `total_impuesto`, `total`, `total_pagado`, `cambio`, `ocurrida_en`, `notas` | Sucursal (solo las más recientes) | ✔ |
| `ope_venta_partida` | Partida, con la foto del producto al vender | `id_sucursal_fk`, `id_venta_fk`, `id_variante_fk`, `descripcion`, `cantidad`, `precio_unitario`, `importe_descuento`, `importe_impuesto`, `importe`, `costo_unitario` | Sucursal (recientes) | ✔ |
| `ope_venta_partida_impuesto` | Desglose de impuestos de una partida | `id_sucursal_fk`, `id_venta_partida_fk`, `id_impuesto_fk`, `tasa`, `importe` | Sucursal (recientes) | ✔ |
| `ope_venta_pago` | Pago de una venta. Puede haber varios | `id_sucursal_fk`, `id_venta_fk`, `id_metodo_pago_fk`, `importe`, `referencia` | Sucursal (recientes) | ✔ |
| `ope_devolucion` | Devolución | `id_sucursal_fk`, `id_venta_fk`, `motivo`, `total_reembolso`, `ocurrida_en` | Sucursal (recientes) | Después |
| `ope_devolucion_partida` | Partida devuelta | `id_sucursal_fk`, `id_devolucion_fk`, `id_venta_partida_fk`, `cantidad`, `importe_reembolso` | Sucursal (recientes) | Después |
| `ope_descuento` | Descuento o promoción | `nombre`, `id_tipo_descuento_fk`, `valor`, `id_categoria_fk` o `id_producto_fk` (a lo más uno; ninguno: aplica a todo), `vigente_desde`, `vigente_hasta` | Negocio | Después |
| `ope_caja` | Caja física | `id_sucursal_fk`, `nombre` | Sucursal | Después |
| `ope_turno_caja` | Turno de caja, de la apertura al corte | `id_sucursal_fk`, `id_caja_fk`, `id_usuario_abre_fk`, `abierto_en`, `importe_apertura`, `id_usuario_cierra_fk`, `cerrado_en`, `importe_esperado`, `importe_contado`, `diferencia`, `id_estado_turno_caja_fk` | Sucursal | Después |
| `ope_movimiento_caja` | Entrada o salida de efectivo que no es venta. Solo agregar | `id_sucursal_fk`, `id_turno_caja_fk`, `id_tipo_movimiento_caja_fk`, `importe`, `motivo`, `ocurrido_en` | Sucursal | Después |
| `ope_movimiento_puntos` | Puntos de lealtad ganados o canjeados. Solo agregar | `id_cliente_fk`, `id_venta_fk` (nulo), `puntos`, `id_tipo_movimiento_puntos_fk` | No | Después |

Notas:

- En el esqueleto la venta se registra completa (partidas, impuestos y pagos) y dispara el envío del ticket. **Todavía no descuenta inventario ni pertenece a un turno de caja:** `ope_venta` recibe `id_turno_caja_fk` cuando se implemente `cash`.
- Cancelar una venta cambia su estado. Las partidas no se tocan.
- El saldo de puntos de un cliente es la suma de sus movimientos. No se guarda aparte.
- `ope_cliente` no tiene RFC ni datos fiscales.

### Cotizaciones y pedidos (módulo `quotes_orders`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `ope_cotizacion` | Cotización | `id_sucursal_fk`, `id_cliente_fk`, `folio`, `id_estado_cotizacion_fk`, `vigente_hasta`, `total` | Sucursal | Después |
| `ope_cotizacion_partida` | Partida de la cotización | `id_sucursal_fk`, `id_cotizacion_fk`, `id_variante_fk`, `descripcion`, `cantidad`, `precio_unitario`, `importe` | Sucursal | Después |
| `ope_pedido` | Pedido o apartado | `id_sucursal_fk`, `id_cliente_fk`, `folio`, `etiqueta` (mesa o nombre), `id_estado_pedido_fk`, `importe_anticipo`, `total`, `id_venta_fk` (cuando se cobra) | Sucursal | Después |
| `ope_pedido_partida` | Partida del pedido | `id_sucursal_fk`, `id_pedido_fk`, `id_variante_fk`, `descripcion`, `cantidad`, `precio_unitario`, `importe` | Sucursal | Después |

### Compras (módulo `purchasing`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `ope_proveedor` | Proveedor | `nombre`, `nombre_contacto`, `telefono`, `correo`, `notas` | Negocio | Después |
| `ope_compra` | Compra | `id_sucursal_fk`, `id_proveedor_fk`, `folio`, `id_estado_compra_fk`, `subtotal`, `total_impuesto`, `total`, `esperada_en`, `recibida_en` | Sucursal | Después |
| `ope_compra_partida` | Partida de la compra | `id_sucursal_fk`, `id_compra_fk`, `id_variante_fk`, `cantidad`, `costo_unitario`, `importe` | Sucursal | Después |

Recibir una compra genera sus movimientos de inventario y actualiza el costo de la variante.

### Administración (módulos `employees`, `commissions` y `finance`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `ope_puesto` | Puesto de trabajo | `nombre` | Negocio | Después |
| `ope_empleado` | Empleado, tenga o no acceso a la app | `id_sucursal_fk`, `id_usuario_fk` (nulo), `id_puesto_fk`, `nombre`, `telefono`, `contratado_en` | Negocio | Después |
| `ope_regla_comision` | Regla de comisión | `nombre`, `tasa`, `id_categoria_fk` o `id_producto_fk` (a lo más uno; ninguno: aplica a todo), `vigente_desde`, `vigente_hasta` | No | Después |
| `ope_comision` | Comisión generada por una partida. Solo agregar | `id_sucursal_fk`, `id_empleado_fk`, `id_venta_partida_fk`, `id_regla_comision_fk`, `importe_base`, `tasa`, `importe`, `id_pago_comision_fk` (nulo hasta pagarse) | No | Después |
| `ope_pago_comision` | Pago de comisiones de un periodo | `id_empleado_fk`, `periodo_inicio`, `periodo_fin`, `total`, `pagado_en` | No | Después |
| `ope_categoria_gasto` | Categoría de gasto | `nombre` | Negocio | Después |
| `ope_gasto` | Gasto | `id_sucursal_fk`, `id_categoria_gasto_fk`, `id_proveedor_fk` (nulo), `id_metodo_pago_fk`, `id_movimiento_caja_fk` (si salió de la caja), `importe`, `ocurrido_en`, `notas` | Sucursal | Después |
| `ope_cuenta_por_cobrar` | Fiado | `id_sucursal_fk`, `id_cliente_fk`, `id_venta_fk`, `importe`, `vence_en`, `id_estado_cuenta_fk` | Negocio | Después |
| `ope_abono_cuenta_por_cobrar` | Abono a un fiado. Solo agregar | `id_sucursal_fk`, `id_cuenta_por_cobrar_fk`, `id_metodo_pago_fk`, `importe`, `ocurrido_en` | Negocio | Después |
| `ope_cuenta_por_pagar` | Deuda con un proveedor | `id_proveedor_fk`, `id_compra_fk`, `importe`, `vence_en`, `id_estado_cuenta_fk` | No | Después |
| `ope_pago_cuenta_por_pagar` | Pago a un proveedor. Solo agregar | `id_cuenta_por_pagar_fk`, `id_metodo_pago_fk`, `importe`, `ocurrido_en` | No | Después |

El saldo de una cuenta es su importe menos sus abonos. No se guarda aparte.

### Tickets por WhatsApp (módulo `messaging`)

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `ope_cuenta_whatsapp` | La cuenta personal de WhatsApp desde la que el negocio envía sus tickets. Se vincula desde la app | `id_sucursal_fk` (nulo: todo el negocio), `telefono` (E.164), `id_estado_vinculacion_fk`, `vinculada_en`, `ultima_conexion_en` | Negocio (para mostrar si está vinculada) | ✔ |
| `ope_plantilla_ticket` | Plantilla del ticket | `nombre`, `encabezado`, `cuerpo`, `pie`, `version_plantilla`, `es_predeterminada` | No | ✔ |
| `ope_envio_ticket` | Cada envío, con su resultado | `id_sucursal_fk`, `id_venta_fk`, `id_plantilla_ticket_fk`, `version_plantilla`, `telefono_destino`, `id_estado_envio_fk`, `intentos`, `proximo_intento_en`, `id_externo`, `error`, `llave_idempotencia` (única), `enviado_en` | Sucursal (para mostrar "pendiente" o "enviado") | ✔ |

Notas:

- Hay un solo envío por venta y versión de plantilla.
- La sesión de WhatsApp (lo que da acceso a la cuenta) **nunca se guarda en esta base**. Vive en el servicio de WhatsApp. Aquí solo se sabe si la cuenta está vinculada.
- El campo se llama `version_plantilla` porque `version` ya es la columna común de concurrencia.

## Esquema `aud`

| Tabla | Para qué | Campos propios | Baja al dispositivo | Esqueleto |
|-------|----------|----------------|---------------------|-----------|
| `aud_bitacora` | Quién modificó qué, cuándo y desde dónde. La escribe la base con un disparador. Nadie la modifica | `id_negocio_fk` (nulo en tablas globales), `id_dispositivo_fk` (nulo), `direccion_ip`, `usuario_bd`, `id_operacion_bitacora_fk`, `id_origen_operacion_fk`, `esquema`, `tabla`, `id_registro`, `valores_anteriores` (JSON), `valores_nuevos` (JSON), `id_peticion` | No | ✔ |

- **Quién** es `creado_por` y **cuándo** es `creado_en`: en la bitácora, los campos de auditoría son el dato mismo.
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
| Tickets por WhatsApp (`mensajeria`) | Todo | Todo | Enviar y ver envíos | Enviar | — | Ver envíos |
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
| Nunca | Identidades, sesiones, invitaciones, PIN, roles y permisos, membresías, planes y consumo, movimientos de inventario históricos, discrepancias, puntos de lealtad, comisiones, cuentas por pagar, plantillas de ticket, bitácora, eventos pendientes, llaves de idempotencia y migraciones |

El esqueleto sincroniza solo el catálogo. Lo demás se activa cuando se implemente su módulo.
