-- Reversa de 0011: quita las palabras de servicio de los giros. Los productos y
-- servicios ya guardados no cambian.

ALTER TABLE cat.cat_tipo_negocio DROP COLUMN palabras_servicio;
