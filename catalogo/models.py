"""
===============================================================================
 catalogo/models.py - Categorías y Productos
-------------------------------------------------------------------------------
 Relación 1:N  Categoria (1) ---< Producto (N)
   on_delete=PROTECT: no se puede borrar una categoría que aún tiene
   productos (integridad referencial a nivel Django y FK en PostgreSQL).

 El campo "stock" es el inventario físico. IMPORTANTE: NO se descuenta al
 agregar al carro; solo cuando la orden pasa a PAGADO (ordenes/services.py).
===============================================================================
"""
from django.db import models


class Categoria(models.Model):
    """Ej.: Procesadores, Tarjetas de Video, Memoria RAM."""

    nombre = models.CharField(max_length=80, unique=True)
    descripcion = models.TextField(blank=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "categoría"
        verbose_name_plural = "categorías"

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    """
    Componente de PC a la venta: nombre, marca, precio unitario, SKU único,
    descripción y stock físico disponible.
    """

    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="productos")
    nombre = models.CharField(max_length=150)
    marca = models.CharField(max_length=60, db_index=True)
    sku = models.CharField("código SKU", max_length=40, unique=True)
    descripcion = models.TextField(blank=True)
    precio = models.DecimalField("precio unitario (CLP)", max_digits=12, decimal_places=0)
    stock = models.PositiveIntegerField(default=0)
    activo = models.BooleanField(default=True, help_text="Si está inactivo no aparece en el catálogo público.")
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]
        # ---------------------------------------------------------------------
        # Restricciones a nivel de base de datos (PostgreSQL las hace cumplir
        # aunque alguien intente saltarse la API): precio y stock >= 0.
        # ---------------------------------------------------------------------
        constraints = [
            models.CheckConstraint(condition=models.Q(precio__gte=0), name="producto_precio_no_negativo"),
            models.CheckConstraint(condition=models.Q(stock__gte=0), name="producto_stock_no_negativo"),
        ]

    def __str__(self):
        return f"{self.nombre} [{self.sku}]"
