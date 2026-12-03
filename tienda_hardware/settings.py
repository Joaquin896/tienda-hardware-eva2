"""
===============================================================================
 settings.py - Configuración central del proyecto "tienda_hardware"
-------------------------------------------------------------------------------
 Tienda de Hardware y Componentes PC (Proyecto 1 - EVA-2 Desarrollo Backend)

 Todos los valores sensibles (clave secreta, credenciales de PostgreSQL) se
 leen desde variables de entorno (archivo .env en local, /etc/tienda.env en
 AWS). Nunca se escriben en el código fuente.
===============================================================================
"""
from datetime import timedelta
from pathlib import Path
import os

from dotenv import load_dotenv

# -----------------------------------------------------------------------------
# BLOQUE 1: Rutas base y carga del archivo .env
# BASE_DIR apunta a la carpeta raíz del proyecto (donde está manage.py).
# load_dotenv() copia las variables del archivo .env a os.environ.
# -----------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_list(nombre, por_defecto=""):
    """Convierte 'a,b,c' de una variable de entorno en ['a', 'b', 'c']."""
    return [v.strip() for v in os.getenv(nombre, por_defecto).split(",") if v.strip()]


# -----------------------------------------------------------------------------
# BLOQUE 2: Seguridad básica
# DEBUG solo debe ser True en desarrollo. ALLOWED_HOSTS define los dominios/IPs
# desde los que se acepta tráfico (en AWS: la IP elástica de la EC2).
# -----------------------------------------------------------------------------
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "clave-solo-para-desarrollo-cambiar")
DEBUG = os.getenv("DJANGO_DEBUG", "False").lower() == "true"
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# -----------------------------------------------------------------------------
# BLOQUE 3: Datos del alumno (requisito del footer)
# Se muestran en el footer de todas las vistas HTML: página de inicio,
# Swagger (/api/docs/), API navegable de DRF y panel de administración.
# Se inyectan a las plantillas mediante el context processor
# tienda_hardware.context_processors.datos_alumno.
# -----------------------------------------------------------------------------
ALUMNO = {
    "nombre": os.getenv("ALUMNO_NOMBRE", "Joaquin Alfredo Figueroa Aguilera"),
    "seccion": os.getenv("ALUMNO_SECCION", "IEC-N4-C1"),
    "anio": os.getenv("ALUMNO_ANIO", "2026"),
}

# -----------------------------------------------------------------------------
# BLOQUE 4: Aplicaciones instaladas
#  - Apps de Django (admin, auth, etc.)
#  - Librerías de terceros: DRF, SimpleJWT (+ blacklist para logout),
#    django-filter y drf-spectacular (Swagger/OpenAPI).
#  - Apps propias del negocio: usuarios, catalogo, carro, ordenes.
# -----------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Terceros
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
    # Propias
    "usuarios.apps.UsuariosConfig",
    "catalogo.apps.CatalogoConfig",
    "carro.apps.CarroConfig",
    "ordenes.apps.OrdenesConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # WhiteNoise sirve los archivos estáticos (CSS de admin/Swagger) en producción.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "tienda_hardware.urls"

# -----------------------------------------------------------------------------
# BLOQUE 5: Plantillas HTML
# Se agrega la carpeta /templates del proyecto (footer, home, overrides de
# Swagger, DRF y admin) y el context processor con los datos del alumno.
# -----------------------------------------------------------------------------
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "tienda_hardware.context_processors.datos_alumno",
            ],
        },
    },
]

WSGI_APPLICATION = "tienda_hardware.wsgi.application"

# -----------------------------------------------------------------------------
# BLOQUE 6: Base de datos PostgreSQL (NO SQLite)
# Motor nativo django.db.backends.postgresql (driver psycopg 3).
# En AWS apunta al endpoint de Amazon RDS y exige conexión cifrada TLS
# (sslmode=require). CONN_MAX_AGE reutiliza conexiones entre peticiones.
# -----------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME", "tienda_hardware"),
        "USER": os.getenv("DB_USER", "tienda_app"),
        "PASSWORD": os.getenv("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "OPTIONS": {"sslmode": os.getenv("DB_SSLMODE", "prefer"), "connect_timeout": 10},
    }
}
# En AWS: sslmode=verify-full + certificado de la CA de RDS -> cifrado TLS y
# verificación de que realmente nos conectamos al servidor RDS.
if os.getenv("DB_SSLROOTCERT"):
    DATABASES["default"]["OPTIONS"]["sslrootcert"] = os.getenv("DB_SSLROOTCERT")

# -----------------------------------------------------------------------------
# BLOQUE 7: Usuario personalizado
# Se reemplaza el User de Django por usuarios.Usuario, que agrega el campo
# "rol" (CHOICES: CLIENTE / ADMIN). Ese rol viaja como claim dentro del JWT.
# -----------------------------------------------------------------------------
AUTH_USER_MODEL = "usuarios.Usuario"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# -----------------------------------------------------------------------------
# BLOQUE 8: Internacionalización (Chile)
# -----------------------------------------------------------------------------
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

# -----------------------------------------------------------------------------
# BLOQUE 9: Archivos estáticos (servidos por WhiteNoise)
# -----------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATIC_ROOT.mkdir(exist_ok=True)  # evita el aviso de WhiteNoise antes del primer collectstatic
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# -----------------------------------------------------------------------------
# BLOQUE 10: Django REST Framework
#  - Autenticación: JWT (Bearer) para la API; sesión solo para la API navegable.
#  - Permiso por defecto: IsAuthenticated (seguro por defecto). Cada vista
#    pública lo sobrescribe explícitamente con AllowAny.
#  - Filtros globales: django-filter + búsqueda + ordenamiento.
#  - Esquema OpenAPI generado por drf-spectacular.
# -----------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 10,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

# -----------------------------------------------------------------------------
# BLOQUE 11: SimpleJWT (tokens access y refresh)
#  - access: vida corta (30 min), se envía en cada petición.
#  - refresh: vida larga (1 día), sirve para pedir un nuevo access.
#  - ROTATE + BLACKLIST: al refrescar se entrega un refresh nuevo y el viejo
#    queda en lista negra; el logout también lo invalida.
#  - TOKEN_OBTAIN_SERIALIZER: serializer propio que agrega el claim "rol".
# -----------------------------------------------------------------------------
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "TOKEN_OBTAIN_SERIALIZER": "usuarios.serializers.TokenConRolSerializer",
}

# -----------------------------------------------------------------------------
# BLOQUE 12: Swagger / OpenAPI (drf-spectacular) -> /api/docs/
# -----------------------------------------------------------------------------
SPECTACULAR_SETTINGS = {
    "TITLE": "API Tienda de Hardware y Componentes PC",
    "DESCRIPTION": (
        "EVA-2 Desarrollo Backend - Proyecto 1 (Retail).\n\n"
        f"Alumno: {ALUMNO['nombre']} | {ALUMNO['seccion']} | Año {ALUMNO['anio']}\n\n"
        "Flujo: 1) POST /api/auth/login/ para obtener tokens. "
        "2) Botón 'Authorize' y pegar el token access. "
        "3) Carro -> checkout -> pagar."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SWAGGER_UI_SETTINGS": {"persistAuthorization": True, "filter": True},
}

# -----------------------------------------------------------------------------
# BLOQUE 13: Seguridad extra cuando DEBUG=False (producción en AWS)
# La EC2 publica la app por HTTP (sin dominio/certificado), por eso no se
# fuerza HTTPS, pero sí se activan cabeceras seguras.
# -----------------------------------------------------------------------------
if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# -----------------------------------------------------------------------------
# BLOQUE 14: Logging a consola (systemd/journalctl lo recoge en la EC2)
# -----------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"ordenes": {"handlers": ["console"], "level": "INFO"}},
}
