"""
===============================================================================
 usuarios/serializers.py - Login JWT con claim de rol, registro y perfil
===============================================================================
"""
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import Usuario


class TokenConRolSerializer(TokenObtainPairSerializer):
    """
    ---------------------------------------------------------------------------
    LOGIN JWT CON CLAIMS PERSONALIZADOS
    ---------------------------------------------------------------------------
    1) validate() (heredado) comprueba username/password contra la BD.
    2) get_token() crea el RefreshToken del usuario; aquí se le agregan los
       claims propios. El access token se DERIVA del refresh, por lo que
       hereda los mismos claims.
    3) Además de los tokens, la respuesta incluye el rol en texto plano para
       que el frontend no tenga que decodificar el JWT.
    El token queda firmado (HS256) con SECRET_KEY: si alguien edita el claim
    "rol" en el cliente, la firma deja de coincidir y DRF lo rechaza (401).
    ---------------------------------------------------------------------------
    """

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["rol"] = user.rol                 # CLIENTE | ADMIN
        token["username"] = user.username
        token["es_admin"] = user.es_admin
        return token

    def validate(self, attrs):
        data = super().validate(attrs)          # {"refresh": "...", "access": "..."}
        data["usuario"] = {
            "id": self.user.id,
            "username": self.user.username,
            "rol": self.user.rol,
        }
        return data


class RegistroSerializer(serializers.ModelSerializer):
    """
    Registro público de CLIENTES. El rol NO se recibe del request: siempre
    se fuerza a CLIENTE (así nadie puede auto-registrarse como ADMIN).
    La contraseña se valida con los validadores de Django y se guarda con
    hash (create_user llama a set_password).
    """

    password = serializers.CharField(write_only=True, validators=[validate_password])

    class Meta:
        model = Usuario
        fields = ["id", "username", "email", "first_name", "last_name", "password", "rol"]
        read_only_fields = ["id", "rol"]

    def create(self, validated_data):
        return Usuario.objects.create_user(rol=Usuario.Rol.CLIENTE, **validated_data)


class PerfilSerializer(serializers.ModelSerializer):
    """Datos del usuario autenticado (GET /api/auth/perfil/)."""

    class Meta:
        model = Usuario
        fields = ["id", "username", "email", "first_name", "last_name", "rol"]
        read_only_fields = fields


class LogoutSerializer(serializers.Serializer):
    """Recibe el refresh token que se va a invalidar (lista negra)."""

    refresh = serializers.CharField()
