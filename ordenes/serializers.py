"""
===============================================================================
 ordenes/serializers.py - JSON de órdenes y bodies de checkout / estado
===============================================================================
"""
from rest_framework import serializers

from .models import DetalleOrden, Orden


class DetalleOrdenSerializer(serializers.ModelSerializer):
    subtotal = serializers.DecimalField(max_digits=14, decimal_places=0, read_only=True)

    class Meta:
        model = DetalleOrden
        fields = ["producto", "nombre_producto", "sku", "precio_unitario", "cantidad", "subtotal"]


class OrdenSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source="usuario.username", read_only=True)
    estado_display = serializers.CharField(source="get_estado_display", read_only=True)
    detalles = DetalleOrdenSerializer(many=True, read_only=True)

    class Meta:
        model = Orden
        fields = [
            "id", "codigo", "usuario", "estado", "estado_display", "total",
            "stock_descontado", "creada", "pagada_en", "actualizada", "detalles",
        ]
        read_only_fields = fields


class CheckoutSerializer(serializers.Serializer):
    """Body opcional de POST /api/ordenes/checkout/ -> {"pagar": true} paga en el mismo paso."""

    pagar = serializers.BooleanField(default=False, help_text="Si es true, intenta pagar en el mismo checkout.")


class CambiarEstadoSerializer(serializers.Serializer):
    """Body de PATCH /api/ordenes/{id}/estado/ -> {"estado": "ENTREGADO"}"""

    estado = serializers.ChoiceField(choices=Orden.Estado.choices)
