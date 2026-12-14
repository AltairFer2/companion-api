-- Reversa de 0002: quita la capa común y deja la base como la dejó 0001.

DROP TRIGGER migracion_bitacora ON sis.sis_migracion;
DROP TRIGGER migracion_auditoria ON sis.sis_migracion;
DROP TRIGGER usuario_bitacora ON sis.sis_usuario;
DROP TRIGGER usuario_auditoria ON sis.sis_usuario;
DROP TRIGGER estatus_bitacora ON cat.cat_estatus;
DROP TRIGGER estatus_auditoria ON cat.cat_estatus;

ALTER TABLE sis.sis_usuario DROP CONSTRAINT usuario_fk1;

DROP TABLE aud.aud_bitacora;
DROP TABLE sis.sis_llave_idempotencia;
DROP TABLE sis.sis_evento_pendiente;
DROP TABLE sis.sis_rotacion_llave;
DROP TABLE sis.sis_llave_cifrado;
DROP TABLE sis.sis_permiso;
DROP TABLE sis.sis_propiedad_negocio;
DROP TABLE sis.sis_propiedad;
DROP TABLE sis.sis_sucursal;
DROP TABLE sis.sis_negocio;

DROP TABLE cat.cat_estado_evento;
DROP TABLE cat.cat_resultado_operacion;
DROP TABLE cat.cat_tipo_evento;
DROP TABLE cat.cat_tipo_dato;
DROP TABLE cat.cat_estado_rotacion;
DROP TABLE cat.cat_accion;
DROP TABLE cat.cat_modulo;
DROP TABLE cat.cat_zona_horaria;
DROP TABLE cat.cat_moneda;
DROP TABLE cat.cat_tipo_negocio;
DROP TABLE cat.cat_momento_bitacora;
DROP TABLE cat.cat_origen_operacion;
DROP TABLE cat.cat_operacion_bitacora;

DROP PROCEDURE sis.crear_catalogo(text, text);
DROP PROCEDURE sis.preparar_tabla(text, text, boolean);
DROP FUNCTION aud.registrar_bitacora();
DROP FUNCTION aud.sin_secretos(jsonb);
DROP FUNCTION sis.llenar_auditoria();
DROP FUNCTION sis.origen_actual();
DROP FUNCTION sis.usuario_actual();
DROP FUNCTION sis.negocio_actual();
