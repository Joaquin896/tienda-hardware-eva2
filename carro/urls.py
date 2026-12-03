"""
===============================================================================
 carro/urls.py - Rutas del carro persistente
===============================================================================
"""
from django.urls import path

from .views import CarroView, ItemCarroView

urlpatterns = [
    path("carro/", CarroView.as_view(), name="carro"),
    path("carro/items/<int:pk>/", ItemCarroView.as_view(), name="carro-item"),
]
