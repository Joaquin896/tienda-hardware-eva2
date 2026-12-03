"""
===============================================================================
 usuarios/permissions.py - Permisos personalizados basados en ROL (RBAC)
-------------------------------------------------------------------------------
 DRF llama a has_permission() ANTES de ejecutar la vista. Si retorna False,
 responde 401 (sin token) o 403 (token válido pero sin el rol requerido).

 ¿Cómo se lee el rol?
   JWTAuthentication valida la firma del token y deja:
     request.user -> el Usuario de la BD (buscado por el claim user_id)
     request.auth -> el token decodificado (sus claims, entre ellos "rol")
   Se exige que el claim "rol" del token Y el rol actual en la BD sean ADMIN
   (defensa en profundidad: si a alguien le quitan el rol, su token viejo
   deja de servir para gestionar aunque todavía no haya expirado).
===============================================================================
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Usuario


def rol_del_token(request):
    """Retorna el claim 'rol' del JWT; si se usó sesión (API navegable), el rol de la BD."""
    token = request.auth
    if token is not None and hasattr(token, "get"):
        return token.get("rol")
    return getattr(request.user, "rol", None)


class EsAdministrador(BasePermission):
    """Solo usuarios con rol ADMIN (Administrador de TI)."""

    message = "Se requiere rol Administrador de TI."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and rol_del_token(request) == Usuario.Rol.ADMIN
            and user.rol == Usuario.Rol.ADMIN
        )


class EsAdminOSoloLectura(BasePermission):
    """
    Catálogo: lectura (GET, HEAD, OPTIONS) pública para cualquiera;
    escritura (POST, PUT, PATCH, DELETE) solo para ADMIN.
    """

    message = "Solo el Administrador de TI puede modificar el catálogo."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return EsAdministrador().has_permission(request, view)
