"""
===============================================================================
 ordenes/models.py - Orden de Compra (registro histórico) y su detalle
-------------------------------------------------------------------------------
 Relaciones:
   Usuario (1) ---< (N) Orden          ForeignKey (PROTECT: no se borran compras)
   Orden   (1) ---< (N) DetalleOrden   ForeignKey (CASCADE)
   Producto(1) ---< (N) DetalleOrden   ForeignKey (PROTECT)

 CHOICES de estado (ciclo de vida de la transacción):
     PENDIENTE --pagar--> PAGADO --admin--> ENTREGADO
         |                   |
         +------admin--------+-----admin--> CANCELADO
 ENTREGADO y CANCELADO son estados finales.

 Precio congelado: DetalleOrden copia nombre, SKU y precio_unitario del
 producto AL MOMENTO DEL CHECKOUT. Si después el ADMIN cambia el precio en
 el catálogo, la orden histórica no se altera.
===============================================================================
"""
import uuid

from django.conf import settings
from django.db import models

from catalogo.models import Producto


class Orden(models.Model):
    # -------------------------------------------------------------------------
    # CHOICES explícitos del estado de la orden/transacción.
    # -------------------------------------------------------------------------
    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente de pago"
        PAGADO = "PAGADO", "Pagado"
        ENTREGADO = "ENTREGADO", "Entregado"
        CANCELADO = "CANCELADO", "Cancelado"

    # Mapa de transiciones permitidas (lo usa ordenes/services.py).
    TRANSICIONES = {
        Estado.PENDIENTE: {Estado.PAGADO, Estado.CANCELADO},
        Estado.PAGADO: {Estado.ENTREGADO, Estado.CANCELADO},
        Estado.ENTREGADO: set(),
        Estado.CANCELADO: set(),
    }

    # Código público único (UUID v4) para identificar la orden sin exponer el id.
    codigo = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ordenes")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True)
    total = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    # True solo mientras el stock de esta orden está descontado del catálogo.
    # Evita reponer dos veces o reponer algo que nunca se descontó.
    stock_descontado = models.BooleanField(default=False)
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)
    pagada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creada"]
        verbose_name = "orden de compra"
        verbose_name_plural = "órdenes de compra"

    def __str__(self):
        return f"Orden #{self.pk} ({self.get_estado_display()}) - {self.usuario.username}"

    def puede_pasar_a(self, nuevo_estado):
        return nuevo_estado in self.TRANSICIONES[self.estado]


class DetalleOrden(models.Model):
    orden = models.ForeignKey(Orden, on_delete=models.CASCADE, related_name="detalles")
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="detalles_orden")
    # Copias "congeladas" del producto al momento del checkout:
    nombre_producto = models.CharField(max_length=150)
    sku = models.CharField(max_length=40)
    precio_unitario = models.DecimalField(max_digits=12, decimal_places=0)
    cantidad = models.PositiveIntegerField()

    class Meta:
        verbose_name = "detalle de orden"
        verbose_name_plural = "detalles de orden"
        constraints = [
            models.UniqueConstraint(fields=["orden", "producto"], name="detalle_orden_producto_unico"),
            models.CheckConstraint(condition=models.Q(cantidad__gte=1), name="detalle_cantidad_positiva"),
        ]

    def __str__(self):
        return f"{self.cantidad} x {self.nombre_producto} @ {self.precio_unitario}"

    @property
    def subtotal(self):
        return self.precio_unitario * self.cantidad
