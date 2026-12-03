#!/usr/bin/env python
"""
===============================================================================
 manage.py - Punto de entrada de comandos de Django (runserver, migrate, etc.)
 Proyecto: Tienda de Hardware y Componentes PC (EVA-2 Desarrollo Backend)
===============================================================================
"""
import os
import sys


def main():
    # -------------------------------------------------------------------------
    # Se indica a Django cuál es el módulo de configuración del proyecto.
    # -------------------------------------------------------------------------
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tienda_hardware.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "No se pudo importar Django. ¿Está activado el entorno virtual?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
