-- Reversa de 0005: quita las tablas de clientes y de venta.

DROP TABLE ope.ope_venta_pago;
DROP TABLE ope.ope_venta_partida_impuesto;
DROP TABLE ope.ope_venta_partida;
DROP TABLE ope.ope_venta;
DROP TABLE ope.ope_metodo_pago;
DROP TABLE ope.ope_cliente;

DROP TABLE cat.cat_estado_venta;
DROP TABLE cat.cat_tipo_metodo_pago;
