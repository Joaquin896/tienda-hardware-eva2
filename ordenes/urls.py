"""
===============================================================================
 ordenes/urls.py - Rutas de órdenes
-------------------------------------------------------------------------------
 "ordenes/checkout/" se declara ANTES del router: si no, el router
 interpretaría "checkout" como el {id} de una orden.
===============================================================================
"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import CheckoutView, MisOrdenesViewSet, OrdenAdminViewSet, PagarOrdenView

router = DefaultRouter()
router.include_root_view = False
router.register("mis-ordenes", MisOrdenesViewSet, basename="mis-ordenes")
router.register("ordenes", OrdenAdminViewSet, basename="orden")

urlpatterns = [
    path("ordenes/checkout/", CheckoutView.as_view(), name="checkout"),
    path("ordenes/<int:pk>/pagar/", PagarOrdenView.as_view(), name="orden-pagar"),
] + router.urls
