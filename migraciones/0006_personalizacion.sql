-- 0006: personalización. Tema e imagen de perfil de cada persona, datos y
-- logotipo del negocio, y el registro de las imágenes que sube un negocio.

CALL sis.crear_catalogo('tema');
CALL sis.crear_catalogo('tipo_archivo', 'extension varchar(5) NOT NULL, tipo_contenido varchar(40) NOT NULL,');

INSERT INTO cat.cat_tema (id_tema_pk, clave, nombre) VALUES
    (1, 'oscuro', 'Oscuro'),
    (2, 'claro', 'Claro');

-- Solo imágenes de mapa de bits. Un SVG puede llevar código y no se acepta.
INSERT INTO cat.cat_tipo_archivo (id_tipo_archivo_pk, clave, nombre, extension, tipo_contenido) VALUES
    (1, 'png', 'PNG', 'png', 'image/png'),
    (2, 'jpeg', 'JPEG', 'jpg', 'image/jpeg'),
    (3, 'webp', 'WebP', 'webp', 'image/webp');

-- Imagen que subió un negocio: de un producto, un logotipo, una foto o una
-- portada. El contenido vive en disco, en <negocio>/<archivo>.<extension>.
CREATE TABLE sis.sis_archivo (
    id_archivo_pk       uuid          NOT NULL,
    id_negocio_fk       uuid          NOT NULL,
    id_tipo_archivo_fk  smallint      NOT NULL,
    nombre_original     varchar(255)  NOT NULL,
    peso_bytes          integer       NOT NULL,
    id_estatus_fk       smallint      NOT NULL DEFAULT 1,
    version             integer       NOT NULL,
    creado_por          uuid          NOT NULL,
    creado_en           timestamptz   NOT NULL,
    actualizado_por     uuid          NOT NULL,
    actualizado_en      timestamptz   NOT NULL,
    CONSTRAINT archivo_pk  PRIMARY KEY (id_archivo_pk),
    CONSTRAINT archivo_ck1 CHECK (peso_bytes > 0),
    CONSTRAINT archivo_fk1 FOREIGN KEY (id_negocio_fk)      REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT archivo_fk2 FOREIGN KEY (id_tipo_archivo_fk) REFERENCES cat.cat_tipo_archivo (id_tipo_archivo_pk),
    CONSTRAINT archivo_fk3 FOREIGN KEY (id_estatus_fk)      REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT archivo_fk4 FOREIGN KEY (creado_por)         REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT archivo_fk5 FOREIGN KEY (actualizado_por)    REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('sis', 'sis_archivo', true);

-- Perfil de la persona: foto o icono, portada y tema. El tema inicial es el oscuro.
ALTER TABLE sis.sis_usuario
    ADD COLUMN url_foto      varchar(500),
    ADD COLUMN url_portada   varchar(500),
    ADD COLUMN icono_perfil  varchar(40),
    ADD COLUMN id_tema_fk    smallint NOT NULL DEFAULT 1,
    ADD CONSTRAINT usuario_fk5 FOREIGN KEY (id_tema_fk) REFERENCES cat.cat_tema (id_tema_pk);
GRANT SELECT (url_foto, url_portada, icono_perfil, id_tema_fk) ON sis.sis_usuario TO companion_lectura;

-- Datos del negocio que salen en la app y en el ticket.
ALTER TABLE sis.sis_negocio
    ADD COLUMN url_logotipo  varchar(500),
    ADD COLUMN telefono      varchar(16),
    ADD COLUMN direccion     text;
GRANT SELECT (url_logotipo, telefono, direccion) ON sis.sis_negocio TO companion_lectura;
