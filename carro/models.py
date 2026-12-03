"""
===============================================================================
 carro/models.py - Carro de compras PERSISTENTE en PostgreSQL
-------------------------------------------------------------------------------
 Relaciones:
   Usuario (1) ---- (1) Carro            OneToOneField  -> un carro activo por usuario
   Carro   (1) ---< (N) ItemCarro         ForeignKey
   Producto(1) ---< (N) ItemCarro         ForeignKey (PROTECT)

 ¿Por qué persiste después del logout o en otro dispositivo?
   El carro NO vive en la sesión ni en el navegador: es una fila en la tabla
   carro_carro con usuario_id UNIQUE. Al iniciar sesión de nuevo (desde
   cualquier equipo) el JWT trae el user_id y la vista hace:
       SELECT * FROM carro_carro WHERE usuario_id = <id del token>;
   recuperando exactamente los mismos ítems.

 Duplicados: la restricción UNIQUE(carro, producto) impide que el mismo
 producto aparezca dos veces; si se vuelve a agregar, se suma la cantidad.
===============================================================================
"""
from django.conf import settings
from django.db import models

from catalogo.models import Producto


class Carro(models.Model):
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="carro")
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "carro"
        verbose_name_plural = "carros"

    def __str__(self):
        return f"Carro de {self.usuario.username}"

    @property
    def total(self):
        """Suma de subtotales con el precio ACTUAL del catálogo (aún no se congela)."""
        return sum((item.subtotal for item in self.items.all()), 0)

    @property
    def total_items(self):
        return sum(item.cantidad for item in self.items.all())


class ItemCarro(models.Model):
    carro = models.ForeignKey(Carro, on_delete=models.CASCADE, related_name="items")
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="items_en_carros")
    cantidad = models.PositiveIntegerField(default=1)
    agregado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["agregado"]
        verbose_name = "ítem del carro"
        verbose_name_plural = "ítems del carro"
        constraints = [
            # Un producto solo puede estar una vez en el mismo carro.
            models.UniqueConstraint(fields=["carro", "producto"], name="item_carro_producto_unico"),
            models.CheckConstraint(condition=models.Q(cantidad__gte=1), name="item_carro_cantidad_positiva"),
        ]

    def __str__(self):
        return f"{self.cantidad} x {self.producto.nombre}"

    @property
    def subtotal(self):
        return self.producto.precio * self.cantidad
