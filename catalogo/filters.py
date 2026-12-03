"""
===============================================================================
 catalogo/filters.py - Filtros con django-filter
-------------------------------------------------------------------------------
 DjangoFilterBackend (activado globalmente en settings) lee los parámetros
 de la URL y los traduce a un QuerySet.filter(...) sobre PostgreSQL.

 Ejemplos sobre GET /api/productos/:
   ?categoria=2                    -> categoria_id = 2
   ?categoria_nombre=procesadores  -> categoria.nombre ILIKE 'procesadores'
   ?marca=amd                      -> marca ILIKE '%amd%'
   ?precio_min=100000&precio_max=300000  -> rango de precios (BETWEEN)
   ?disponible=true                -> stock > 0
   ?search=ryzen                   -> búsqueda en nombre/marca/sku/descripción
   ?ordering=-precio               -> ordenar por precio descendente
===============================================================================
"""
import django_filters

from .models import Producto


class ProductoFilter(django_filters.FilterSet):
    categoria_nombre = django_filters.CharFilter(field_name="categoria__nombre", lookup_expr="iexact")
    marca = django_filters.CharFilter(field_name="marca", lookup_expr="icontains")
    precio_min = django_filters.NumberFilter(field_name="precio", lookup_expr="gte")
    precio_max = django_filters.NumberFilter(field_name="precio", lookup_expr="lte")
    stock_min = django_filters.NumberFilter(field_name="stock", lookup_expr="gte")
    disponible = django_filters.BooleanFilter(method="filtrar_disponible", label="Solo con stock")

    class Meta:
        model = Producto
        # "categoria" y "sku" usan el lookup exacto por defecto.
        fields = ["categoria", "categoria_nombre", "marca", "sku", "precio_min", "precio_max", "stock_min", "disponible"]

    def filtrar_disponible(self, queryset, name, value):
        """true -> stock > 0 ; false -> stock = 0."""
        return queryset.filter(stock__gt=0) if value else queryset.filter(stock=0)
