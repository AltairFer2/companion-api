-- 0008: crédito a clientes. El negocio activa el crédito de un cliente, abre
-- créditos (desde una venta o directo) con su plazo y, si quiere, una tasa fija
-- de 2 % a 30 % sobre el importe, y registra los abonos. El saldo no se guarda:
-- es el total menos los abonos. Cada abono guarda el saldo antes y después,
-- para que cada ticket muestre exactamente lo que pasó.

CALL sis.crear_catalogo('estado_credito');
CALL sis.crear_catalogo('tipo_plazo_credito');
CALL sis.crear_catalogo('frecuencia_pago');

INSERT INTO cat.cat_estado_credito (id_estado_credito_pk, clave, nombre) VALUES
    (1, 'vigente', 'Vigente'),
    (2, 'liquidado', 'Liquidado'),
    (3, 'cancelado', 'Cancelado');

INSERT INTO cat.cat_tipo_plazo_credito (id_tipo_plazo_credito_pk, clave, nombre) VALUES
    (1, 'pagos', 'Número de pagos'),
    (2, 'fecha_limite', 'Fecha límite');

INSERT INTO cat.cat_frecuencia_pago (id_frecuencia_pago_pk, clave, nombre) VALUES
    (1, 'semanal', 'Semanal'),
    (2, 'quincenal', 'Quincenal'),
    (3, 'mensual', 'Mensual');

-- Una venta se puede pagar a crédito: ese pago abre el crédito del cliente.
INSERT INTO cat.cat_tipo_metodo_pago (id_tipo_metodo_pago_pk, clave, nombre) VALUES
    (5, 'credito', 'Crédito');

INSERT INTO cat.cat_accion (id_accion_pk, clave, nombre) VALUES
    (11, 'abonar', 'Abonar');

INSERT INTO cat.cat_tipo_evento (id_tipo_evento_pk, clave, nombre) VALUES
    (2, 'credito.otorgado', 'Crédito otorgado'),
    (3, 'credito.abono_registrado', 'Abono a crédito registrado'),
    (4, 'credito.cancelado', 'Crédito cancelado');

-- El cliente solo puede recibir crédito si el negocio se lo activó. Su tasa
-- es el porcentaje fijo que se suma una sola vez a cada crédito nuevo: 0 sin
-- tasa, o de 2 a 30. Cada crédito puede llevar otra.
ALTER TABLE ope.ope_cliente
    ADD COLUMN credito_activo boolean       NOT NULL DEFAULT false,
    ADD COLUMN tasa_credito   numeric(5,2)  NOT NULL DEFAULT 0,
    ADD CONSTRAINT cliente_ck2 CHECK (tasa_credito = 0 OR tasa_credito BETWEEN 2 AND 30);

-- Crédito de un cliente. El total es el importe más su interés fijo.
CREATE TABLE ope.ope_credito (
    id_credito_pk              uuid           NOT NULL,
    id_negocio_fk              uuid           NOT NULL,
    id_sucursal_fk             uuid,
    id_cliente_fk              uuid           NOT NULL,
    id_venta_fk                uuid,
    id_estado_credito_fk       smallint       NOT NULL,
    folio                      varchar(30)    NOT NULL,
    consecutivo                integer        NOT NULL,
    concepto                   varchar(200)   NOT NULL,
    importe                    numeric(14,2)  NOT NULL,
    tasa                       numeric(5,2)   NOT NULL,
    importe_interes            numeric(14,2)  NOT NULL,
    total                      numeric(14,2)  NOT NULL,
    id_tipo_plazo_credito_fk   smallint       NOT NULL,
    numero_pagos               smallint,
    id_frecuencia_pago_fk      smallint,
    fecha_limite               date           NOT NULL,
    otorgado_en                timestamptz    NOT NULL,
    liquidado_en               timestamptz,
    cancelado_en               timestamptz,
    motivo_cancelacion         varchar(200),
    id_estatus_fk              smallint       NOT NULL DEFAULT 1,
    version                    integer        NOT NULL,
    creado_por                 uuid           NOT NULL,
    creado_en                  timestamptz    NOT NULL,
    actualizado_por            uuid           NOT NULL,
    actualizado_en             timestamptz    NOT NULL,
    CONSTRAINT credito_pk  PRIMARY KEY (id_credito_pk),
    CONSTRAINT credito_uq1 UNIQUE (id_negocio_fk, folio),
    CONSTRAINT credito_uq2 UNIQUE (id_negocio_fk, consecutivo),
    CONSTRAINT credito_ck1 CHECK (importe > 0 AND importe_interes >= 0),
    CONSTRAINT credito_ck2 CHECK (tasa = 0 OR tasa BETWEEN 2 AND 30),
    CONSTRAINT credito_ck3 CHECK (total = importe + importe_interes),
    CONSTRAINT credito_ck4 CHECK (
        (id_tipo_plazo_credito_fk = 1 AND numero_pagos >= 1 AND id_frecuencia_pago_fk IS NOT NULL)
        OR (id_tipo_plazo_credito_fk = 2 AND numero_pagos IS NULL AND id_frecuencia_pago_fk IS NULL)
    ),
    CONSTRAINT credito_fk1  FOREIGN KEY (id_negocio_fk)            REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT credito_fk2  FOREIGN KEY (id_sucursal_fk)           REFERENCES sis.sis_sucursal (id_sucursal_pk),
    CONSTRAINT credito_fk3  FOREIGN KEY (id_cliente_fk)            REFERENCES ope.ope_cliente (id_cliente_pk),
    CONSTRAINT credito_fk4  FOREIGN KEY (id_venta_fk)              REFERENCES ope.ope_venta (id_venta_pk),
    CONSTRAINT credito_fk5  FOREIGN KEY (id_estado_credito_fk)     REFERENCES cat.cat_estado_credito (id_estado_credito_pk),
    CONSTRAINT credito_fk6  FOREIGN KEY (id_tipo_plazo_credito_fk) REFERENCES cat.cat_tipo_plazo_credito (id_tipo_plazo_credito_pk),
    CONSTRAINT credito_fk7  FOREIGN KEY (id_frecuencia_pago_fk)    REFERENCES cat.cat_frecuencia_pago (id_frecuencia_pago_pk),
    CONSTRAINT credito_fk8  FOREIGN KEY (id_estatus_fk)            REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT credito_fk9  FOREIGN KEY (creado_por)               REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT credito_fk10 FOREIGN KEY (actualizado_por)          REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_credito', true);

-- Calendario de pagos acordado al otorgar el crédito. Con fecha límite es un
-- solo pago por el total. Si un pago está cubierto se calcula con los abonos.
CREATE TABLE ope.ope_credito_pago_programado (
    id_credito_pago_programado_pk  uuid           NOT NULL,
    id_negocio_fk                  uuid           NOT NULL,
    id_credito_fk                  uuid           NOT NULL,
    numero                         smallint       NOT NULL,
    vence_en                       date           NOT NULL,
    importe                        numeric(14,2)  NOT NULL,
    id_estatus_fk                  smallint       NOT NULL DEFAULT 1,
    version                        integer        NOT NULL,
    creado_por                     uuid           NOT NULL,
    creado_en                      timestamptz    NOT NULL,
    actualizado_por                uuid           NOT NULL,
    actualizado_en                 timestamptz    NOT NULL,
    CONSTRAINT credito_pago_programado_pk  PRIMARY KEY (id_credito_pago_programado_pk),
    CONSTRAINT credito_pago_programado_uq1 UNIQUE (id_credito_fk, numero),
    CONSTRAINT credito_pago_programado_ck1 CHECK (numero >= 1 AND importe > 0),
    CONSTRAINT credito_pago_programado_fk1 FOREIGN KEY (id_negocio_fk)   REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT credito_pago_programado_fk2 FOREIGN KEY (id_credito_fk)   REFERENCES ope.ope_credito (id_credito_pk),
    CONSTRAINT credito_pago_programado_fk3 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT credito_pago_programado_fk4 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT credito_pago_programado_fk5 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_credito_pago_programado', true);

-- Abono a un crédito. Solo se agrega: no se edita ni se inactiva.
CREATE TABLE ope.ope_credito_abono (
    id_credito_abono_pk     uuid           NOT NULL,
    id_negocio_fk           uuid           NOT NULL,
    id_sucursal_fk          uuid,
    id_credito_fk           uuid           NOT NULL,
    id_tipo_metodo_pago_fk  smallint       NOT NULL,
    consecutivo             smallint       NOT NULL,
    importe                 numeric(14,2)  NOT NULL,
    saldo_anterior          numeric(14,2)  NOT NULL,
    saldo_nuevo             numeric(14,2)  NOT NULL,
    referencia              varchar(80),
    notas                   varchar(200),
    ocurrido_en             timestamptz    NOT NULL,
    id_estatus_fk           smallint       NOT NULL DEFAULT 1,
    version                 integer        NOT NULL,
    creado_por              uuid           NOT NULL,
    creado_en               timestamptz    NOT NULL,
    actualizado_por         uuid           NOT NULL,
    actualizado_en          timestamptz    NOT NULL,
    CONSTRAINT credito_abono_pk  PRIMARY KEY (id_credito_abono_pk),
    CONSTRAINT credito_abono_uq1 UNIQUE (id_credito_fk, consecutivo),
    CONSTRAINT credito_abono_ck1 CHECK (importe > 0 AND saldo_nuevo >= 0),
    CONSTRAINT credito_abono_ck2 CHECK (saldo_nuevo = saldo_anterior - importe),
    CONSTRAINT credito_abono_ck3 CHECK (id_tipo_metodo_pago_fk <> 5),
    CONSTRAINT credito_abono_fk1 FOREIGN KEY (id_negocio_fk)          REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT credito_abono_fk2 FOREIGN KEY (id_sucursal_fk)         REFERENCES sis.sis_sucursal (id_sucursal_pk),
    CONSTRAINT credito_abono_fk3 FOREIGN KEY (id_credito_fk)          REFERENCES ope.ope_credito (id_credito_pk),
    CONSTRAINT credito_abono_fk4 FOREIGN KEY (id_tipo_metodo_pago_fk) REFERENCES cat.cat_tipo_metodo_pago (id_tipo_metodo_pago_pk),
    CONSTRAINT credito_abono_fk5 FOREIGN KEY (id_estatus_fk)          REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT credito_abono_fk6 FOREIGN KEY (creado_por)             REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT credito_abono_fk7 FOREIGN KEY (actualizado_por)        REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_credito_abono', true);
