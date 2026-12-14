-- Reversa de 0003: quita las tablas y funciones de acceso.

DROP FUNCTION aud.registrar_acceso(smallint, uuid, jsonb);
DROP FUNCTION sis.invitaciones_por_correo(bytea);
DROP FUNCTION sis.negocio_de_dispositivo(uuid);
DROP FUNCTION sis.sesion_por_token(char);

DROP TABLE sis.sis_pin_usuario;
DROP TABLE sis.sis_sesion;

ALTER TABLE aud.aud_bitacora DROP CONSTRAINT bitacora_fk2;
ALTER TABLE sis.sis_llave_idempotencia DROP CONSTRAINT llave_idempotencia_fk3;

DROP TABLE sis.sis_dispositivo;
DROP TABLE sis.sis_invitacion;
DROP TABLE sis.sis_identidad;
DROP TABLE sis.sis_usuario_sucursal;
DROP TABLE sis.sis_usuario_negocio;
DROP TABLE sis.sis_rol_permiso;
DROP TABLE sis.sis_rol;

DROP TABLE cat.cat_proveedor_identidad;
DROP TABLE cat.cat_metodo_autenticacion;
DROP TABLE cat.cat_plataforma;
