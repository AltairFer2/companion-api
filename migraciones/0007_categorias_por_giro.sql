-- 0007: categorías sugeridas por giro. Un negocio nuevo recibe las de su giro
-- como categorías propias; después puede agregar las suyas.

CALL sis.crear_catalogo('categoria_sugerida', 'id_tipo_negocio_fk smallint NOT NULL, orden smallint NOT NULL,');

ALTER TABLE cat.cat_categoria_sugerida
    ADD CONSTRAINT categoria_sugerida_fk4 FOREIGN KEY (id_tipo_negocio_fk)
        REFERENCES cat.cat_tipo_negocio (id_tipo_negocio_pk);

INSERT INTO cat.cat_categoria_sugerida (id_categoria_sugerida_pk, clave, nombre, id_tipo_negocio_fk, orden) VALUES
    -- Papelería
    (101, 'papeleria.cuadernos', 'Cuadernos y libretas', 1, 1),
    (102, 'papeleria.escritura', 'Escritura: plumas, lápices y marcadores', 1, 2),
    (103, 'papeleria.papel', 'Papel, cartulinas y hojas', 1, 3),
    (104, 'papeleria.escolar', 'Material escolar', 1, 4),
    (105, 'papeleria.arte', 'Arte y manualidades', 1, 5),
    (106, 'papeleria.oficina', 'Oficina y archivo', 1, 6),
    (107, 'papeleria.adhesivos', 'Pegamentos y cintas', 1, 7),
    (108, 'papeleria.mochilas', 'Mochilas, estuches y loncheras', 1, 8),
    (109, 'papeleria.tecnologia', 'Tecnología y accesorios', 1, 9),
    (110, 'papeleria.servicios', 'Copias, impresiones y servicios', 1, 10),
    (111, 'papeleria.regalos', 'Regalos y envolturas', 1, 11),
    (112, 'papeleria.didacticos', 'Didácticos y juegos', 1, 12),
    -- Ferretería
    (201, 'ferreteria.herramienta_manual', 'Herramienta manual', 2, 1),
    (202, 'ferreteria.herramienta_electrica', 'Herramienta eléctrica', 2, 2),
    (203, 'ferreteria.tornilleria', 'Tornillería y fijación', 2, 3),
    (204, 'ferreteria.plomeria', 'Plomería', 2, 4),
    (205, 'ferreteria.electricidad', 'Material eléctrico', 2, 5),
    (206, 'ferreteria.pintura', 'Pinturas y accesorios', 2, 6),
    (207, 'ferreteria.cerrajeria', 'Cerrajería y herrajes', 2, 7),
    (208, 'ferreteria.construccion', 'Construcción y materiales', 2, 8),
    (209, 'ferreteria.adhesivos', 'Adhesivos y selladores', 2, 9),
    (210, 'ferreteria.jardineria', 'Jardinería', 2, 10),
    (211, 'ferreteria.seguridad', 'Seguridad industrial', 2, 11),
    (212, 'ferreteria.limpieza', 'Limpieza', 2, 12),
    -- Abarrotes
    (301, 'abarrotes.basicos', 'Básicos: arroz, frijol, pastas y harinas', 3, 1),
    (302, 'abarrotes.enlatados', 'Enlatados y conservas', 3, 2),
    (303, 'abarrotes.aceites', 'Aceites, salsas y condimentos', 3, 3),
    (304, 'abarrotes.bebidas', 'Bebidas', 3, 4),
    (305, 'abarrotes.lacteos', 'Lácteos y huevo', 3, 5),
    (306, 'abarrotes.salchichoneria', 'Salchichonería', 3, 6),
    (307, 'abarrotes.panaderia', 'Pan y galletas', 3, 7),
    (308, 'abarrotes.cereales', 'Cereales y desayuno', 3, 8),
    (309, 'abarrotes.botanas', 'Botanas y dulces', 3, 9),
    (310, 'abarrotes.frutas_verduras', 'Frutas y verduras', 3, 10),
    (311, 'abarrotes.limpieza', 'Limpieza del hogar', 3, 11),
    (312, 'abarrotes.higiene', 'Higiene y cuidado personal', 3, 12),
    (313, 'abarrotes.desechables', 'Desechables', 3, 13),
    -- Restaurante
    (401, 'restaurante.desayunos', 'Desayunos', 4, 1),
    (402, 'restaurante.entradas', 'Entradas', 4, 2),
    (403, 'restaurante.sopas_ensaladas', 'Sopas y ensaladas', 4, 3),
    (404, 'restaurante.platos_fuertes', 'Platos fuertes', 4, 4),
    (405, 'restaurante.antojitos', 'Antojitos', 4, 5),
    (406, 'restaurante.postres', 'Postres', 4, 6),
    (407, 'restaurante.bebidas', 'Bebidas', 4, 7),
    (408, 'restaurante.bebidas_alcohol', 'Bebidas con alcohol', 4, 8),
    (409, 'restaurante.paquetes', 'Paquetes y promociones', 4, 9),
    (410, 'restaurante.extras', 'Extras y complementos', 4, 10),
    -- Otro giro
    (501, 'otro.productos', 'Productos', 5, 1),
    (502, 'otro.servicios', 'Servicios', 5, 2);
