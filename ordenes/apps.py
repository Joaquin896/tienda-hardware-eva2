"""
===============================================================================
 ordenes/apps.py - Configuración de la app de órdenes de compra
===============================================================================
"""
from django.apps import AppConfig


class OrdenesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "ordenes"
    verbose_name = "Órdenes de compra"
