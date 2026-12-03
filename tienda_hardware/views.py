"""
===============================================================================
 views.py (proyecto) - Vistas HTML base, frontend y raíz de la API
-------------------------------------------------------------------------------
 - InicioView: página de inicio con enlaces a la tienda, Swagger y admin.
 - TiendaView: frontend web (/tienda/). Es una sola página HTML + JavaScript
   que NO accede a la base de datos: todo lo hace llamando a la API REST con
   fetch() y el token JWT, igual que lo haría una app móvil o React.
 - SwaggerConFooterView: Swagger UI de drf-spectacular, pero usando una
   plantilla propia que agrega el footer con los datos del alumno.
 - ApiRaizView: índice JSON de la API (pública) con los datos del alumno.
 - SaludView: estado del sistema (API + conexión real a PostgreSQL).
===============================================================================
"""
import time

from django.conf import settings
from django.db import connection
from django.utils import timezone
from django.views.generic import TemplateView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from drf_spectacular.views import SpectacularSwaggerView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.reverse import reverse
from rest_framework.views import APIView

from catalogo.models import Categoria, Producto
from ordenes.models import Orden
from usuarios.models import Usuario


class InicioView(TemplateView):
    """Página HTML de bienvenida (templates/inicio.html, extiende base.html)."""

    template_name = "inicio.html"


class TiendaView(TemplateView):
    """
    ---------------------------------------------------------------------------
    FRONTEND WEB DE LA TIENDA (/tienda/)
    ---------------------------------------------------------------------------
    Entrega templates/tienda/app.html. Esa página incluye su CSS y su JS
    (templates/tienda/tienda.css y tienda.js) y desde el navegador consume:
      catálogo con filtros, login JWT, carro persistente, checkout, pago,
      historial de órdenes y el panel del Administrador de TI.
    La seguridad NO depende del frontend: si alguien oculta o muestra botones,
    la API igual valida el token y el rol en cada petición.
    ---------------------------------------------------------------------------
    """

    template_name = "tienda/app.html"


class SwaggerConFooterView(SpectacularSwaggerView):
    """
    Swagger UI en /api/docs/.
    Solo se cambia la plantilla: templates/docs/swagger_ui.html extiende la
    original de drf-spectacular y le agrega el footer del alumno.
    """

    template_name = "docs/swagger_ui.html"


class ApiRaizView(APIView):
    """
    GET /api/ - Índice público de la API.
    Lista las rutas principales y repite los datos del alumno, de modo que
    también sean visibles al consumir la API (no solo en HTML).
    """

    permission_classes = [AllowAny]

    @extend_schema(exclude=True)
    def get(self, request):
        return Response(
            {
                "proyecto": "Tienda de Hardware y Componentes PC",
                "alumno": settings.ALUMNO,
                "documentacion": reverse("swagger-ui", request=request),
                "frontend": reverse("tienda", request=request),
                "endpoints": {
                    "salud": reverse("salud", request=request),
                    "login": reverse("login", request=request),
                    "registro": reverse("registro", request=request),
                    "categorias": reverse("categoria-list", request=request),
                    "productos": reverse("producto-list", request=request),
                    "carro": reverse("carro", request=request),
                    "checkout": reverse("checkout", request=request),
                    "mis_ordenes": reverse("mis-ordenes-list", request=request),
                    "ordenes_admin": reverse("orden-list", request=request),
                },
            }
        )


class SaludView(APIView):
    """
    ---------------------------------------------------------------------------
    GET /api/salud/ - ESTADO DEL SISTEMA (público)
    ---------------------------------------------------------------------------
    1) Ejecuta "SELECT version()" en la base de datos: si responde, la
       conexión a PostgreSQL está viva y se informa la versión real del motor
       (demuestra que NO se usa SQLite).
    2) Mide la latencia de esa consulta en milisegundos.
    3) Cuenta registros de las tablas principales (sin datos personales).
    El frontend lo usa en la sección "Estado del sistema".
    ---------------------------------------------------------------------------
    """

    permission_classes = [AllowAny]

    @extend_schema(summary="Estado del sistema (API + PostgreSQL)", responses=OpenApiTypes.OBJECT, tags=["sistema"])
    def get(self, request):
        inicio = time.perf_counter()
        with connection.cursor() as cursor:
            cursor.execute("SELECT version()")
            version = cursor.fetchone()[0]
        latencia_ms = (time.perf_counter() - inicio) * 1000

        return Response(
            {
                "estado": "ok",
                "api": "Django REST Framework + SimpleJWT",
                "base_datos": {
                    "motor": connection.vendor,                 # "postgresql"
                    "version": version.split(" on ")[0],        # "PostgreSQL 16.x"
                    "nombre": connection.settings_dict["NAME"],
                    "latencia_ms": round(latencia_ms, 2),
                },
                "registros": {
                    "categorias": Categoria.objects.count(),
                    "productos": Producto.objects.count(),
                    "productos_activos": Producto.objects.filter(activo=True).count(),
                    "ordenes": Orden.objects.count(),
                    "usuarios": Usuario.objects.count(),
                },
                "hora_servidor": timezone.now(),
                "alumno": settings.ALUMNO,
            }
        )
