"""
===============================================================================
 carro/serializers.py - JSON del carro y validación de ítems
===============================================================================
"""
from rest_framework import serializers

from catalogo.models import Producto

from .models import Carro, ItemCarro


class ItemCarroSerializer(serializers.ModelSerializer):
    """Ítem con datos del producto y precio ACTUAL (el precio se congela recién en el checkout)."""

    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)
    sku = serializers.CharField(source="producto.sku", read_only=True)
    precio_unitario = serializers.DecimalField(source="producto.precio", max_digits=12, decimal_places=0, read_only=True)
    stock_disponible = serializers.IntegerField(source="producto.stock", read_only=True)
    subtotal = serializers.DecimalField(max_digits=14, decimal_places=0, read_only=True)

    class Meta:
        model = ItemCarro
        fields = ["id", "producto", "producto_nombre", "sku", "precio_unitario", "cantidad", "subtotal", "stock_disponible", "agregado"]
        read_only_fields = fields


class CarroSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source="usuario.username", read_only=True)
    items = ItemCarroSerializer(many=True, read_only=True)
    total_items = serializers.IntegerField(read_only=True)
    total = serializers.DecimalField(max_digits=14, decimal_places=0, read_only=True)

    class Meta:
        model = Carro
        fields = ["id", "usuario", "items", "total_items", "total", "actualizado"]


class AgregarItemSerializer(serializers.Serializer):
    """
    Body de POST /api/carro/ -> {"producto": <id>, "cantidad": <n>}
    Valida que el producto exista y esté activo. NO descuenta stock.
    """

    producto = serializers.PrimaryKeyRelatedField(queryset=Producto.objects.filter(activo=True))
    cantidad = serializers.IntegerField(min_value=1, default=1)


class CambiarCantidadSerializer(serializers.Serializer):
    """Body de PATCH /api/carro/items/{id}/ -> {"cantidad": <n>}"""

    cantidad = serializers.IntegerField(min_value=1)
