"""
===============================================================================
 ordenes/filters.py - Filtros django-filter para consultar órdenes
-------------------------------------------------------------------------------
 Ejemplos:
   GET /api/mis-ordenes/?estado=PAGADO
   GET /api/ordenes/?estado=CANCELADO&usuario=cliente1
   GET /api/ordenes/?desde=2026-12-01&hasta=2026-12-31&total_min=100000
===============================================================================
"""
import django_filters

from .models import Orden


class OrdenFilter(django_filters.FilterSet):
    estado = django_filters.ChoiceFilter(choices=Orden.Estado.choices)
    usuario = django_filters.CharFilter(field_name="usuario__username", lookup_expr="iexact")
    desde = django_filters.DateFilter(field_name="creada", lookup_expr="date__gte")
    hasta = django_filters.DateFilter(field_name="creada", lookup_expr="date__lte")
    total_min = django_filters.NumberFilter(field_name="total", lookup_expr="gte")
    total_max = django_filters.NumberFilter(field_name="total", lookup_expr="lte")

    class Meta:
        model = Orden
        fields = ["estado", "usuario", "desde", "hasta", "total_min", "total_max"]
