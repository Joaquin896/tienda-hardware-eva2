"""
===============================================================================
 catalogo/admin.py - Gestión del catálogo desde /admin/
===============================================================================
"""
from django.contrib import admin

from .models import Categoria, Producto


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "descripcion")
    search_fields = ("nombre",)


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ("sku", "nombre", "marca", "categoria", "precio", "stock", "activo")
    list_filter = ("categoria", "marca", "activo")
    search_fields = ("nombre", "sku", "marca")
    list_editable = ("precio", "activo")
