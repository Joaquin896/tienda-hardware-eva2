"""
===============================================================================
 carro/apps.py - Configuración de la app del carro de compras
-------------------------------------------------------------------------------
 ready() importa carro.signals para que Django registre la señal que crea
 automáticamente el carro de cada usuario nuevo.
===============================================================================
"""
from django.apps import AppConfig


class CarroConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "carro"
    verbose_name = "Carro de compras"

    def ready(self):
        from . import signals  # noqa: F401  (registro de señales)
