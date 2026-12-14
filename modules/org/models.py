"""Modelos del módulo `org`.

Negocios, sucursales, propiedades configurables del sistema e imágenes.
"""

from django.db import models

from common.models import BaseModel, TenantModel, primary_key

FILE_NAME_MAX_LENGTH = 255


class Business(BaseModel):
    """El negocio que contrata Mitsu. Tabla global. Inactivo significa suspendido."""

    id = primary_key("negocio")
    name = models.CharField(db_column="nombre", max_length=150)
    business_type_id = models.SmallIntegerField(db_column="id_tipo_negocio_fk")
    currency_id = models.SmallIntegerField(db_column="id_moneda_fk")
    time_zone_id = models.SmallIntegerField(db_column="id_zona_horaria_fk")
    logo_url = models.CharField(db_column="url_logotipo", max_length=500, null=True, blank=True)
    phone = models.CharField(db_column="telefono", max_length=16, null=True, blank=True)
    address = models.TextField(db_column="direccion", null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "sis_negocio"


class Branch(TenantModel):
    """Sucursal. También es el almacén."""

    id = primary_key("sucursal")
    name = models.CharField(db_column="nombre", max_length=150)
    code = models.CharField(db_column="clave", max_length=20)
    address = models.TextField(db_column="direccion", null=True, blank=True)
    phone = models.CharField(db_column="telefono", max_length=16, null=True, blank=True)
    time_zone_id = models.SmallIntegerField(db_column="id_zona_horaria_fk")

    class Meta(TenantModel.Meta):
        db_table = "sis_sucursal"
        ordering = ("name",)


class StoredFile(TenantModel):
    """Imagen que subió el negocio. Su contenido vive en disco, no en la base."""

    id = primary_key("archivo")
    file_type_id = models.SmallIntegerField(db_column="id_tipo_archivo_fk")
    original_name = models.CharField(db_column="nombre_original", max_length=FILE_NAME_MAX_LENGTH)
    size = models.IntegerField(db_column="peso_bytes")

    class Meta(TenantModel.Meta):
        db_table = "sis_archivo"


class SystemProperty(BaseModel):
    """Definición de una propiedad configurable. Nunca guarda un secreto."""

    id = primary_key("propiedad")
    key = models.CharField(db_column="clave", max_length=60)
    name = models.CharField(db_column="nombre", max_length=120)
    description = models.TextField(db_column="descripcion", null=True, blank=True)
    data_type_id = models.SmallIntegerField(db_column="id_tipo_dato_fk")
    default_value = models.CharField(db_column="valor_predeterminado", max_length=200)
    per_business = models.BooleanField(db_column="es_por_negocio")

    class Meta(BaseModel.Meta):
        db_table = "sis_propiedad"
        ordering = ("key",)


class BusinessProperty(TenantModel):
    """Valor que un negocio le da a una propiedad. Sin fila, vale el predeterminado."""

    id = primary_key("propiedad_negocio")
    system_property = models.ForeignKey(
        SystemProperty, on_delete=models.DO_NOTHING, db_column="id_propiedad_fk", related_name="+"
    )
    value = models.CharField(db_column="valor", max_length=200)

    class Meta(TenantModel.Meta):
        db_table = "sis_propiedad_negocio"
