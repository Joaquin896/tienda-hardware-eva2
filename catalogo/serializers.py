"""
===============================================================================
 catalogo/serializers.py - Conversión Modelo <-> JSON del catálogo
===============================================================================
"""
from rest_framework import serializers

from .models import Categoria, Producto


class CategoriaSerializer(serializers.ModelSerializer):
    # Cantidad de productos de la categoría (anotada en el queryset de la vista).
    total_productos = serializers.IntegerField(read_only=True)

    class Meta:
        model = Categoria
        fields = ["id", "nombre", "descripcion", "total_productos"]


class ProductoSerializer(serializers.ModelSerializer):
    """
    Lectura: muestra el nombre de la categoría además de su id.
    Escritura (solo ADMIN): recibe "categoria" como id (PrimaryKeyRelatedField
    valida que exista -> integridad referencial).
    """

    categoria_nombre = serializers.CharField(source="categoria.nombre", read_only=True)

    class Meta:
        model = Producto
        fields = [
            "id", "categoria", "categoria_nombre", "nombre", "marca", "sku",
            "descripcion", "precio", "stock", "activo", "creado", "actualizado",
        ]
        read_only_fields = ["creado", "actualizado"]

    def validate_precio(self, valor):
        if valor < 0:
            raise serializers.ValidationError("El precio no puede ser negativo.")
        return valor
