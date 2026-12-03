"""
===============================================================================
 carro/signals.py - Señal post_save: crear el carro de cada usuario nuevo
-------------------------------------------------------------------------------
 Django emite "post_save" cada vez que se guarda un Usuario. Cuando
 created=True (INSERT, no UPDATE) se crea su Carro vacío, garantizando la
 relación 1 a 1 Usuario-Carro desde el primer momento (registro, admin o
 createsuperuser). get_or_create evita duplicados si la señal se repitiera.
===============================================================================
"""
from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Carro


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def crear_carro_para_usuario_nuevo(sender, instance, created, **kwargs):
    if created:
        Carro.objects.get_or_create(usuario=instance)
