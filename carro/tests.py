"""
===============================================================================
 Pruebas del carro persistente: relación 1 a 1, duplicados, persistencia
 después del logout y desde "otro dispositivo" (un cliente HTTP nuevo).
===============================================================================
"""
from rest_framework.test import APIClient, APITestCase

from catalogo.models import Categoria, Producto
from usuarios.models import Usuario

from .models import Carro

CLAVE = "ClaveSegura#2026"


class CarroPersistenteTests(APITestCase):
    def setUp(self):
        self.user = Usuario.objects.create_user(username="ana", password=CLAVE)
        cat = Categoria.objects.create(nombre="RAM")
        self.ram = Producto.objects.create(categoria=cat, nombre="16GB", marca="Kingston", sku="R1", precio=50000, stock=10)

    def autenticar(self, client):
        tokens = client.post("/api/auth/login/", {"username": "ana", "password": CLAVE}, format="json").data
        client.credentials(HTTP_AUTHORIZATION="Bearer " + tokens["access"])
        return tokens

    def test_senal_crea_un_carro_por_usuario(self):
        self.assertEqual(Carro.objects.filter(usuario=self.user).count(), 1)

    def test_agregar_mismo_producto_suma_cantidad_sin_duplicar(self):
        self.autenticar(self.client)
        self.client.post("/api/carro/", {"producto": self.ram.id, "cantidad": 2}, format="json")
        resp = self.client.post("/api/carro/", {"producto": self.ram.id, "cantidad": 3}, format="json")
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(len(resp.data["items"]), 1)
        self.assertEqual(resp.data["items"][0]["cantidad"], 5)
        self.ram.refresh_from_db()
        self.assertEqual(self.ram.stock, 10)  # agregar al carro NO descuenta stock

    def test_items_persisten_tras_logout_y_en_otro_dispositivo(self):
        tokens = self.autenticar(self.client)
        self.client.post("/api/carro/", {"producto": self.ram.id, "cantidad": 2}, format="json")
        self.client.post("/api/auth/logout/", {"refresh": tokens["refresh"]}, format="json")
        self.client.credentials()  # "cierra sesión" en este dispositivo

        otro_dispositivo = APIClient()
        self.autenticar(otro_dispositivo)
        resp = otro_dispositivo.get("/api/carro/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["items"][0]["cantidad"], 2)
        self.assertEqual(resp.data["total"], "100000")

    def test_modificar_y_eliminar_item(self):
        self.autenticar(self.client)
        item_id = self.client.post("/api/carro/", {"producto": self.ram.id}, format="json").data["items"][0]["id"]
        resp = self.client.patch(f"/api/carro/items/{item_id}/", {"cantidad": 4}, format="json")
        self.assertEqual(resp.data["items"][0]["cantidad"], 4)
        resp = self.client.delete(f"/api/carro/items/{item_id}/")
        self.assertEqual(resp.data["items"], [])

    def test_no_permite_pedir_mas_que_el_stock_actual(self):
        self.autenticar(self.client)
        resp = self.client.post("/api/carro/", {"producto": self.ram.id, "cantidad": 11}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_no_puede_tocar_item_de_otro_usuario(self):
        otro = Usuario.objects.create_user(username="beto", password=CLAVE)
        item = otro.carro.items.create(producto=self.ram, cantidad=1)
        self.autenticar(self.client)
        self.assertEqual(self.client.delete(f"/api/carro/items/{item.id}/").status_code, 404)
