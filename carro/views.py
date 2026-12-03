"""
===============================================================================
 carro/views.py - Endpoints del carro (requieren JWT: IsAuthenticated)
-------------------------------------------------------------------------------
   GET    /api/carro/              -> ver mi carro
   POST   /api/carro/              -> agregar producto (si ya está, suma cantidad)
   DELETE /api/carro/              -> vaciar mi carro
   PATCH  /api/carro/items/{id}/   -> cambiar cantidad de un ítem
   DELETE /api/carro/items/{id}/   -> quitar un ítem

 Seguridad: el carro SIEMPRE se obtiene a partir de request.user (el dueño
 del token). Nunca se recibe un id de carro desde el cliente, así un
 usuario no puede ver ni modificar el carro de otro.
 Stock: aquí solo se CONSULTA el stock para avisar; jamás se descuenta.
===============================================================================
"""
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Carro, ItemCarro
from .serializers import AgregarItemSerializer, CambiarCantidadSerializer, CarroSerializer


def obtener_carro(usuario):
    """
    Busca el carro del usuario en PostgreSQL (lo crea si por algún motivo no
    existiera). prefetch_related trae ítems y productos en 2 consultas.
    """
    carro, _ = Carro.objects.get_or_create(usuario=usuario)
    return Carro.objects.prefetch_related("items__producto").get(pk=carro.pk)


def validar_stock_referencial(producto, cantidad):
    """Aviso temprano: no se permite pedir más de lo que hay HOY (no reserva ni descuenta)."""
    if cantidad > producto.stock:
        raise ValidationError({"cantidad": f"Stock disponible de '{producto.nombre}': {producto.stock}."})


class CarroView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=CarroSerializer, summary="Ver mi carro")
    def get(self, request):
        return Response(CarroSerializer(obtener_carro(request.user)).data)

    @extend_schema(request=AgregarItemSerializer, responses=CarroSerializer, summary="Agregar producto al carro")
    def post(self, request):
        serializer = AgregarItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        producto = serializer.validated_data["producto"]
        cantidad = serializer.validated_data["cantidad"]
        carro = obtener_carro(request.user)

        # ---------------------------------------------------------------------
        # Alta o suma de cantidad dentro de una transacción. select_for_update
        # bloquea la fila del ítem para que dos peticiones simultáneas no
        # pisen la cantidad. La restricción UNIQUE(carro, producto) evita
        # duplicados en la base de datos.
        # ---------------------------------------------------------------------
        with transaction.atomic():
            item = ItemCarro.objects.select_for_update().filter(carro=carro, producto=producto).first()
            nueva_cantidad = cantidad + (item.cantidad if item else 0)
            validar_stock_referencial(producto, nueva_cantidad)
            if item:
                item.cantidad = F("cantidad") + cantidad
                item.save(update_fields=["cantidad"])
            else:
                ItemCarro.objects.create(carro=carro, producto=producto, cantidad=cantidad)
            carro.save(update_fields=["actualizado"])  # auto_now marca la fecha de último cambio

        return Response(CarroSerializer(obtener_carro(request.user)).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=CarroSerializer, summary="Vaciar mi carro")
    def delete(self, request):
        carro = obtener_carro(request.user)
        carro.items.all().delete()
        return Response(CarroSerializer(obtener_carro(request.user)).data)


class ItemCarroView(APIView):
    permission_classes = [IsAuthenticated]

    def get_item(self, request, pk):
        # El filtro carro__usuario=request.user impide tocar ítems ajenos (404).
        return get_object_or_404(ItemCarro.objects.select_related("producto"), pk=pk, carro__usuario=request.user)

    @extend_schema(request=CambiarCantidadSerializer, responses=CarroSerializer, summary="Cambiar cantidad de un ítem")
    def patch(self, request, pk):
        item = self.get_item(request, pk)
        serializer = CambiarCantidadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cantidad = serializer.validated_data["cantidad"]
        validar_stock_referencial(item.producto, cantidad)
        item.cantidad = cantidad
        item.save(update_fields=["cantidad"])
        return Response(CarroSerializer(obtener_carro(request.user)).data)

    @extend_schema(responses=CarroSerializer, summary="Quitar un ítem del carro")
    def delete(self, request, pk):
        self.get_item(request, pk).delete()
        return Response(CarroSerializer(obtener_carro(request.user)).data)
