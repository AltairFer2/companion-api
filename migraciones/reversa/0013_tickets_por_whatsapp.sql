-- Reversa de 0013: quita los envíos de tickets, su contenido y sus plantillas.

DROP TABLE ope.ope_envio_ticket_contenido;
DROP TABLE ope.ope_envio_ticket;
DROP TABLE ope.ope_plantilla_ticket;

DROP TABLE cat.cat_motivo_omision;
DROP TABLE cat.cat_estado_envio;
