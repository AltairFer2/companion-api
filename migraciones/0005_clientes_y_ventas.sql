-- 0005: clientes y venta de mostrador. Clientes con su teléfono y correo
-- cifrados, formas de pago y la venta con sus partidas, impuestos y pagos.

CALL sis.crear_catalogo('tipo_metodo_pago');
CALL sis.crear_catalogo('estado_venta');

INSERT INTO cat.cat_tipo_metodo_pago (id_tipo_metodo_pago_pk, clave, nombre) VALUES
    (1, 'efectivo', 'Efectivo'),
    (2, 'tarjeta', 'Tarjeta'),
    (3, 'transferencia', 'Transferencia'),
    (4, 'otro', 'Otro');

INSERT INTO cat.cat_estado_venta (id_estado_venta_pk, clave, nombre) VALUES
    (1, 'completada', 'Completada'),
    (2, 'cancelada', 'Cancelada');

-- Cliente del negocio. Su teléfono y su correo van cifrados y no bajan a los
-- dispositivos. No lleva RFC ni datos fiscales.
CREATE TABLE ope.ope_cliente (
    id_cliente_pk        uuid           NOT NULL,
    id_negocio_fk        uuid           NOT NULL,
    nombre               varchar(150)   NOT NULL,
    telefono_cifrado     bytea,
    telefono_huella      bytea,
    correo_cifrado       bytea,
    correo_huella        bytea,
    id_llave_cifrado_fk  uuid,
    acepta_whatsapp      boolean        NOT NULL DEFAULT false,
    acepto_whatsapp_en   timestamptz,
    limite_credito       numeric(14,2)  NOT NULL DEFAULT 0,
    notas                text,
    id_estatus_fk        smallint       NOT NULL DEFAULT 1,
    version              integer        NOT NULL,
    creado_por           uuid           NOT NULL,
    creado_en            timestamptz    NOT NULL,
    actualizado_por      uuid           NOT NULL,
    actualizado_en       timestamptz    NOT NULL,
    CONSTRAINT cliente_pk  PRIMARY KEY (id_cliente_pk),
    CONSTRAINT cliente_ck1 CHECK (limite_credito >= 0),
    CONSTRAINT cliente_fk1 FOREIGN KEY (id_negocio_fk)       REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT cliente_fk2 FOREIGN KEY (id_llave_cifrado_fk) REFERENCES sis.sis_llave_cifrado (id_llave_cifrado_pk),
    CONSTRAINT cliente_fk3 FOREIGN KEY (id_estatus_fk)       REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT cliente_fk4 FOREIGN KEY (creado_por)          REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT cliente_fk5 FOREIGN KEY (actualizado_por)     REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_cliente', true);

-- Forma de pago del negocio.
CREATE TABLE ope.ope_metodo_pago (
    id_metodo_pago_pk       uuid         NOT NULL,
    id_negocio_fk           uuid         NOT NULL,
    id_tipo_metodo_pago_fk  smallint     NOT NULL,
    nombre                  varchar(60)  NOT NULL,
    id_estatus_fk           smallint     NOT NULL DEFAULT 1,
    version                 integer      NOT NULL,
    creado_por              uuid         NOT NULL,
    creado_en               timestamptz  NOT NULL,
    actualizado_por         uuid         NOT NULL,
    actualizado_en          timestamptz  NOT NULL,
    CONSTRAINT metodo_pago_pk  PRIMARY KEY (id_metodo_pago_pk),
    CONSTRAINT metodo_pago_uq1 UNIQUE (id_negocio_fk, nombre),
    CONSTRAINT metodo_pago_fk1 FOREIGN KEY (id_negocio_fk)          REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT metodo_pago_fk2 FOREIGN KEY (id_tipo_metodo_pago_fk) REFERENCES cat.cat_tipo_metodo_pago (id_tipo_metodo_pago_pk),
    CONSTRAINT metodo_pago_fk3 FOREIGN KEY (id_estatus_fk)          REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT metodo_pago_fk4 FOREIGN KEY (creado_por)             REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT metodo_pago_fk5 FOREIGN KEY (actualizado_por)        REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_metodo_pago', true);

-- Venta. Solo se agrega: cancelarla cambia su estado, no borra ni edita partidas.
-- El folio es la serie del dispositivo más su consecutivo.
CREATE TABLE ope.ope_venta (
    id_venta_pk             uuid           NOT NULL,
    id_negocio_fk           uuid           NOT NULL,
    id_sucursal_fk          uuid           NOT NULL,
    id_dispositivo_fk       uuid           NOT NULL,
    id_cliente_fk           uuid,
    id_usuario_vendedor_fk  uuid           NOT NULL,
    id_estado_venta_fk      smallint       NOT NULL,
    folio                   varchar(30)    NOT NULL,
    consecutivo             integer        NOT NULL,
    subtotal                numeric(14,2)  NOT NULL,
    total_descuento         numeric(14,2)  NOT NULL,
    total_impuesto          numeric(14,2)  NOT NULL,
    total                   numeric(14,2)  NOT NULL,
    total_pagado            numeric(14,2)  NOT NULL,
    cambio                  numeric(14,2)  NOT NULL,
    ocurrida_en             timestamptz    NOT NULL,
    notas                   text,
    cancelada_en            timestamptz,
    motivo_cancelacion      varchar(200),
    id_estatus_fk           smallint       NOT NULL DEFAULT 1,
    version                 integer        NOT NULL,
    creado_por              uuid           NOT NULL,
    creado_en               timestamptz    NOT NULL,
    actualizado_por         uuid           NOT NULL,
    actualizado_en          timestamptz    NOT NULL,
    CONSTRAINT venta_pk  PRIMARY KEY (id_venta_pk),
    CONSTRAINT venta_uq1 UNIQUE (id_negocio_fk, folio),
    CONSTRAINT venta_uq2 UNIQUE (id_dispositivo_fk, consecutivo),
    CONSTRAINT venta_ck1 CHECK (subtotal >= 0 AND total_descuento >= 0 AND total_impuesto >= 0 AND total >= 0),
    CONSTRAINT venta_ck2 CHECK (total_pagado >= total AND cambio = total_pagado - total),
    CONSTRAINT venta_fk1 FOREIGN KEY (id_negocio_fk)          REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT venta_fk2 FOREIGN KEY (id_sucursal_fk)         REFERENCES sis.sis_sucursal (id_sucursal_pk),
    CONSTRAINT venta_fk3 FOREIGN KEY (id_dispositivo_fk)      REFERENCES sis.sis_dispositivo (id_dispositivo_pk),
    CONSTRAINT venta_fk4 FOREIGN KEY (id_cliente_fk)          REFERENCES ope.ope_cliente (id_cliente_pk),
    CONSTRAINT venta_fk5 FOREIGN KEY (id_usuario_vendedor_fk) REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT venta_fk6 FOREIGN KEY (id_estado_venta_fk)     REFERENCES cat.cat_estado_venta (id_estado_venta_pk),
    CONSTRAINT venta_fk7 FOREIGN KEY (id_estatus_fk)          REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT venta_fk8 FOREIGN KEY (creado_por)             REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT venta_fk9 FOREIGN KEY (actualizado_por)        REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_venta', true);

-- Partida de una venta, con la foto del producto al momento de vender.
-- `importe` es el total de la partida, con descuento e impuestos.
CREATE TABLE ope.ope_venta_partida (
    id_venta_partida_pk  uuid           NOT NULL,
    id_negocio_fk        uuid           NOT NULL,
    id_sucursal_fk       uuid           NOT NULL,
    id_venta_fk          uuid           NOT NULL,
    id_variante_fk       uuid           NOT NULL,
    descripcion          varchar(260)   NOT NULL,
    cantidad             numeric(14,3)  NOT NULL,
    precio_unitario      numeric(14,2)  NOT NULL,
    importe_descuento    numeric(14,2)  NOT NULL,
    importe_impuesto     numeric(14,2)  NOT NULL,
    importe              numeric(14,2)  NOT NULL,
    costo_unitario       numeric(14,4)  NOT NULL,
    id_estatus_fk        smallint       NOT NULL DEFAULT 1,
    version              integer        NOT NULL,
    creado_por           uuid           NOT NULL,
    creado_en            timestamptz    NOT NULL,
    actualizado_por      uuid           NOT NULL,
    actualizado_en       timestamptz    NOT NULL,
    CONSTRAINT venta_partida_pk  PRIMARY KEY (id_venta_partida_pk),
    CONSTRAINT venta_partida_ck1 CHECK (cantidad > 0),
    CONSTRAINT venta_partida_ck2 CHECK (precio_unitario >= 0 AND importe_descuento >= 0 AND importe_impuesto >= 0 AND importe >= 0),
    CONSTRAINT venta_partida_fk1 FOREIGN KEY (id_negocio_fk)   REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT venta_partida_fk2 FOREIGN KEY (id_sucursal_fk)  REFERENCES sis.sis_sucursal (id_sucursal_pk),
    CONSTRAINT venta_partida_fk3 FOREIGN KEY (id_venta_fk)     REFERENCES ope.ope_venta (id_venta_pk),
    CONSTRAINT venta_partida_fk4 FOREIGN KEY (id_variante_fk)  REFERENCES ope.ope_variante (id_variante_pk),
    CONSTRAINT venta_partida_fk5 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT venta_partida_fk6 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT venta_partida_fk7 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_venta_partida', true);

-- Desglose de los impuestos de una partida, con la tasa que tenían al vender.
CREATE TABLE ope.ope_venta_partida_impuesto (
    id_venta_partida_impuesto_pk  uuid           NOT NULL,
    id_negocio_fk                 uuid           NOT NULL,
    id_sucursal_fk                uuid           NOT NULL,
    id_venta_partida_fk           uuid           NOT NULL,
    id_impuesto_fk                uuid           NOT NULL,
    tasa                          numeric(7,4)   NOT NULL,
    importe                       numeric(14,2)  NOT NULL,
    id_estatus_fk                 smallint       NOT NULL DEFAULT 1,
    version                       integer        NOT NULL,
    creado_por                    uuid           NOT NULL,
    creado_en                     timestamptz    NOT NULL,
    actualizado_por               uuid           NOT NULL,
    actualizado_en                timestamptz    NOT NULL,
    CONSTRAINT venta_partida_impuesto_pk  PRIMARY KEY (id_venta_partida_impuesto_pk),
    CONSTRAINT venta_partida_impuesto_uq1 UNIQUE (id_venta_partida_fk, id_impuesto_fk),
    CONSTRAINT venta_partida_impuesto_fk1 FOREIGN KEY (id_negocio_fk)       REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT venta_partida_impuesto_fk2 FOREIGN KEY (id_sucursal_fk)      REFERENCES sis.sis_sucursal (id_sucursal_pk),
    CONSTRAINT venta_partida_impuesto_fk3 FOREIGN KEY (id_venta_partida_fk) REFERENCES ope.ope_venta_partida (id_venta_partida_pk),
    CONSTRAINT venta_partida_impuesto_fk4 FOREIGN KEY (id_impuesto_fk)      REFERENCES ope.ope_impuesto (id_impuesto_pk),
    CONSTRAINT venta_partida_impuesto_fk5 FOREIGN KEY (id_estatus_fk)       REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT venta_partida_impuesto_fk6 FOREIGN KEY (creado_por)          REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT venta_partida_impuesto_fk7 FOREIGN KEY (actualizado_por)     REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_venta_partida_impuesto', true);

-- Pago de una venta. Puede haber varios.
CREATE TABLE ope.ope_venta_pago (
    id_venta_pago_pk   uuid           NOT NULL,
    id_negocio_fk      uuid           NOT NULL,
    id_sucursal_fk     uuid           NOT NULL,
    id_venta_fk        uuid           NOT NULL,
    id_metodo_pago_fk  uuid           NOT NULL,
    importe            numeric(14,2)  NOT NULL,
    referencia         varchar(80),
    id_estatus_fk      smallint       NOT NULL DEFAULT 1,
    version            integer        NOT NULL,
    creado_por         uuid           NOT NULL,
    creado_en          timestamptz    NOT NULL,
    actualizado_por    uuid           NOT NULL,
    actualizado_en     timestamptz    NOT NULL,
    CONSTRAINT venta_pago_pk  PRIMARY KEY (id_venta_pago_pk),
    CONSTRAINT venta_pago_ck1 CHECK (importe > 0),
    CONSTRAINT venta_pago_fk1 FOREIGN KEY (id_negocio_fk)     REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT venta_pago_fk2 FOREIGN KEY (id_sucursal_fk)    REFERENCES sis.sis_sucursal (id_sucursal_pk),
    CONSTRAINT venta_pago_fk3 FOREIGN KEY (id_venta_fk)       REFERENCES ope.ope_venta (id_venta_pk),
    CONSTRAINT venta_pago_fk4 FOREIGN KEY (id_metodo_pago_fk) REFERENCES ope.ope_metodo_pago (id_metodo_pago_pk),
    CONSTRAINT venta_pago_fk5 FOREIGN KEY (id_estatus_fk)     REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT venta_pago_fk6 FOREIGN KEY (creado_por)        REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT venta_pago_fk7 FOREIGN KEY (actualizado_por)   REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_venta_pago', true);
