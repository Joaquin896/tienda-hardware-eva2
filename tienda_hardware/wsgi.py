"""
===============================================================================
 wsgi.py - Punto de entrada WSGI. Gunicorn lo usa en la EC2:
     gunicorn tienda_hardware.wsgi:application
===============================================================================
"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tienda_hardware.settings")

application = get_wsgi_application()
