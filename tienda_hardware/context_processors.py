"""
===============================================================================
 context_processors.py - Datos del alumno disponibles en TODAS las plantillas
-------------------------------------------------------------------------------
 Django ejecuta esta función cada vez que renderiza una plantilla con
 RequestContext. Lo que retorna queda disponible como variable {{ alumno }},
 que usa templates/_footer.html (nombre completo, sección y año).
===============================================================================
"""
from django.conf import settings


def datos_alumno(request):
    """Expone settings.ALUMNO como {{ alumno.nombre }}, {{ alumno.seccion }}, {{ alumno.anio }}."""
    return {"alumno": settings.ALUMNO}
