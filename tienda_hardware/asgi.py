"""
===============================================================================
 asgi.py - Punto de entrada ASGI (no se usa en el despliegue, se deja por
 compatibilidad con la estructura estándar de Django).
===============================================================================
"""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tienda_hardware.settings")

application = get_asgi_application()
