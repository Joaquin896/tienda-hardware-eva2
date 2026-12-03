"""
===============================================================================
 urls.py - Mapa de rutas principal del proyecto
-------------------------------------------------------------------------------
 Matriz de roles y permisos (Proyecto 1):
   PÚBLICO ........ GET  /api/productos/   GET /api/categorias/
   CLIENTE ........ GET/POST/DELETE /api/carro/   POST /api/ordenes/checkout/
                    POST /api/ordenes/{id}/pagar/   GET /api/mis-ordenes/
   ADMINISTRADOR .. POST/PUT/PATCH/DELETE /api/productos/ y /api/categorias/
                    GET /api/ordenes/   PATCH /api/ordenes/{id}/estado/
 Documentación:     /api/docs/ (Swagger)  /api/redoc/  /api/schema/ (YAML)
===============================================================================
"""
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView

from .views import ApiRaizView, InicioView, SwaggerConFooterView

urlpatterns = [
    # -------------------------------------------------------------------------
    # Vistas HTML base (todas muestran el footer con los datos del alumno)
    # -------------------------------------------------------------------------
    path("", InicioView.as_view(), name="inicio"),
    path("admin/", admin.site.urls),
    # -------------------------------------------------------------------------
    # API REST
    # -------------------------------------------------------------------------
    path("api/", ApiRaizView.as_view(), name="api-raiz"),
    path("api/auth/", include("usuarios.urls")),
    path("api/", include("catalogo.urls")),
    path("api/", include("carro.urls")),
    path("api/", include("ordenes.urls")),
    # -------------------------------------------------------------------------
    # Swagger / OpenAPI generado automáticamente por drf-spectacular
    # -------------------------------------------------------------------------
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SwaggerConFooterView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
