"""
===============================================================================
 cargar_demo - Carga datos de demostración (idempotente: se puede repetir)
-------------------------------------------------------------------------------
   python manage.py cargar_demo
 Crea:
   * Usuario "admin_ti"  (rol ADMIN)   contraseña = variable SEED_ADMIN_PASSWORD
   * Usuario "cliente1" y "cliente2" (rol CLIENTE) = variable SEED_CLIENTE_PASSWORD
   * 4 categorías y 10 productos de hardware con stock.
 Las contraseñas NO están en el código: se leen del entorno (.env).
===============================================================================
"""
import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalogo.models import Categoria, Producto
from usuarios.models import Usuario

CATEGORIAS = {
    "Procesadores": "CPUs de escritorio AMD e Intel",
    "Tarjetas de Video": "GPUs para gaming y trabajo",
    "Memoria RAM": "Módulos DDR4 y DDR5",
    "Almacenamiento": "SSD NVMe y SATA",
}

# (categoría, nombre, marca, sku, precio CLP, stock)
PRODUCTOS = [
    ("Procesadores", "Ryzen 5 7600", "AMD", "CPU-AMD-7600", 189990, 15),
    ("Procesadores", "Ryzen 7 7800X3D", "AMD", "CPU-AMD-7800X3D", 429990, 5),
    ("Procesadores", "Core i5-14600K", "Intel", "CPU-INT-14600K", 299990, 8),
    ("Tarjetas de Video", "GeForce RTX 4060 8GB", "NVIDIA", "GPU-NV-4060", 329990, 6),
    ("Tarjetas de Video", "GeForce RTX 4070 Super 12GB", "NVIDIA", "GPU-NV-4070S", 649990, 3),
    ("Tarjetas de Video", "Radeon RX 7800 XT 16GB", "AMD", "GPU-AMD-7800XT", 549990, 2),
    ("Memoria RAM", "Fury Beast 16GB DDR5 5600", "Kingston", "RAM-KIN-16D5", 54990, 30),
    ("Memoria RAM", "Vengeance 32GB (2x16) DDR5 6000", "Corsair", "RAM-COR-32D5", 119990, 12),
    ("Almacenamiento", "SSD 990 EVO 1TB NVMe", "Samsung", "SSD-SAM-990-1T", 89990, 20),
    ("Almacenamiento", "SSD SN580 2TB NVMe", "WD", "SSD-WD-580-2T", 139990, 1),
]


class Command(BaseCommand):
    help = "Carga usuarios, categorías y productos de demostración."

    @transaction.atomic
    def handle(self, *args, **options):
        pass_admin = os.getenv("SEED_ADMIN_PASSWORD")
        pass_cliente = os.getenv("SEED_CLIENTE_PASSWORD")
        if not pass_admin or not pass_cliente:
            raise CommandError("Defina SEED_ADMIN_PASSWORD y SEED_CLIENTE_PASSWORD en el .env")

        # --- Usuarios (update_or_create -> no duplica si se ejecuta de nuevo)
        cuentas = [
            ("admin_ti", Usuario.Rol.ADMIN, pass_admin, "Administrador", "TI"),
            ("cliente1", Usuario.Rol.CLIENTE, pass_cliente, "Camila", "Rojas"),
            ("cliente2", Usuario.Rol.CLIENTE, pass_cliente, "Diego", "Muñoz"),
        ]
        for username, rol, password, nombre, apellido in cuentas:
            user, _ = Usuario.objects.update_or_create(
                username=username,
                defaults={"rol": rol, "first_name": nombre, "last_name": apellido, "email": f"{username}@tienda.local"},
            )
            user.set_password(password)
            user.save()  # la señal post_save ya creó su carro

        # --- Catálogo
        categorias = {
            nombre: Categoria.objects.update_or_create(nombre=nombre, defaults={"descripcion": desc})[0]
            for nombre, desc in CATEGORIAS.items()
        }
        for cat, nombre, marca, sku, precio, stock in PRODUCTOS:
            Producto.objects.update_or_create(
                sku=sku,
                defaults={"categoria": categorias[cat], "nombre": nombre, "marca": marca,
                          "precio": precio, "stock": stock, "descripcion": f"{marca} {nombre}", "activo": True},
            )
        self.stdout.write(self.style.SUCCESS(
            f"Demo cargada: {Usuario.objects.count()} usuarios, {Categoria.objects.count()} categorías, "
            f"{Producto.objects.count()} productos."
        ))
