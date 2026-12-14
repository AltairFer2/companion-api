-- Reversa de 0001: deja la base sin esquemas ni tablas del sistema.

DROP TABLE sis.sis_migracion;
ALTER TABLE cat.cat_estatus
    DROP CONSTRAINT estatus_fk1,
    DROP CONSTRAINT estatus_fk2;
DROP TABLE sis.sis_usuario;
DROP TABLE cat.cat_estatus;

DROP SCHEMA aud;
DROP SCHEMA ope;
DROP SCHEMA sis;
DROP SCHEMA cat;
