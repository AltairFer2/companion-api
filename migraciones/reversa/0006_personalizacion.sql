-- Reversa de 0006: quita la personalización del perfil y del negocio.

ALTER TABLE sis.sis_negocio
    DROP COLUMN direccion,
    DROP COLUMN telefono,
    DROP COLUMN url_logotipo;

ALTER TABLE sis.sis_usuario
    DROP CONSTRAINT usuario_fk5,
    DROP COLUMN id_tema_fk,
    DROP COLUMN icono_perfil,
    DROP COLUMN url_portada,
    DROP COLUMN url_foto;

DROP TABLE sis.sis_archivo;

DROP TABLE cat.cat_tipo_archivo;
DROP TABLE cat.cat_tema;
