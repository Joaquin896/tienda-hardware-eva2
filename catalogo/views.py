"""
===============================================================================
 catalogo/views.py - Endpoints del catálogo
-------------------------------------------------------------------------------
   GET    /api/categorias/  /api/productos/        -> PÚBLICO (AllowAny)
   GET    /api/productos/{id}/                     -> PÚBLICO (detalle)
   POST/PUT/PATCH/DELETE                           -> solo ADMIN
 Ambos permisos los resuelve EsAdminOSoloLectura según el método HTTP.
===============================================================================
"""
from django.db.models import Count, ProtectedError
from rest_framework import status, viewsets
from rest_framework.response import Response

from usuarios.models import Usuario
from usuarios.permissions import EsAdminOSoloLectura

from .filters import ProductoFilter
from .models import Categoria, Producto
from .serializers import CategoriaSerializer, ProductoSerializer


class BorradoProtegidoMixin:
    """
    on_delete=PROTECT lanza ProtectedError si el registro está referenciado
    (ej.: un producto que aparece en órdenes históricas). En vez de un 500,
    se responde 409 con una explicación clara.
    """

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {"detail": "No se puede eliminar: está referenciado por otros registros. "
                           "Para productos, márquelo como inactivo (activo=false)."},
                status=status.HTTP_409_CONFLICT,
            )


class CategoriaViewSet(BorradoProtegidoMixin, viewsets.ModelViewSet):
    """CRUD de categorías. Lectura pública, escritura solo Administrador de TI."""

    serializer_class = CategoriaSerializer
    permission_classes = [EsAdminOSoloLectura]
    search_fields = ["nombre"]
    ordering_fields = ["nombre"]

    def get_queryset(self):
        # annotate + Count -> un solo SELECT con GROUP BY (evita N+1 consultas).
        return Categoria.objects.annotate(total_productos=Count("productos")).order_by("nombre")


class ProductoViewSet(BorradoProtegidoMixin, viewsets.ModelViewSet):
    """
    CRUD de productos con filtros (django-filter), búsqueda y ordenamiento.
    El público solo ve productos activos; el ADMIN ve todos.
    """

    serializer_class = ProductoSerializer
    permission_classes = [EsAdminOSoloLectura]
    filterset_class = ProductoFilter
    search_fields = ["nombre", "marca", "sku", "descripcion"]
    ordering_fields = ["precio", "nombre", "stock", "creado"]

    def get_queryset(self):
        # select_related hace JOIN con categoría en la misma consulta SQL.
        qs = Producto.objects.select_related("categoria")
        user = self.request.user
        if not (user.is_authenticated and user.rol == Usuario.Rol.ADMIN):
            qs = qs.filter(activo=True)
        return qs
