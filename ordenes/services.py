"""
===============================================================================
 ordenes/services.py - LÓGICA DE NEGOCIO TRANSACCIONAL (checkout, pago, estados)
-------------------------------------------------------------------------------
 Toda la lógica de stock vive aquí (y no en las vistas) para que se aplique
 igual desde la API y desde el panel /admin/.

 Conceptos clave para la defensa:
  * transaction.atomic(): todo lo que ocurre dentro es UNA transacción de
    PostgreSQL (BEGIN ... COMMIT). Si se lanza una excepción, se hace
    ROLLBACK y no queda ningún cambio a medias.
  * select_for_update(): genera "SELECT ... FOR UPDATE", que BLOQUEA las
    filas leídas hasta el COMMIT. Si dos clientes pagan el último producto
    al mismo tiempo, el segundo espera al primero y luego ve el stock ya
    descontado -> no se puede vender más de lo que hay (sin sobreventa).
  * F("stock") - n: la resta la hace PostgreSQL (UPDATE ... SET stock =
    stock - n), sin leer-modificar-escribir en Python.
  * Los productos se bloquean ordenados por id para evitar deadlocks.
===============================================================================
"""
import logging
from collections import defaultdict

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, ValidationError

from carro.models import Carro
from catalogo.models import Producto

from .models import DetalleOrden, Orden

logger = logging.getLogger("ordenes")


# =============================================================================
# Excepciones de negocio (DRF las convierte en respuestas HTTP con su código)
# =============================================================================
class StockInsuficiente(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "stock_insuficiente"
    default_detail = "Stock insuficiente: la transacción fue rechazada."

    def __init__(self, detail=None, code=None):
        super().__init__(detail, code)
        # APIException convierte todo a texto; se conserva el dict original
        # para que "solicitado" y "disponible" lleguen como números en el JSON.
        if isinstance(detail, dict):
            self.detail = detail


class TransicionInvalida(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "transicion_invalida"
    default_detail = "Cambio de estado no permitido."


# =============================================================================
# BLOQUE 1: CHECKOUT - convierte el carro en una Orden PENDIENTE
# =============================================================================
def checkout(usuario, pagar_inmediatamente=False):
    """
    1. Bloquea el carro del usuario (evita doble checkout simultáneo).
    2. Crea la Orden en estado PENDIENTE.
    3. Copia cada ítem a DetalleOrden CONGELANDO el precio actual.
    4. Calcula el total y "liquida" (vacía) el carro.
    5. Opcional: paga en la misma transacción. Si el pago falla por stock,
       el ROLLBACK deshace TODO: no se crea la orden y el carro queda intacto.
    El stock NO se toca en el checkout; solo al pasar a PAGADO.
    """
    with transaction.atomic():
        Carro.objects.get_or_create(usuario=usuario)
        carro = Carro.objects.select_for_update().get(usuario=usuario)
        items = list(carro.items.select_related("producto"))
        if not items:
            raise ValidationError({"detail": "El carro está vacío."})

        inactivos = [i.producto.nombre for i in items if not i.producto.activo]
        if inactivos:
            raise ValidationError({"detail": "Hay productos que ya no están a la venta.", "productos": inactivos})

        orden = Orden.objects.create(usuario=usuario, estado=Orden.Estado.PENDIENTE)
        detalles = [
            DetalleOrden(
                orden=orden,
                producto=item.producto,
                nombre_producto=item.producto.nombre,
                sku=item.producto.sku,
                precio_unitario=item.producto.precio,   # <- precio congelado
                cantidad=item.cantidad,
            )
            for item in items
        ]
        DetalleOrden.objects.bulk_create(detalles)
        orden.total = sum(d.subtotal for d in detalles)
        orden.save(update_fields=["total"])

        carro.items.all().delete()                   # el carro queda vacío y sigue activo
        logger.info("Checkout orden=%s usuario=%s total=%s", orden.pk, usuario.username, orden.total)

        if pagar_inmediatamente:
            _pagar(orden)
    return orden


# =============================================================================
# BLOQUE 2: PAGO - validación y descuento ATÓMICO de stock (-> PAGADO)
# =============================================================================
def _pagar(orden):
    """
    Debe llamarse dentro de transaction.atomic() con la orden ya bloqueada.
    1. Agrupa las cantidades pedidas por producto.
    2. SELECT ... FOR UPDATE de esos productos (ordenados por id).
    3. Si ALGÚN producto no alcanza -> StockInsuficiente -> ROLLBACK total
       (no se descuenta nada de ningún producto y la orden sigue PENDIENTE).
    4. Si todos alcanzan -> UPDATE stock = stock - cantidad y estado PAGADO.
    """
    pedido = defaultdict(int)
    for detalle in orden.detalles.all():
        pedido[detalle.producto_id] += detalle.cantidad

    productos = Producto.objects.select_for_update().filter(pk__in=pedido.keys()).order_by("pk")
    faltantes = [
        {"producto": p.nombre, "sku": p.sku, "solicitado": pedido[p.pk], "disponible": p.stock}
        for p in productos
        if p.stock < pedido[p.pk]
    ]
    if faltantes:
        logger.warning("Pago RECHAZADO orden=%s faltantes=%s", orden.pk, faltantes)
        raise StockInsuficiente({"detail": "Stock insuficiente: la transacción fue rechazada.", "faltantes": faltantes})

    for producto_id, cantidad in pedido.items():
        Producto.objects.filter(pk=producto_id).update(stock=F("stock") - cantidad)

    orden.estado = Orden.Estado.PAGADO
    orden.stock_descontado = True
    orden.pagada_en = timezone.now()
    orden.save(update_fields=["estado", "stock_descontado", "pagada_en", "actualizada"])
    logger.info("Orden %s PAGADA: stock descontado %s", orden.pk, dict(pedido))


def pagar_orden(orden_id, usuario):
    """Endpoint del CLIENTE: paga una orden propia que esté PENDIENTE."""
    with transaction.atomic():
        orden = Orden.objects.select_for_update().filter(pk=orden_id, usuario=usuario).first()
        if orden is None:
            raise NotFound("Orden no encontrada.")
        if not orden.puede_pasar_a(Orden.Estado.PAGADO):
            raise TransicionInvalida(f"La orden está {orden.estado}; solo se paga una orden PENDIENTE.")
        _pagar(orden)
    return orden


# =============================================================================
# BLOQUE 3: CANCELACIÓN - reposición automática de stock
# =============================================================================
def _reponer_stock(orden):
    """Devuelve al catálogo lo descontado (solo si realmente se descontó)."""
    if not orden.stock_descontado:
        return
    for detalle in orden.detalles.all():
        Producto.objects.filter(pk=detalle.producto_id).update(stock=F("stock") + detalle.cantidad)
    orden.stock_descontado = False
    logger.info("Orden %s CANCELADA: stock repuesto", orden.pk)


# =============================================================================
# BLOQUE 4: CAMBIO DE ESTADO (ADMIN) - PATCH /api/ordenes/{id}/estado/
# =============================================================================
def cambiar_estado(orden_id, nuevo_estado):
    """
    Valida la transición con Orden.TRANSICIONES y aplica sus efectos:
      -> PAGADO    : valida y descuenta stock (misma lógica que el cliente)
      -> CANCELADO : repone el stock si estaba descontado
      -> ENTREGADO : solo cambia el estado (el stock ya salió al pagar)
    """
    with transaction.atomic():
        orden = Orden.objects.select_for_update().filter(pk=orden_id).first()
        if orden is None:
            raise NotFound("Orden no encontrada.")
        if not orden.puede_pasar_a(nuevo_estado):
            raise TransicionInvalida(f"No se puede pasar de {orden.estado} a {nuevo_estado}.")

        if nuevo_estado == Orden.Estado.PAGADO:
            _pagar(orden)
            return orden
        if nuevo_estado == Orden.Estado.CANCELADO:
            _reponer_stock(orden)

        orden.estado = nuevo_estado
        orden.save(update_fields=["estado", "stock_descontado", "actualizada"])
    return orden
