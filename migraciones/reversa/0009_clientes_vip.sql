-- Reversa de 0009: quita los clientes VIP y su descuento.

ALTER TABLE ope.ope_cliente
    DROP CONSTRAINT cliente_ck4,
    DROP CONSTRAINT cliente_ck3,
    DROP COLUMN porcentaje_descuento,
    DROP COLUMN es_vip;
