"""
===============================================================================
 ordenes/views.py - Endpoints de órdenes
-------------------------------------------------------------------------------
 CLIENTE (IsAuthenticated):
   POST  /api/ordenes/checkout/        -> carro -> Orden PENDIENTE (precios congelados)
   POST  /api/ordenes/{id}/pagar/      -> valida y descuenta stock -> PAGADO
   GET   /api/mis-ordenes/             -> historial propio (con filtros)
 ADMINISTRADOR (EsAdministrador):
   GET   /api/ordenes/                 -> todas las órdenes (con filtros)
   PATCH /api/ordenes/{id}/estado/     -> PAGADO / ENTREGADO / CANCELADO
 Las vistas solo validan la entrada y delegan en ordenes/services.py.
===============================================================================
"""
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from usuarios.permissions import EsAdministrador

from . import services
from .filters import OrdenFilter
from .models import Orden
from .serializers import CambiarEstadoSerializer, CheckoutSerializer, OrdenSerializer

ORDENES_CON_DETALLE = Orden.objects.select_related("usuario").prefetch_related("detalles")


class CheckoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=CheckoutSerializer,
        responses={201: OrdenSerializer, 400: OpenApiResponse(description="Carro vacío"),
                   409: OpenApiResponse(description="Stock insuficiente (si pagar=true)")},
        summary="Checkout: generar la orden desde el carro",
    )
    def post(self, request):
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        orden = services.checkout(request.user, pagar_inmediatamente=serializer.validated_data["pagar"])
        return Response(OrdenSerializer(ORDENES_CON_DETALLE.get(pk=orden.pk)).data, status=status.HTTP_201_CREATED)


class PagarOrdenView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses={200: OrdenSerializer, 409: OpenApiResponse(description="Stock insuficiente o la orden no está PENDIENTE")},
        summary="Pagar una orden propia (descuenta stock)",
    )
    def post(self, request, pk):
        orden = services.pagar_orden(pk, request.user)
        return Response(OrdenSerializer(ORDENES_CON_DETALLE.get(pk=orden.pk)).data)


class MisOrdenesViewSet(viewsets.ReadOnlyModelViewSet):
    """Historial de compras del cliente autenticado (solo las suyas)."""

    serializer_class = OrdenSerializer
    permission_classes = [IsAuthenticated]
    filterset_class = OrdenFilter
    ordering_fields = ["creada", "total"]

    def get_queryset(self):
        # Al generar el esquema Swagger no hay usuario real: se retorna vacío.
        if getattr(self, "swagger_fake_view", False):
            return Orden.objects.none()
        return ORDENES_CON_DETALLE.filter(usuario=self.request.user)


class OrdenAdminViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Gestión de órdenes para el Administrador de TI."""

    serializer_class = OrdenSerializer
    permission_classes = [EsAdministrador]
    filterset_class = OrdenFilter
    search_fields = ["usuario__username", "codigo"]
    ordering_fields = ["creada", "total", "estado"]

    def get_queryset(self):
        return ORDENES_CON_DETALLE.all()

    @extend_schema(
        request=CambiarEstadoSerializer,
        responses={200: OrdenSerializer, 409: OpenApiResponse(description="Transición inválida o stock insuficiente")},
        summary="Cambiar estado de una orden (ADMIN)",
    )
    @action(detail=True, methods=["patch"], url_path="estado")
    def estado(self, request, pk=None):
        serializer = CambiarEstadoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        orden = services.cambiar_estado(pk, serializer.validated_data["estado"])
        return Response(OrdenSerializer(ORDENES_CON_DETALLE.get(pk=orden.pk)).data)
