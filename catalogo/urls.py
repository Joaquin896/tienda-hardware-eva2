"""
===============================================================================
 catalogo/urls.py - El router de DRF genera las rutas list/detail de cada
 ViewSet: /api/categorias/, /api/categorias/{id}/, /api/productos/, ...
===============================================================================
"""
from rest_framework.routers import DefaultRouter

from .views import CategoriaViewSet, ProductoViewSet

router = DefaultRouter(trailing_slash=True)
router.include_root_view = False
router.register("categorias", CategoriaViewSet, basename="categoria")
router.register("productos", ProductoViewSet, basename="producto")

urlpatterns = router.urls
