"""
===============================================================================
 usuarios/models.py - Usuario personalizado con ROL
-------------------------------------------------------------------------------
 Se extiende AbstractUser (que ya trae username, password con hash PBKDF2,
 email, is_staff, etc.) agregando el campo "rol" con CHOICES:
     CLIENTE -> compra productos (carro, checkout, mis órdenes)
     ADMIN   -> Administrador de TI (gestiona catálogo y estados de órdenes)
 Este rol se inserta como claim dentro del token JWT (ver serializers.py).
===============================================================================
"""
from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    # -------------------------------------------------------------------------
    # CHOICES del rol: TextChoices genera la lista (valor, etiqueta) y además
    # permite usar constantes como Usuario.Rol.ADMIN en el código.
    # -------------------------------------------------------------------------
    class Rol(models.TextChoices):
        CLIENTE = "CLIENTE", "Cliente"
        ADMIN = "ADMIN", "Administrador de TI"

    rol = models.CharField(
        max_length=10,
        choices=Rol.choices,
        default=Rol.CLIENTE,
        help_text="Rol del usuario. Viaja como claim 'rol' en el token JWT.",
    )

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    # -------------------------------------------------------------------------
    # Regla de consistencia: un superusuario siempre es ADMIN y todo ADMIN
    # puede entrar al panel /admin/ (is_staff=True).
    # -------------------------------------------------------------------------
    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.rol = self.Rol.ADMIN
        if self.rol == self.Rol.ADMIN:
            self.is_staff = True
        super().save(*args, **kwargs)

    @property
    def es_admin(self):
        return self.rol == self.Rol.ADMIN

    def __str__(self):
        return f"{self.username} ({self.get_rol_display()})"
