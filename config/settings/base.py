"""Configuración común a todos los entornos.

Nada de aquí es un secreto: todo valor sensible se lee de variables de entorno.
"""

import base64
import binascii
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from config import env
from config.guard import ensure_database_matches_environment

BASE_DIR = Path(__file__).resolve().parent.parent.parent
MIGRATIONS_DIR = BASE_DIR / "migraciones"

COMPANION_ENV = env.current_environment()

SECRET_KEY = env.read("COMPANION_SECRETO_DJANGO")
DEBUG = False
ALLOWED_HOSTS = env.read_list("COMPANION_HOSTS_PERMITIDOS", "localhost,127.0.0.1")
CORS_ALLOWED_ORIGINS = env.read_list("COMPANION_ORIGENES_PERMITIDOS")

# Los dieciséis módulos de código. El orden no importa: ninguno importa a otro.
MODULES = (
    "iam",
    "org",
    "subscriptions",
    "catalog",
    "inventory",
    "purchasing",
    "sales",
    "cash",
    "customers",
    "quotes_orders",
    "employees",
    "commissions",
    "finance",
    "messaging",
    "audit",
    "sync",
)

# Sin las aplicaciones de Django que crean tablas propias (admin, auth,
# sesiones): la estructura de la base vive en `migraciones/`, en SQL.
INSTALLED_APPS = [
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "common",
    *(f"modules.{module}" for module in MODULES),
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "common.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "common.middleware.RequestContextMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Base de datos -----------------------------------------------------------

# UTC-6 fijo, sin horario de verano. El signo va invertido por convención:
# `Etc/GMT+6` significa UTC-6.
SERVER_TIME_ZONE = "Etc/GMT+6"

DATABASE_NAME = env.read("COMPANION_BD_NOMBRE")
ensure_database_matches_environment(COMPANION_ENV, DATABASE_NAME)

# El nombre de cada tabla ya incluye su esquema y es único en toda la base,
# así que basta con declarar los cuatro esquemas en la ruta de búsqueda.
DATABASE_SCHEMAS = ("ope", "sis", "cat", "aud")

DATABASES = {
    # La única conexión con la que la API atiende peticiones: lectura y
    # actualización, sin DELETE ni TRUNCATE.
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": DATABASE_NAME,
        "HOST": env.read("COMPANION_BD_HOST"),
        "PORT": env.read("COMPANION_BD_PUERTO", "5432"),
        "USER": env.read("COMPANION_BD_ESCRITURA_USUARIO"),
        "PASSWORD": env.read("COMPANION_BD_ESCRITURA_CONTRASENA"),
        "TIME_ZONE": SERVER_TIME_ZONE,
        "ATOMIC_REQUESTS": True,
        "CONN_MAX_AGE": env.read_int("COMPANION_BD_SEGUNDOS_CONEXION", 60),
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"options": f"-c search_path={','.join(DATABASE_SCHEMAS)}"},
    }
}

# --- Hora e idioma -----------------------------------------------------------

TIME_ZONE = SERVER_TIME_ZONE
USE_TZ = True
LANGUAGE_CODE = "es-mx"
USE_I18N = True

# --- Cifrado y tokens --------------------------------------------------------

KEY_BYTES = 32


def _read_key(name: str) -> bytes:
    """Una llave de 32 bytes en base64. Sin ella la API no arranca."""
    raw = env.read(name)
    try:
        key = base64.b64decode(raw, validate=True)
    except binascii.Error as error:
        raise ImproperlyConfigured(f"{name} debe venir en base64.") from error
    if len(key) != KEY_BYTES:
        raise ImproperlyConfigured(f"{name} debe medir {KEY_BYTES} bytes antes de codificarse.")
    return key


MASTER_KEY = _read_key("COMPANION_LLAVE_MAESTRA")

TOKEN_SIGNING_KEY = env.read("COMPANION_SECRETO_TOKENS")
ACCESS_TOKEN_MINUTES = env.read_int("COMPANION_MINUTOS_TOKEN_ACCESO", 15)
REFRESH_TOKEN_DAYS = env.read_int("COMPANION_DIAS_TOKEN_RENOVACION", 30)

# --- Sincronización con PowerSync --------------------------------------------

# Llave privada Ed25519 con la que la API firma el token de PowerSync. Su parte
# pública se publica en `/sync/jwks/`, de donde PowerSync la toma.
SYNC_SIGNING_KEY = _read_key("COMPANION_LLAVE_SINCRONIZACION")
# Dirección del servicio de PowerSync: la app se conecta ahí y el token la lleva
# como audiencia.
POWERSYNC_URL = env.read("COMPANION_POWERSYNC_URL", "http://localhost:8080")
# PowerSync recomienda una hora o menos; el SDK pide otro antes de que venza.
SYNC_TOKEN_MINUTES = env.read_int("COMPANION_MINUTOS_TOKEN_SINCRONIZACION", 15)
SYNC_MAX_OPERATIONS = env.read_int("COMPANION_OPERACIONES_POR_SUBIDA", 100)

# --- Sesión de la app en el navegador ----------------------------------------

# En el navegador el token de renovación y la credencial del dispositivo viajan
# en cookies que el código de la página no puede leer. Solo en `dev` se aceptan
# sin HTTPS. La app y la API deben compartir dominio: no salen hacia otro sitio.
REFRESH_COOKIE_NAME = "companion_refresh"
# Una por negocio: el nombre termina con el id del negocio.
DEVICE_COOKIE_PREFIX = "companion_device_"
# Navegadores como Chrome no conservan una cookie más de 400 días. Se vuelve a
# poner cada vez que la sesión se abre o se renueva: dura mientras se use.
DEVICE_COOKIE_DAYS = 400
AUTH_COOKIES_SECURE = COMPANION_ENV != "dev"

# --- Imágenes que suben los negocios -----------------------------------------

BYTES_PER_MEGABYTE = 1024 * 1024
MEDIA_ROOT = Path(env.read("COMPANION_RUTA_ARCHIVOS", str(BASE_DIR / "archivos")))
MAX_IMAGE_BYTES = env.read_int("COMPANION_MEGAS_MAXIMOS_IMAGEN", 5) * BYTES_PER_MEGABYTE

# --- Firebase (solo identidad) ----------------------------------------------

FIREBASE_PROJECT_ID = env.read("COMPANION_FIREBASE_PROYECTO")
# Con el emulador los tokens no van firmados: solo se permite en `dev`.
FIREBASE_AUTH_EMULATOR_HOST = env.read("COMPANION_FIREBASE_EMULADOR", "")

# --- Django REST Framework ---------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["modules.iam.authentication.MitsuTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["common.permissions.HasModulePermission"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PAGINATION_CLASS": "common.pagination.StandardPagination",
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "common.errors.exception_handler",
    # Límite de intentos de los puntos de entrada de sesión, por dirección IP.
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "auth": env.read("COMPANION_LIMITE_SESION", "30/min"),
        "files": env.read("COMPANION_LIMITE_ARCHIVOS", "60/min"),
    },
    # No se usa el modelo de usuarios de Django: la identidad viene del token.
    "UNAUTHENTICATED_USER": None,
    "UNAUTHENTICATED_TOKEN": None,
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "COMPANION Mitsu API",
    "DESCRIPTION": "Inventarios y punto de venta multi-tenant que opera sin internet.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": "/api/v1",
}

# --- Celery ------------------------------------------------------------------

CELERY_BROKER_URL = env.read("COMPANION_REDIS_URL", "redis://localhost:6379/0")
CELERY_TASK_ALWAYS_EAGER = env.read("COMPANION_TAREAS_EN_LINEA", "no") == "si"
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TIMEZONE = SERVER_TIME_ZONE
CELERY_ENABLE_UTC = False
CELERY_TASK_IGNORE_RESULT = True
# Quien cobra no espera a Redis: si no responde pronto se sigue, y el barrido
# retoma lo que quedó pendiente en la base.
CELERY_TASK_PUBLISH_RETRY = False
CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_connect_timeout": 1, "max_retries": 0}
SWEEP_SECONDS = 5 * 60
CELERY_BEAT_SCHEDULE = {
    # Revisa cada día si ya toca rotar la llave de cifrado.
    "rotar-llave-de-cifrado": {
        "task": "common.tasks.rotate_keys_if_due",
        "schedule": 24 * 60 * 60,
    },
    # Retoman lo que se guardó sin poder publicarse o quedó a medias.
    "barrer-eventos-pendientes": {
        "task": "common.tasks.sweep_pending_events",
        "schedule": SWEEP_SECONDS,
    },
    "barrer-tickets-pendientes": {
        "task": "modules.messaging.tasks.sweep_pending_tickets",
        "schedule": SWEEP_SECONDS,
    },
}

# --- Tickets por WhatsApp ----------------------------------------------------

# Con qué se mandan. "logging" no manda nada: deja el envío como simulado.
WHATSAPP_GATEWAY = env.read("COMPANION_WHATSAPP_GATEWAY", "logging")

# --- Mitsu Asistente (todavía sin instancias por entorno) ---------------------

MITSU_ASSISTANT_URL = env.read("COMPANION_MITSU_ASISTENTE_URL", "")

# --- Registro ----------------------------------------------------------------

# Nunca se registran cuerpos de petición, tokens ni datos de personas.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": env.read("COMPANION_NIVEL_REGISTRO", "INFO")},
}
