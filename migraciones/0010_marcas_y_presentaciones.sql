-- 0010: marcas de producto y sugerencias para capturar un producto sin pensar.
--
-- Cada negocio tiene sus marcas, como sus categorías: recibe las sugeridas de su
-- giro y agrega las suyas. Las categorías sugeridas ganan palabras clave para
-- que la app proponga la categoría al leer el nombre del producto, y cada una
-- trae las presentaciones con que se suele vender lo que agrupa.

-- --- Marcas del negocio ------------------------------------------------------

CREATE TABLE ope.ope_marca (
    id_marca_pk      uuid          NOT NULL,
    id_negocio_fk    uuid          NOT NULL,
    nombre           varchar(80)   NOT NULL,
    id_estatus_fk    smallint      NOT NULL DEFAULT 1,
    version          integer       NOT NULL,
    creado_por       uuid          NOT NULL,
    creado_en        timestamptz   NOT NULL,
    actualizado_por  uuid          NOT NULL,
    actualizado_en   timestamptz   NOT NULL,
    CONSTRAINT marca_pk  PRIMARY KEY (id_marca_pk),
    CONSTRAINT marca_uq1 UNIQUE (id_negocio_fk, nombre),
    CONSTRAINT marca_fk1 FOREIGN KEY (id_negocio_fk)   REFERENCES sis.sis_negocio (id_negocio_pk),
    CONSTRAINT marca_fk2 FOREIGN KEY (id_estatus_fk)   REFERENCES cat.cat_estatus (id_estatus_pk),
    CONSTRAINT marca_fk3 FOREIGN KEY (creado_por)      REFERENCES sis.sis_usuario (id_usuario_pk),
    CONSTRAINT marca_fk4 FOREIGN KEY (actualizado_por) REFERENCES sis.sis_usuario (id_usuario_pk)
);
CALL sis.preparar_tabla('ope', 'ope_marca', true);

ALTER TABLE ope.ope_producto
    ADD COLUMN id_marca_fk uuid,
    ADD CONSTRAINT producto_fk8 FOREIGN KEY (id_marca_fk) REFERENCES ope.ope_marca (id_marca_pk);

-- --- Marcas sugeridas por giro -----------------------------------------------

CALL sis.crear_catalogo('marca_sugerida', 'id_tipo_negocio_fk smallint NOT NULL,');

ALTER TABLE cat.cat_marca_sugerida
    ADD CONSTRAINT marca_sugerida_fk4 FOREIGN KEY (id_tipo_negocio_fk)
        REFERENCES cat.cat_tipo_negocio (id_tipo_negocio_pk);

INSERT INTO cat.cat_marca_sugerida (id_marca_sugerida_pk, clave, nombre, id_tipo_negocio_fk) VALUES
    -- Papelería
    (101, 'papeleria.scribe', 'Scribe', 1),
    (102, 'papeleria.norma', 'Norma', 1),
    (103, 'papeleria.estrella', 'Estrella', 1),
    (104, 'papeleria.bic', 'Bic', 1),
    (105, 'papeleria.paper_mate', 'Paper Mate', 1),
    (106, 'papeleria.pelikan', 'Pelikan', 1),
    (107, 'papeleria.maped', 'Maped', 1),
    (108, 'papeleria.dixon', 'Dixon', 1),
    (109, 'papeleria.berol', 'Berol', 1),
    (110, 'papeleria.azor', 'Azor', 1),
    (111, 'papeleria.barrilito', 'Barrilito', 1),
    (112, 'papeleria.baco', 'Baco', 1),
    (113, 'papeleria.crayola', 'Crayola', 1),
    (114, 'papeleria.prismacolor', 'Prismacolor', 1),
    (115, 'papeleria.faber_castell', 'Faber-Castell', 1),
    (116, 'papeleria.sharpie', 'Sharpie', 1),
    (117, 'papeleria.pritt', 'Pritt', 1),
    (118, 'papeleria.resistol', 'Resistol', 1),
    (119, 'papeleria.janel', 'Janel', 1),
    (120, 'papeleria.mae', 'Mae', 1),
    (121, 'papeleria.jocar', 'Jocar', 1),
    (122, 'papeleria.kores', 'Kores', 1),
    (123, 'papeleria.acco', 'Acco', 1),
    (124, 'papeleria.oxford', 'Oxford', 1),
    -- Ferretería
    (201, 'ferreteria.truper', 'Truper', 2),
    (202, 'ferreteria.pretul', 'Pretul', 2),
    (203, 'ferreteria.urrea', 'Urrea', 2),
    (204, 'ferreteria.surtek', 'Surtek', 2),
    (205, 'ferreteria.stanley', 'Stanley', 2),
    (206, 'ferreteria.dewalt', 'DeWalt', 2),
    (207, 'ferreteria.makita', 'Makita', 2),
    (208, 'ferreteria.bosch', 'Bosch', 2),
    (209, 'ferreteria.comex', 'Comex', 2),
    (210, 'ferreteria.berel', 'Berel', 2),
    (211, 'ferreteria.foset', 'Foset', 2),
    (212, 'ferreteria.coflex', 'Coflex', 2),
    (213, 'ferreteria.volteck', 'Volteck', 2),
    (214, 'ferreteria.rotoplas', 'Rotoplas', 2),
    -- Abarrotes
    (301, 'abarrotes.bimbo', 'Bimbo', 3),
    (302, 'abarrotes.coca_cola', 'Coca-Cola', 3),
    (303, 'abarrotes.pepsi', 'Pepsi', 3),
    (304, 'abarrotes.la_costena', 'La Costeña', 3),
    (305, 'abarrotes.herdez', 'Herdez', 3),
    (306, 'abarrotes.gamesa', 'Gamesa', 3),
    (307, 'abarrotes.sabritas', 'Sabritas', 3),
    (308, 'abarrotes.lala', 'Lala', 3),
    (309, 'abarrotes.alpura', 'Alpura', 3),
    (310, 'abarrotes.nestle', 'Nestlé', 3),
    (311, 'abarrotes.kelloggs', 'Kellogg''s', 3),
    (312, 'abarrotes.maseca', 'Maseca', 3),
    (313, 'abarrotes.verde_valle', 'Verde Valle', 3),
    (314, 'abarrotes.jumex', 'Jumex', 3),
    (315, 'abarrotes.fud', 'FUD', 3);

-- --- Palabras clave de las categorías sugeridas ------------------------------
-- Sin acentos y separadas por espacio. La app compara cada palabra del nombre
-- del producto, en singular, con estas.

ALTER TABLE cat.cat_categoria_sugerida
    ADD COLUMN palabras_clave varchar(400) NOT NULL DEFAULT '';

UPDATE cat.cat_categoria_sugerida AS categoria
   SET palabras_clave = valores.palabras
  FROM (VALUES
    (101, 'cuaderno libreta block bitacora agenda diario cuadernillo'),
    (102, 'pluma boligrafo lapiz lapicero marcador plumon resaltador catrina portaminas puntilla repuesto'),
    (103, 'papel hoja cartulina cartoncillo opalina foami fomi bond china crepe lustre kraft sobre'),
    (104, 'regla escuadra transportador compas tijera borrador goma sacapuntas calculadora juego geometria arillo'),
    (105, 'acuarela pintura pincel crayon crayola color plastilina diamantina lienzo oleo acrilico gis batita'),
    (106, 'folder carpeta engrapadora grapa clip archivador perforadora broche nota etiqueta sello tinta agarrapapel'),
    (107, 'pegamento resistol silicon cinta diurex masking adhesivo autoadherible'),
    (108, 'mochila estuche lonchera lapicera cosmetiquera'),
    (109, 'usb memoria audifono mouse teclado cable cargador bateria pila'),
    (110, 'copia impresion engargolado enmicado escaneo acta curp tramite office acomodar servicio'),
    (111, 'regalo envoltura mono globo tarjeta'),
    (112, 'didactico rompecabezas memorama loteria abaco domino abatelenguas'),
    (201, 'martillo desarmador pinza llave serrucho cincel flexometro nivel'),
    (202, 'taladro esmeril pulidora sierra rotomartillo'),
    (203, 'tornillo taquete clavo tuerca rondana pija ancla'),
    (204, 'tubo codo cople llave regadera tinaco valvula'),
    (205, 'cable foco contacto apagador extension clavija socket'),
    (206, 'pintura brocha rodillo thinner esmalte sellador'),
    (207, 'candado chapa cerradura bisagra jaladera'),
    (208, 'cemento cal yeso arena varilla block'),
    (209, 'silicon pegamento resistol epoxico'),
    (210, 'manguera pala rastrillo maceta tierra'),
    (211, 'guante casco lente chaleco tapabocas'),
    (212, 'escoba trapeador cubeta jerga'),
    (301, 'arroz frijol pasta sopa harina azucar sal lenteja'),
    (302, 'atun sardina chile elote lata'),
    (303, 'aceite salsa mayonesa catsup consome vinagre'),
    (304, 'refresco agua jugo cafe te'),
    (305, 'leche queso yogurt crema mantequilla huevo'),
    (306, 'jamon salchicha chorizo tocino'),
    (307, 'pan galleta bolillo'),
    (308, 'cereal avena'),
    (309, 'papa fritura dulce chocolate chicle paleta'),
    (310, 'jitomate cebolla papa limon platano manzana aguacate'),
    (311, 'jabon cloro detergente suavizante fibra'),
    (312, 'shampoo pasta cepillo desodorante papel toalla panal'),
    (313, 'vaso plato cuchara servilleta bolsa'),
    (401, 'desayuno huevo chilaquiles hotcake'),
    (402, 'entrada botana'),
    (403, 'sopa ensalada caldo'),
    (404, 'carne pollo pescado bistec milanesa'),
    (405, 'taco quesadilla torta sope gordita'),
    (406, 'postre pastel flan helado'),
    (407, 'refresco agua jugo cafe licuado'),
    (408, 'cerveza tequila vino mezcal'),
    (409, 'paquete promocion combo'),
    (410, 'extra orden porcion')
  ) AS valores (id, palabras)
 WHERE categoria.id_categoria_sugerida_pk = valores.id;

-- --- Presentaciones sugeridas por categoría ----------------------------------
-- Se combinan en el nombre de la presentación: «Profesional Raya 100 hojas».

CALL sis.crear_catalogo(
    'presentacion_sugerida', 'id_categoria_sugerida_fk smallint NOT NULL, orden smallint NOT NULL,'
);

ALTER TABLE cat.cat_presentacion_sugerida
    ADD CONSTRAINT presentacion_sugerida_fk4 FOREIGN KEY (id_categoria_sugerida_fk)
        REFERENCES cat.cat_categoria_sugerida (id_categoria_sugerida_pk);

INSERT INTO cat.cat_presentacion_sugerida
    (id_presentacion_sugerida_pk, clave, nombre, id_categoria_sugerida_fk, orden) VALUES
    -- Cuadernos y libretas
    (1001, 'cuadernos.profesional', 'Profesional', 101, 1),
    (1002, 'cuadernos.frances', 'Francés', 101, 2),
    (1003, 'cuadernos.italiano', 'Italiano', 101, 3),
    (1004, 'cuadernos.raya', 'Raya', 101, 4),
    (1005, 'cuadernos.cuadro_chico', 'Cuadro chico', 101, 5),
    (1006, 'cuadernos.cuadro_grande', 'Cuadro grande', 101, 6),
    (1007, 'cuadernos.cuadro_7mm', 'Cuadro 7 mm', 101, 7),
    (1008, 'cuadernos.doble_raya', 'Doble raya', 101, 8),
    (1009, 'cuadernos.blanco', 'Blanco', 101, 9),
    (1010, 'cuadernos.espiral', 'Espiral', 101, 10),
    (1011, 'cuadernos.cosido', 'Cosido', 101, 11),
    (1012, 'cuadernos.100_hojas', '100 hojas', 101, 12),
    (1013, 'cuadernos.200_hojas', '200 hojas', 101, 13),
    -- Escritura
    (1021, 'escritura.negro', 'Negro', 102, 1),
    (1022, 'escritura.azul', 'Azul', 102, 2),
    (1023, 'escritura.rojo', 'Rojo', 102, 3),
    (1024, 'escritura.punto_fino', 'Punto fino', 102, 4),
    (1025, 'escritura.punto_mediano', 'Punto mediano', 102, 5),
    (1026, 'escritura.hb', 'HB', 102, 6),
    (1027, 'escritura.no_2', 'No. 2', 102, 7),
    (1028, 'escritura.pieza', 'Pieza', 102, 8),
    (1029, 'escritura.caja_12', 'Caja con 12', 102, 9),
    -- Papel
    (1031, 'papel.carta', 'Carta', 103, 1),
    (1032, 'papel.oficio', 'Oficio', 103, 2),
    (1033, 'papel.blanco', 'Blanco', 103, 3),
    (1034, 'papel.color', 'Color', 103, 4),
    (1035, 'papel.pieza', 'Pieza', 103, 5),
    (1036, 'papel.paquete', 'Paquete', 103, 6),
    (1037, 'papel.paquete_500', 'Paquete con 500', 103, 7),
    -- Material escolar
    (1041, 'escolar.chico', 'Chico', 104, 1),
    (1042, 'escolar.mediano', 'Mediano', 104, 2),
    (1043, 'escolar.grande', 'Grande', 104, 3),
    (1044, 'escolar.30_cm', '30 cm', 104, 4),
    (1045, 'escolar.pieza', 'Pieza', 104, 5),
    -- Arte y manualidades
    (1051, 'arte.caja_12', 'Caja con 12', 105, 1),
    (1052, 'arte.caja_24', 'Caja con 24', 105, 2),
    (1053, 'arte.chico', 'Chico', 105, 3),
    (1054, 'arte.grande', 'Grande', 105, 4),
    (1055, 'arte.pieza', 'Pieza', 105, 5),
    -- Oficina y archivo
    (1061, 'oficina.carta', 'Carta', 106, 1),
    (1062, 'oficina.oficio', 'Oficio', 106, 2),
    (1063, 'oficina.caja', 'Caja', 106, 3),
    (1064, 'oficina.pieza', 'Pieza', 106, 4),
    -- Pegamentos y cintas
    (1071, 'adhesivos.chico', 'Chico', 107, 1),
    (1072, 'adhesivos.mediano', 'Mediano', 107, 2),
    (1073, 'adhesivos.grande', 'Grande', 107, 3),
    (1074, 'adhesivos.barra', 'Barra', 107, 4),
    (1075, 'adhesivos.liquido', 'Líquido', 107, 5),
    -- Copias, impresiones y servicios
    (1081, 'servicios.blanco_y_negro', 'Blanco y negro', 110, 1),
    (1082, 'servicios.color', 'Color', 110, 2),
    (1083, 'servicios.carta', 'Carta', 110, 3),
    (1084, 'servicios.oficio', 'Oficio', 110, 4);
