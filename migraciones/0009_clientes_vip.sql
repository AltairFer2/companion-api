-- 0009: clientes VIP. El negocio decide, viendo lo que el cliente le compra,
-- si lo hace VIP y qué descuento le da: 0 sin descuento, o de 5 % a 50 %.
-- El descuento se aplica solo a las partidas de sus ventas que no traen uno.

ALTER TABLE ope.ope_cliente
    ADD COLUMN es_vip                boolean       NOT NULL DEFAULT false,
    ADD COLUMN porcentaje_descuento  numeric(5,2)  NOT NULL DEFAULT 0,
    ADD CONSTRAINT cliente_ck3 CHECK (porcentaje_descuento = 0 OR porcentaje_descuento BETWEEN 5 AND 50),
    -- Sin VIP no hay descuento: así nunca queda uno olvidado al quitarle el VIP.
    ADD CONSTRAINT cliente_ck4 CHECK (es_vip OR porcentaje_descuento = 0);
