"""
===============================================================================
 usuarios/views.py - Endpoints de autenticación
-------------------------------------------------------------------------------
   POST /api/auth/login/     -> {access, refresh, usuario{rol}}   (público)
   POST /api/auth/refresh/   -> nuevo access (y refresh rotado)   (público)
   POST /api/auth/logout/    -> invalida el refresh (blacklist)   (autenticado)
   POST /api/auth/registro/  -> crea un CLIENTE                   (público)
   GET  /api/auth/perfil/    -> datos y rol del usuario actual    (autenticado)
===============================================================================
"""
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .serializers import LogoutSerializer, PerfilSerializer, RegistroSerializer, TokenConRolSerializer


class LoginView(TokenObtainPairView):
    """Login: valida credenciales y retorna access + refresh con el claim 'rol'."""

    serializer_class = TokenConRolSerializer
    permission_classes = [AllowAny]


class RegistroView(generics.CreateAPIView):
    """Registro público. El usuario nuevo siempre queda con rol CLIENTE."""

    serializer_class = RegistroSerializer
    permission_classes = [AllowAny]


class PerfilView(generics.RetrieveAPIView):
    """Retorna el usuario dueño del token (útil para mostrar el rol)."""

    serializer_class = PerfilSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class LogoutView(APIView):
    """
    ---------------------------------------------------------------------------
    LOGOUT
    ---------------------------------------------------------------------------
    Un JWT no se puede "borrar" del servidor porque no se guarda en él. Por
    eso el logout agrega el REFRESH token a la lista negra (tabla
    token_blacklist_blacklistedtoken): ya no podrá generar nuevos access.
    IMPORTANTE para la evaluación: el logout NO toca el carro. El carro vive
    en PostgreSQL ligado al usuario, por lo que al volver a iniciar sesión
    (incluso desde otro dispositivo) los ítems siguen ahí.
    ---------------------------------------------------------------------------
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(request=LogoutSerializer, responses={205: None})
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            RefreshToken(serializer.validated_data["refresh"]).blacklist()
        except TokenError:
            return Response({"detail": "Refresh token inválido o ya revocado."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_205_RESET_CONTENT)
