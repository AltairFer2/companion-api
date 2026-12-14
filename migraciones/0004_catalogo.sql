-- 0004: catálogo. Categorías, impuestos, productos, sus impuestos y variantes.

CALL sis.crear_catalogo('tipo_producto');
CALL sis.crear_catalogo('unidad_medida', 'abreviatura varchar(10) NOT NULL, permite_decimales boolean NOT NULL,');
CALL sis.crear_catalogo('tipo_impuesto');

INSERT INTO cat.cat_tipo_producto (id_tipo_producto_pk, clave, nombre) VALUES
    (1, 'simple', 'Simple'),
    (2, 'con_variantes', 'Con variantes'),
    (3, 'servicio', 'Servicio'),
    (4, 'receta', 'Receta');

INSERT INTO cat.cat_unidad_medida (id_unidad_medida_pk, clave, nombre, abreviatura, permite_decimales) VALUES
    (1, 'pieza', 'Pieza', 'pza', false),
    (2, 'kilogramo', 'Kilogramo', 'kg', true),
    (3, 'gramo', 'Gramo', 'g', true),
    (4, 'litro', 'Litro', 'l', true),
    (5, 'metro', 'Metro', 'm', true),
    (6, 'caja', 'Caja', 'caja', false),
    (7, 'paquete', 'Paquete', 'paq', false),
    (8, 'servicio', 'Servicio', 'serv', false);

INSERT INTO cat.cat_tipo_impuesto (id_tipo_impuesto_pk, clave, nombre) VALUES
    (1, 'iva', 'IVA'),
    (2, 'ieps', 'IEPS');

-- Categoría de productos. Puede tener subcategorías.
CREATE TABLE ope.ope_categoria (
    id_categoria_pk        uuid          NOT NULL,
    id_negocio_fk          uuid          NOT NULL,
    id_categoria_padre_fk  uuid,
    nombre                 varchar(100)  NOT NULL,
    orden                  integer       NOT NULL DEFAULT 0,
    id_estatus_fk          smallint      NOT NULL DEFAULT 1,
    version                integer       NOT NULL,
    creado_por             uuid          NOT NULL,
    creado_en              timestamptz   NOT NULL,
    actualizado_por        uuid          NOT NULL,
    actualizado_en         timestamptz   NOT NULL,
    CONSTRAINT categoria_pk  PRIMARY KEY (id_categoria_pk),
    CONSTRAINT categoria_uq1 UNIQUE NULLS NOT DISTINCT (id_negocio_fk, id_categoria_padre_fk, nombre),
    CONSTRAINT categoria_ck1 CHECK (id_categoria_padre_fk <> id_categoria_pk),
    CONSTRAINT categoria_fk1 FOREIGN KEY (id_negocio_fk)         REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT categoria_fk2 FOREIGN KEY (id_categoria_padre_fk) REFERENCES ope.ope_categoria (id_categoria_pk),
    CONSTRAINT categoria_fk3 FOREIGN KEY (id_estatus_fk)         REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT categoria_fk4 FOREIGN KEY (creado_por)            REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT categoria_fk5 FOREIGN KEY (actualizado_por)       REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_categoria', true);

-- Impuesto del negocio, por ejemplo "IVA 16 %". La tasa va en porcentaje.
CREATE TABLE ope.ope_impuesto (
    id_impuesto_pk       uuid          NOT NULL,
    id_negocio_fk        uuid          NOT NULL,
    id_tipo_impuesto_fk  smallint      NOT NULL,
    nombre               varchar(60)   NOT NULL,
    tasa                 numeric(7,4)  NOT NULL,
    es_predeterminado    boolean       NOT NULL DEFAULT false,
    id_estatus_fk        smallint      NOT NULL DEFAULT 1,
    version              integer       NOT NULL,
    creado_por           uuid          NOT NULL,
    creado_en            timestamptz   NOT NULL,
    actualizado_por      uuid          NOT NULL,
    actualizado_en       timestamptz   NOT NULL,
    CONSTRAINT impuesto_pk  PRIMARY KEY (id_impuesto_pk),
    CONSTRAINT impuesto_uq1 UNIQUE (id_negocio_fk, nombre),
    CONSTRAINT impuesto_ck1 CHECK (tasa >= 0 AND tasa <= 100),
    CONSTRAINT impuesto_fk1 FOREIGN KEY (id_negocio_fk)       REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT impuesto_fk2 FOREIGN KEY (id_tipo_impuesto_fk) REFERENCES cat.cat_tipo_impuesto (id_tipo_impuesto_pk),
    CONSTRAINT impuesto_fk3 FOREIGN KEY (id_estatus_fk)       REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT impuesto_fk4 FOREIGN KEY (creado_por)          REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT impuesto_fk5 FOREIGN KEY (actualizado_por)     REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_impuesto', true);

-- Lo que el negocio ofrece. Lo que se vende y se cuenta es su variante.
CREATE TABLE ope.ope_producto (
    id_producto_pk       uuid          NOT NULL,
    id_negocio_fk        uuid          NOT NULL,
    id_categoria_fk      uuid,
    id_tipo_producto_fk  smallint      NOT NULL,
    id_unidad_medida_fk  smallint      NOT NULL,
    nombre               varchar(150)  NOT NULL,
    descripcion          text,
    controla_inventario  boolean       NOT NULL DEFAULT true,
    url_imagen           varchar(500),
    id_estatus_fk        smallint      NOT NULL DEFAULT 1,
    version              integer       NOT NULL,
    creado_por           uuid          NOT NULL,
    creado_en            timestamptz   NOT NULL,
    actualizado_por      uuid          NOT NULL,
    actualizado_en       timestamptz   NOT NULL,
    CONSTRAINT producto_pk  PRIMARY KEY (id_producto_pk),
    CONSTRAINT producto_fk1 FOREIGN KEY (id_negocio_fk)       REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT producto_fk2 FOREIGN KEY (id_categoria_fk)     REFERENCES ope.ope_categoria (id_categoria_pk),
    CONSTRAINT producto_fk3 FOREIGN KEY (id_tipo_producto_fk) REFERENCES cat.cat_tipo_producto (id_tipo_producto_pk),
    CONSTRAINT producto_fk4 FOREIGN KEY (id_unidad_medida_fk) REFERENCES cat.cat_unidad_medida (id_unidad_medida_pk),
    CONSTRAINT producto_fk5 FOREIGN KEY (id_estatus_fk)       REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT producto_fk6 FOREIGN KEY (creado_por)          REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT producto_fk7 FOREIGN KEY (actualizado_por)     REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_producto', true);

-- Impuestos que gravan un producto. Quitar uno inactiva la fila.
CREATE TABLE ope.ope_producto_impuesto (
    id_producto_impuesto_pk  uuid         NOT NULL,
    id_negocio_fk            uuid         NOT NULL,
    id_producto_fk           uuid         NOT NULL,
    id_impuesto_fk           uuid         NOT NULL,
    id_estatus_fk            smallint     NOT NULL DEFAULT 1,
    version                  integer      NOT NULL,
    creado_por               uuid         NOT NULL,
    creado_en                timestamptz  NOT NULL,
    actualizado_por          uuid         NOT NULL,
    actualizado_en           timestamptz  NOT NULL,
    CONSTRAINT producto_impuesto_pk  PRIMARY KEY (id_producto_impuesto_pk),
    CONSTRAINT producto_impuesto_uq1 UNIQUE (id_producto_fk, id_impuesto_fk),
    CONSTRAINT producto_impuesto_fk1 FOREIGN KEY (id_negocio_fk)   REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT producto_impuesto_fk2 FOREIGN KEY (id_producto_fk)  REFERENCES ope.ope_producto (id_producto_pk),
    CONSTRAINT producto_impuesto_fk3 FOREIGN KEY (id_impuesto_fk)  REFERENCES ope.ope_impuesto (id_impuesto_pk),
    CONSTRAINT producto_impuesto_fk4 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT producto_impuesto_fk5 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT producto_impuesto_fk6 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_producto_impuesto', true);

-- Lo que se vende y se cuenta. Un producto simple tiene una sola variante sin nombre.
CREATE TABLE ope.ope_variante (
    id_variante_pk   uuid           NOT NULL,
    id_negocio_fk    uuid           NOT NULL,
    id_producto_fk   uuid           NOT NULL,
    nombre           varchar(100),
    sku              varchar(40)    NOT NULL,
    precio           numeric(14,2)  NOT NULL,
    costo            numeric(14,4)  NOT NULL DEFAULT 0,
    id_estatus_fk    smallint       NOT NULL DEFAULT 1,
    version          integer        NOT NULL,
    creado_por       uuid           NOT NULL,
    creado_en        timestamptz    NOT NULL,
    actualizado_por  uuid           NOT NULL,
    actualizado_en   timestamptz    NOT NULL,
    CONSTRAINT variante_pk  PRIMARY KEY (id_variante_pk),
    CONSTRAINT variante_uq1 UNIQUE (id_negocio_fk, sku),
    CONSTRAINT variante_ck1 CHECK (precio >= 0),
    CONSTRAINT variante_ck2 CHECK (costo >= 0),
    CONSTRAINT variante_fk1 FOREIGN KEY (id_negocio_fk)   REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT variante_fk2 FOREIGN KEY (id_producto_fk)  REFERENCES ope.ope_producto (id_producto_pk),
    CONSTRAINT variante_fk3 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT variante_fk4 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT variante_fk5 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_variante', true);
