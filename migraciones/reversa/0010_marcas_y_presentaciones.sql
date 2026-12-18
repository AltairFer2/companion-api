-- Reversa de 0010: quita las marcas y las sugerencias de presentación.
-- Los productos pierden su marca; el resto de sus datos se queda.

DROP TABLE cat.cat_presentacion_sugerida;
ALTER TABLE cat.cat_categoria_sugerida DROP COLUMN palabras_clave;
DROP TABLE cat.cat_marca_sugerida;
ALTER TABLE ope.ope_producto DROP CONSTRAINT producto_fk8, DROP COLUMN id_marca_fk;
DROP TABLE ope.ope_marca;
