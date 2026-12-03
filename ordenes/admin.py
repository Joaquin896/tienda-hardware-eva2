"""
===============================================================================
 ordenes/admin.py - Órdenes en /admin/
-------------------------------------------------------------------------------
 El campo "estado" es de solo lectura: si se editara a mano no se
 descontaría ni repondría stock. Por eso los cambios se hacen con ACCIONES
 que llaman a ordenes/services.py (la misma lógica atómica de la API).
===============================================================================
"""
from django.contrib import admin, messages
from rest_framework.exceptions import APIException

from . import services
from .models import DetalleOrden, Orden


class DetalleOrdenInline(admin.TabularInline):
    model = DetalleOrden
    extra = 0
    can_delete = False
    readonly_fields = ("producto", "nombre_producto", "sku", "precio_unitario", "cantidad")


def _accion_cambiar_estado(nuevo_estado, etiqueta):
    def accion(modeladmin, request, queryset):
        for orden in queryset:
            try:
                services.cambiar_estado(orden.pk, nuevo_estado)
                modeladmin.message_user(request, f"Orden #{orden.pk} -> {nuevo_estado}", messages.SUCCESS)
            except APIException as exc:
                modeladmin.message_user(request, f"Orden #{orden.pk}: {exc.detail}", messages.ERROR)

    accion.short_description = etiqueta
    accion.__name__ = f"marcar_{nuevo_estado.lower()}"
    return accion


@admin.register(Orden)
class OrdenAdmin(admin.ModelAdmin):
    list_display = ("id", "codigo", "usuario", "estado", "total", "stock_descontado", "creada")
    list_filter = ("estado", "creada")
    search_fields = ("usuario__username", "codigo")
    readonly_fields = ("codigo", "usuario", "estado", "total", "stock_descontado", "creada", "pagada_en", "actualizada")
    inlines = [DetalleOrdenInline]
    actions = [
        _accion_cambiar_estado(Orden.Estado.PAGADO, "Marcar como PAGADO (descuenta stock)"),
        _accion_cambiar_estado(Orden.Estado.ENTREGADO, "Marcar como ENTREGADO"),
        _accion_cambiar_estado(Orden.Estado.CANCELADO, "Marcar como CANCELADO (repone stock)"),
    ]

    def has_add_permission(self, request):
        return False  # las órdenes solo nacen desde el checkout
