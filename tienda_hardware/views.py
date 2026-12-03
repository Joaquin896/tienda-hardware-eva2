"""
===============================================================================
 views.py (proyecto) - Vistas HTML base y raíz de la API
-------------------------------------------------------------------------------
 - InicioView: página de inicio con enlaces a Swagger/admin y el footer.
 - SwaggerConFooterView: Swagger UI de drf-spectacular, pero usando una
   plantilla propia que agrega el footer con los datos del alumno.
 - ApiRaizView: índice JSON de la API (pública) con los datos del alumno.
===============================================================================
"""
from django.conf import settings
from django.views.generic import TemplateView
from drf_spectacular.utils import extend_schema
from drf_spectacular.views import SpectacularSwaggerView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.reverse import reverse
from rest_framework.views import APIView


class InicioView(TemplateView):
    """Página HTML de bienvenida (templates/inicio.html, extiende base.html)."""

    template_name = "inicio.html"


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
                "endpoints": {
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
