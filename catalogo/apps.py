"""
===============================================================================
 catalogo/apps.py - Configuración de la app del catálogo
===============================================================================
"""
from django.apps import AppConfig


class CatalogoConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "catalogo"
    verbose_name = "Catálogo de hardware"
