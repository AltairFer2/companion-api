"""Valores fijos de la base que el código referencia por nombre.

Los catálogos de `cat` tienen llaves con valores fijos, sembrados en las
migraciones e iguales en todos los entornos.
"""

import uuid

# Lo que agrega la envoltura multipart a un archivo subido: margen al comparar
# el tamaño declarado de la petición contra el límite del archivo.
MULTIPART_OVERHEAD_BYTES = 64 * 1024

# cat_estatus
STATUS_ACTIVE = 1
STATUS_INACTIVE = 2

# El usuario de sistema, a cuyo nombre queda lo que hace un proceso automático.
SYSTEM_USER_ID = uuid.UUID("00000000-0000-7000-8000-000000000001")

# cat_origen_operacion (por clave, como lo lee la base de la variable de sesión)
ORIGIN_API = "api"
ORIGIN_SYNC = "sincronizacion"
ORIGIN_SYSTEM = "sistema"
ORIGIN_KEY_ROTATION = "rotacion_llaves"

ORIGIN_IDS = {
    ORIGIN_API: 1,
    ORIGIN_SYNC: 2,
    ORIGIN_SYSTEM: 3,
    "base_de_datos": 4,
    ORIGIN_KEY_ROTATION: 5,
}

# cat_operacion_bitacora
AUDIT_OPERATION_CREATE = 1
AUDIT_OPERATION_UPDATE = 2
AUDIT_OPERATION_DEACTIVATE = 3
AUDIT_OPERATION_REACTIVATE = 4
AUDIT_OPERATION_DELETE = 5
AUDIT_OPERATION_LOGIN = 6
AUDIT_OPERATION_ACCESS_DENIED = 7

# cat_momento_bitacora
AUDIT_MOMENT_BEFORE = 1
AUDIT_MOMENT_AFTER = 2

# cat_estado_rotacion
ROTATION_IN_PROGRESS = 1
ROTATION_COMPLETED = 2
ROTATION_FAILED = 3

# cat_estado_evento
EVENT_PENDING = 1
EVENT_PUBLISHED = 2
EVENT_FAILED = 3

# cat_resultado_operacion
RESULT_ACCEPTED = 1
RESULT_REJECTED = 2

# cat_modulo: clave en español -> llave.
MODULE_IDS = {
    "acceso": 1,
    "organizacion": 2,
    "suscripciones": 3,
    "catalogo": 4,
    "inventario": 5,
    "compras": 6,
    "ventas": 7,
    "caja": 8,
    "clientes": 9,
    "cotizaciones_pedidos": 10,
    "empleados": 11,
    "comisiones": 12,
    "finanzas": 13,
    "mensajeria": 14,
    "auditoria": 15,
    "sincronizacion": 16,
}
MODULE_KEYS = {module_id: key for key, module_id in MODULE_IDS.items()}

# cat_accion: clave en español -> llave.
ACTION_IDS = {
    "ver": 1,
    "crear": 2,
    "editar": 3,
    "inactivar": 4,
    "cancelar": 5,
    "abrir": 6,
    "cerrar": 7,
    "aplicar": 8,
    "configurar": 9,
    "enviar": 10,
    "abonar": 11,
}
ACTION_KEYS = {action_id: key for key, action_id in ACTION_IDS.items()}

# cat_plataforma
PLATFORM_IDS = {"android": 1, "windows": 2, "web": 3}

# cat_metodo_autenticacion
AUTH_METHOD_GOOGLE = 1
AUTH_METHOD_PIN = 2

# cat_proveedor_identidad
IDENTITY_PROVIDER_GOOGLE = 1

# cat_moneda y cat_zona_horaria predeterminadas de un negocio nuevo.
CURRENCY_MXN = 1
TIME_ZONE_MEXICO_CITY = 1

# cat_tema: el tema con el que empieza toda persona.
THEME_DARK = 1
THEME_LIGHT = 2
