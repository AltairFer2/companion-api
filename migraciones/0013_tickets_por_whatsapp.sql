-- 0013: tickets por WhatsApp. Cada venta con cliente deja un envío con su
-- resultado. El envío baja a los dispositivos para mostrar si el ticket salió;
-- el teléfono y el texto que se mandó van en una tabla aparte que nunca baja.
-- La cuenta de WhatsApp del negocio llega después, con su vinculación.

CALL sis.crear_catalogo('estado_envio');
CALL sis.crear_catalogo('motivo_omision');

INSERT INTO cat.cat_estado_envio (id_estado_envio_pk, clave, nombre) VALUES
    (1, 'pendiente', 'Pendiente'),
    (2, 'enviado', 'Enviado'),
    (3, 'fallido', 'Fallido'),
    (4, 'omitido', 'Omitido');

INSERT INTO cat.cat_motivo_omision (id_motivo_omision_pk, clave, nombre) VALUES
    (1, 'sin_telefono', 'El cliente no tiene teléfono'),
    (2, 'sin_consentimiento', 'El cliente no aceptó recibir tickets'),
    (3, 'venta_cancelada', 'La venta está cancelada'),
    (4, 'venta_tardia', 'Pasaron más de 24 horas desde el cobro'),
    (5, 'limite_diario', 'Se alcanzó el límite diario de tickets');

-- Plantilla del ticket. version_plantilla sube cada vez que cambia su texto:
-- version ya es la columna común de concurrencia.
CREATE TABLE ope.ope_plantilla_ticket (
    id_plantilla_ticket_pk  uuid           NOT NULL,
    id_negocio_fk           uuid           NOT NULL,
    nombre                  varchar(80)    NOT NULL,
    encabezado              varchar(500),
    cuerpo                  varchar(2000)  NOT NULL,
    pie                     varchar(500),
    version_plantilla       integer        NOT NULL DEFAULT 1,
    es_predeterminada       boolean        NOT NULL DEFAULT false,
    id_estatus_fk           smallint       NOT NULL DEFAULT 1,
    version                 integer        NOT NULL,
    creado_por              uuid           NOT NULL,
    creado_en               timestamptz    NOT NULL,
    actualizado_por         uuid           NOT NULL,
    actualizado_en          timestamptz    NOT NULL,
    CONSTRAINT plantilla_ticket_pk  PRIMARY KEY (id_plantilla_ticket_pk),
    CONSTRAINT plantilla_ticket_uq1 UNIQUE (id_negocio_fk, nombre),
    CONSTRAINT plantilla_ticket_ck1 CHECK (version_plantilla >= 1),
    CONSTRAINT plantilla_ticket_fk1 FOREIGN KEY (id_negocio_fk)   REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT plantilla_ticket_fk2 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT plantilla_ticket_fk3 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT plantilla_ticket_fk4 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_plantilla_ticket');

-- Un envío. La llave de idempotencia deja un solo envío automático por venta,
-- aunque la plantilla cambie; cada reenvío manual lleva la suya. La plantilla y
-- su versión se conocen hasta que se arma el texto, en el primer intento.
-- proximo_intento_en aparta el envío mientras sale y dice cuándo reintentar.
CREATE TABLE ope.ope_envio_ticket (
    id_envio_ticket_pk      uuid          NOT NULL,
    id_negocio_fk           uuid          NOT NULL,
    id_sucursal_fk          uuid          NOT NULL,
    id_venta_fk             uuid          NOT NULL,
    id_plantilla_ticket_fk  uuid,
    version_plantilla       integer,
    id_estado_envio_fk      smallint      NOT NULL DEFAULT 1,
    id_motivo_omision_fk    smallint,
    es_manual               boolean       NOT NULL DEFAULT false,
    es_simulado             boolean       NOT NULL DEFAULT false,
    intentos                integer       NOT NULL DEFAULT 0,
    ultimo_intento_en       timestamptz,
    proximo_intento_en      timestamptz,
    enviado_en              timestamptz,
    id_externo              varchar(120),
    ultimo_error            varchar(120),
    llave_idempotencia      varchar(100)  NOT NULL,
    id_estatus_fk           smallint      NOT NULL DEFAULT 1,
    version                 integer       NOT NULL,
    creado_por              uuid          NOT NULL,
    creado_en               timestamptz   NOT NULL,
    actualizado_por         uuid          NOT NULL,
    actualizado_en          timestamptz   NOT NULL,
    CONSTRAINT envio_ticket_pk  PRIMARY KEY (id_envio_ticket_pk),
    CONSTRAINT envio_ticket_uq1 UNIQUE (id_negocio_fk, llave_idempotencia),
    CONSTRAINT envio_ticket_ck1 CHECK (intentos >= 0),
    CONSTRAINT envio_ticket_ck2 CHECK ((id_estado_envio_fk = 4) = (id_motivo_omision_fk IS NOT NULL)),
    CONSTRAINT envio_ticket_ck3 CHECK ((id_estado_envio_fk = 2) = (enviado_en IS NOT NULL)),
    CONSTRAINT envio_ticket_ck4 CHECK ((id_plantilla_ticket_fk IS NULL) = (version_plantilla IS NULL)),
    CONSTRAINT envio_ticket_fk1 FOREIGN KEY (id_negocio_fk)          REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT envio_ticket_fk2 FOREIGN KEY (id_sucursal_fk)         REFERENCES sis.sis_sucursal (id_sucursal_pk),
    CONSTRAINT envio_ticket_fk3 FOREIGN KEY (id_venta_fk)            REFERENCES ope.ope_venta (id_venta_pk),
    CONSTRAINT envio_ticket_fk4 FOREIGN KEY (id_plantilla_ticket_fk) REFERENCES ope.ope_plantilla_ticket (id_plantilla_ticket_pk),
    CONSTRAINT envio_ticket_fk5 FOREIGN KEY (id_estado_envio_fk)     REFERENCES cat.cat_estado_envio (id_estado_envio_pk),
    CONSTRAINT envio_ticket_fk6 FOREIGN KEY (id_motivo_omision_fk)   REFERENCES cat.cat_motivo_omision (id_motivo_omision_pk),
    CONSTRAINT envio_ticket_fk7 FOREIGN KEY (id_estatus_fk)          REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT envio_ticket_fk8 FOREIGN KEY (creado_por)             REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT envio_ticket_fk9 FOREIGN KEY (actualizado_por)        REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_envio_ticket', true);

-- A quién se mandó y qué decía. Un registro por envío. Nunca baja.
CREATE TABLE ope.ope_envio_ticket_contenido (
    id_envio_ticket_contenido_pk  uuid          NOT NULL,
    id_negocio_fk                 uuid          NOT NULL,
    id_envio_ticket_fk            uuid          NOT NULL,
    telefono_destino_cifrado      bytea         NOT NULL,
    texto                         text          NOT NULL,
    id_llave_cifrado_fk           uuid          NOT NULL,
    id_estatus_fk                 smallint      NOT NULL DEFAULT 1,
    version                       integer       NOT NULL,
    creado_por                    uuid          NOT NULL,
    creado_en                     timestamptz   NOT NULL,
    actualizado_por               uuid          NOT NULL,
    actualizado_en                timestamptz   NOT NULL,
    CONSTRAINT envio_ticket_contenido_pk  PRIMARY KEY (id_envio_ticket_contenido_pk),
    CONSTRAINT envio_ticket_contenido_uq1 UNIQUE (id_envio_ticket_fk),
    CONSTRAINT envio_ticket_contenido_fk1 FOREIGN KEY (id_negocio_fk)       REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT envio_ticket_contenido_fk2 FOREIGN KEY (id_envio_ticket_fk)  REFERENCES ope.ope_envio_ticket (id_envio_ticket_pk),
    CONSTRAINT envio_ticket_contenido_fk3 FOREIGN KEY (id_llave_cifrado_fk) REFERENCES sis.sis_llave_cifrado (id_llave_cifrado_pk),
    CONSTRAINT envio_ticket_contenido_fk4 FOREIGN KEY (id_estatus_fk)       REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT envio_ticket_contenido_fk5 FOREIGN KEY (creado_por)          REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT envio_ticket_contenido_fk6 FOREIGN KEY (actualizado_por)     REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_envio_ticket_contenido');
