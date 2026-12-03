"""
===============================================================================
 carro/admin.py - Permite ver en /admin/ que los carros persisten en la BD
===============================================================================
"""
from django.contrib import admin

from .models import Carro, ItemCarro


class ItemCarroInline(admin.TabularInline):
    model = ItemCarro
    extra = 0


@admin.register(Carro)
class CarroAdmin(admin.ModelAdmin):
    list_display = ("usuario", "total_items", "total", "actualizado")
    inlines = [ItemCarroInline]
