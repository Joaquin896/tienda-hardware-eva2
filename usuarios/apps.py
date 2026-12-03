"""
===============================================================================
 usuarios/apps.py - Configuración de la app de usuarios
===============================================================================
"""
from django.apps import AppConfig


class UsuariosConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "usuarios"
    verbose_name = "Usuarios y roles"
