-- 0011: palabras que delatan un servicio, por giro. Con ellas el sistema
-- reconoce un servicio por su nombre al capturarlo o al importarlo: «CURP» o
-- «Duplicado de llave» son servicios, «Lápiz» o «Llave Stilson» son productos.
-- Se toman las de todos los giros, porque un negocio también ofrece servicios de
-- otro (una papelería vende recargas).

ALTER TABLE cat.cat_tipo_negocio
    ADD COLUMN palabras_servicio varchar(600) NOT NULL DEFAULT '';

-- Sin acentos, en singular y separadas por espacio. Una frase se escribe con «+»
-- y pide todas sus palabras: «corte+vidrio» no confunde un «disco de corte».
UPDATE cat.cat_tipo_negocio AS giro
   SET palabras_servicio = valores.palabras
  FROM (VALUES
    (1, 'servicio copia fotocopia impresion imprimir engargolado enmicado enmicar plastificado laminado escaneo escanear acta curp rfc nss constancia tramite registro beca vacuna cita office activar activacion instalar instalacion formateo acomodar clase curso asesoria correo crear+cuenta descarga elaboracion captura llenado recarga comision renta envio recibo+luz recibo+agua recibo+telefono pago+luz'),
    (2, 'servicio duplicado afilado igualacion flete instalacion reparacion mantenimiento renta copia+llave corte+vidrio corte+tubo corte+lamina corte+madera mezcla+pintura mano+obra'),
    (3, 'servicio recarga comision deposito retiro tiempo+aire pago+luz pago+agua pago+telefono envio+dinero'),
    (4, 'servicio domicilio descorche banquete propina renta+salon'),
    (5, 'servicio mano+obra consulta asesoria reparacion mantenimiento instalacion clase curso renta alquiler flete corte+cabello')
  ) AS valores (id, palabras)
 WHERE giro.id_tipo_negocio_pk = valores.id;
