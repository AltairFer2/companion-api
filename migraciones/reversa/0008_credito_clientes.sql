-- Reversa de 0008: quita el crédito a clientes.

DROP TABLE ope.ope_credito_abono;
DROP TABLE ope.ope_credito_pago_programado;
DROP TABLE ope.ope_credito;

ALTER TABLE ope.ope_cliente
    DROP CONSTRAINT cliente_ck2,
    DROP COLUMN tasa_credito,
    DROP COLUMN credito_activo;

DELETE FROM sis.sis_rol_permiso
 WHERE id_permiso_fk IN (SELECT id_permiso_pk FROM sis.sis_permiso WHERE id_accion_fk = 11);
DELETE FROM sis.sis_permiso WHERE id_accion_fk = 11;
DELETE FROM cat.cat_accion WHERE id_accion_pk = 11;
DELETE FROM cat.cat_tipo_evento WHERE id_tipo_evento_pk IN (2, 3, 4);
DELETE FROM cat.cat_tipo_metodo_pago WHERE id_tipo_metodo_pago_pk = 5;

DROP TABLE cat.cat_frecuencia_pago;
DROP TABLE cat.cat_tipo_plazo_credito;
DROP TABLE cat.cat_estado_credito;
