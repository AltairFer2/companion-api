-- 0001: los cuatro esquemas, el acceso de cada usuario a ellos y las tres
-- primeras tablas: cat_estatus, sis_usuario (con el usuario de sistema) y
-- sis_migracion.
--
-- La aplica el usuario supervisor. Los usuarios companion_escritura y
-- companion_lectura los crea antes el comando `dbsetup`, con contraseñas
-- tomadas de variables de entorno.

CREATE SCHEMA cat;
CREATE SCHEMA sis;
CREATE SCHEMA ope;
CREATE SCHEMA aud;

COMMENT ON SCHEMA cat IS 'Catálogos de valores fijos, iguales para todos los negocios';
COMMENT ON SCHEMA sis IS 'Propiedades del sistema: negocios, usuarios, permisos, configuración y llaves de cifrado';
COMMENT ON SCHEMA ope IS 'Operación de cada negocio';
COMMENT ON SCHEMA aud IS 'Bitácora de auditoría';

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA cat, sis, ope, aud TO companion_escritura, companion_lectura;

-- ---------------------------------------------------------------------------
-- cat_estatus: activo o inactivo. Sustituye al borrado en toda la base.
-- No lleva id_estatus_fk porque no puede apuntarse a sí misma.
-- ---------------------------------------------------------------------------
CREATE TABLE cat.cat_estatus (
    id_estatus_pk    smallint     NOT NULL,
    clave            varchar(30)  NOT NULL,
    nombre           varchar(60)  NOT NULL,
    version          integer      NOT NULL,
    creado_por       uuid         NOT NULL,
    creado_en        timestamptz  NOT NULL,
    actualizado_por  uuid         NOT NULL,
    actualizado_en   timestamptz  NOT NULL,
    CONSTRAINT estatus_pk  PRIMARY KEY (id_estatus_pk),
    CONSTRAINT estatus_uq1 UNIQUE (clave)
);

-- ---------------------------------------------------------------------------
-- sis_usuario: una persona. Tabla global. Incluye al usuario de sistema, a
-- cuyo nombre queda lo que hace un proceso automático.
-- La llave foránea de id_llave_cifrado_fk se agrega cuando exista
-- sis_llave_cifrado.
-- ---------------------------------------------------------------------------
CREATE TABLE sis.sis_usuario (
    id_usuario_pk        uuid          NOT NULL,
    nombre               varchar(150)  NOT NULL,
    correo_cifrado       bytea,
    correo_huella        bytea,
    id_llave_cifrado_fk  uuid,
    id_estatus_fk        smallint      NOT NULL,
    version              integer       NOT NULL,
    creado_por           uuid          NOT NULL,
    creado_en            timestamptz   NOT NULL,
    actualizado_por      uuid          NOT NULL,
    actualizado_en       timestamptz   NOT NULL,
    CONSTRAINT usuario_pk  PRIMARY KEY (id_usuario_pk),
    CONSTRAINT usuario_uq1 UNIQUE (correo_huella),
    CONSTRAINT usuario_fk2 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT usuario_fk3 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT usuario_fk4 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);

INSERT INTO cat.cat_estatus
    (id_estatus_pk, clave, nombre, version, creado_por, creado_en, actualizado_por, actualizado_en)
VALUES
    (1, 'activo',   'Activo',   1, '00000000-0000-7000-8000-000000000001', now(), '00000000-0000-7000-8000-000000000001', now()),
    (2, 'inactivo', 'Inactivo', 1, '00000000-0000-7000-8000-000000000001', now(), '00000000-0000-7000-8000-000000000001', now());

INSERT INTO sis.sis_usuario
    (id_usuario_pk, nombre, id_estatus_fk, version, creado_por, creado_en, actualizado_por, actualizado_en)
VALUES
    ('00000000-0000-7000-8000-000000000001', 'Sistema', 1, 1,
     '00000000-0000-7000-8000-000000000001', now(), '00000000-0000-7000-8000-000000000001', now());

ALTER TABLE cat.cat_estatus
    ADD CONSTRAINT estatus_fk1 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    ADD CONSTRAINT estatus_fk2 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk);

-- ---------------------------------------------------------------------------
-- sis_migracion: qué archivos de esta carpeta se aplicaron. Inactiva
-- significa revertida.
-- ---------------------------------------------------------------------------
CREATE TABLE sis.sis_migracion (
    id_migracion_pk  uuid          NOT NULL,
    numero           integer       NOT NULL,
    nombre           varchar(150)  NOT NULL,
    hash_contenido   char(64)      NOT NULL,
    aplicada_en      timestamptz   NOT NULL,
    id_estatus_fk    smallint      NOT NULL,
    version          integer       NOT NULL,
    creado_por       uuid          NOT NULL,
    creado_en        timestamptz   NOT NULL,
    actualizado_por  uuid          NOT NULL,
    actualizado_en   timestamptz   NOT NULL,
    CONSTRAINT migracion_pk  PRIMARY KEY (id_migracion_pk),
    CONSTRAINT migracion_uq1 UNIQUE (numero),
    CONSTRAINT migracion_fk1 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT migracion_fk2 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT migracion_fk3 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);

-- ---------------------------------------------------------------------------
-- Permisos. La conexión de la API nunca recibe DELETE ni TRUNCATE.
-- La de solo lectura no ve correos cifrados ni sus huellas.
-- ---------------------------------------------------------------------------
GRANT SELECT ON cat.cat_estatus TO companion_escritura, companion_lectura;
GRANT SELECT, INSERT, UPDATE ON sis.sis_usuario TO companion_escritura;
GRANT SELECT (id_usuario_pk, nombre, id_estatus_fk, version, creado_en, actualizado_en)
    ON sis.sis_usuario TO companion_lectura;
GRANT SELECT ON sis.sis_migracion TO companion_escritura;
