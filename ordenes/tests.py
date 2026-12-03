"""
===============================================================================
 Pruebas del ciclo transaccional: checkout, precio congelado, descuento de
 stock SOLO al pagar, rechazo por stock insuficiente y reposición al cancelar.
===============================================================================
"""
from rest_framework.test import APIClient, APITestCase

from catalogo.models import Categoria, Producto
from usuarios.models import Usuario

from .models import Orden

CLAVE = "ClaveSegura#2026"


def cliente_api(username):
    client = APIClient()
    access = client.post("/api/auth/login/", {"username": username, "password": CLAVE}, format="json").data["access"]
    client.credentials(HTTP_AUTHORIZATION="Bearer " + access)
    return client


class CicloOrdenTests(APITestCase):
    def setUp(self):
        Usuario.objects.create_user(username="ana", password=CLAVE)
        Usuario.objects.create_user(username="beto", password=CLAVE)
        Usuario.objects.create_user(username="jefe", password=CLAVE, rol=Usuario.Rol.ADMIN)
        cat = Categoria.objects.create(nombre="GPU")
        self.gpu = Producto.objects.create(categoria=cat, nombre="RTX", marca="NVIDIA", sku="G1", precio=300000, stock=2)
        self.ana = cliente_api("ana")
        self.beto = cliente_api("beto")
        self.admin = cliente_api("jefe")

    def comprar(self, client, cantidad):
        client.post("/api/carro/", {"producto": self.gpu.id, "cantidad": cantidad}, format="json")
        resp = client.post("/api/ordenes/checkout/", {}, format="json")
        self.assertEqual(resp.status_code, 201)
        return resp.data

    def stock(self):
        self.gpu.refresh_from_db()
        return self.gpu.stock

    def test_checkout_crea_orden_pendiente_congela_precio_y_vacia_carro(self):
        orden = self.comprar(self.ana, 2)
        self.assertEqual(orden["estado"], "PENDIENTE")
        self.assertEqual(orden["total"], "600000")
        self.assertEqual(self.stock(), 2)  # el checkout no descuenta
        self.assertEqual(self.ana.get("/api/carro/").data["items"], [])
        # El admin sube el precio: la orden histórica mantiene el precio congelado
        self.admin.patch(f"/api/productos/{self.gpu.id}/", {"precio": 999999}, format="json")
        detalle = self.ana.get(f"/api/mis-ordenes/{orden['id']}/").data["detalles"][0]
        self.assertEqual(detalle["precio_unitario"], "300000")

    def test_pagar_descuenta_stock(self):
        orden = self.comprar(self.ana, 2)
        resp = self.ana.post(f"/api/ordenes/{orden['id']}/pagar/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["estado"], "PAGADO")
        self.assertEqual(self.stock(), 0)

    def test_stock_insuficiente_rechaza_el_pago_sin_descontar(self):
        orden_ana = self.comprar(self.ana, 2)
        orden_beto = self.comprar(self.beto, 1)
        self.ana.post(f"/api/ordenes/{orden_ana['id']}/pagar/")  # se lleva las 2 unidades
        resp = self.beto.post(f"/api/ordenes/{orden_beto['id']}/pagar/")
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data["faltantes"][0]["disponible"], 0)
        self.assertEqual(Orden.objects.get(pk=orden_beto["id"]).estado, "PENDIENTE")
        self.assertEqual(self.stock(), 0)

    def test_checkout_con_pago_fallido_hace_rollback_total(self):
        self.ana.post("/api/carro/", {"producto": self.gpu.id, "cantidad": 2}, format="json")
        Producto.objects.filter(pk=self.gpu.pk).update(stock=1)  # alguien compró antes
        resp = self.ana.post("/api/ordenes/checkout/", {"pagar": True}, format="json")
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(Orden.objects.count(), 0)                         # no quedó orden
        self.assertEqual(len(self.ana.get("/api/carro/").data["items"]), 1)  # carro intacto

    def test_cancelar_orden_pagada_repone_stock(self):
        orden = self.comprar(self.ana, 2)
        self.ana.post(f"/api/ordenes/{orden['id']}/pagar/")
        resp = self.admin.patch(f"/api/ordenes/{orden['id']}/estado/", {"estado": "CANCELADO"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.stock(), 2)
        self.assertFalse(resp.data["stock_descontado"])

    def test_cancelar_orden_pendiente_no_altera_stock(self):
        orden = self.comprar(self.ana, 1)
        self.admin.patch(f"/api/ordenes/{orden['id']}/estado/", {"estado": "CANCELADO"}, format="json")
        self.assertEqual(self.stock(), 2)

    def test_transiciones_invalidas(self):
        orden = self.comprar(self.ana, 1)
        url = f"/api/ordenes/{orden['id']}/estado/"
        self.assertEqual(self.admin.patch(url, {"estado": "ENTREGADO"}, format="json").status_code, 409)
        self.admin.patch(url, {"estado": "PAGADO"}, format="json")
        self.assertEqual(self.stock(), 1)
        self.assertEqual(self.admin.patch(url, {"estado": "ENTREGADO"}, format="json").status_code, 200)
        self.assertEqual(self.admin.patch(url, {"estado": "CANCELADO"}, format="json").status_code, 409)

    def test_cliente_no_puede_cambiar_estado_ni_ver_ordenes_ajenas(self):
        orden = self.comprar(self.ana, 1)
        self.assertEqual(self.ana.patch(f"/api/ordenes/{orden['id']}/estado/", {"estado": "CANCELADO"}, format="json").status_code, 403)
        self.assertEqual(self.beto.get(f"/api/mis-ordenes/{orden['id']}/").status_code, 404)
        self.assertEqual(self.beto.post(f"/api/ordenes/{orden['id']}/pagar/").status_code, 404)

    def test_filtro_por_estado(self):
        o1 = self.comprar(self.ana, 1)
        self.comprar(self.ana, 1)
        self.ana.post(f"/api/ordenes/{o1['id']}/pagar/")
        resp = self.ana.get("/api/mis-ordenes/?estado=PAGADO")
        self.assertEqual([o["id"] for o in resp.data["results"]], [o1["id"]])

    def test_carro_vacio_no_hace_checkout(self):
        self.assertEqual(self.ana.post("/api/ordenes/checkout/", {}, format="json").status_code, 400)


class VistasHTMLTests(APITestCase):
    def test_footer_en_inicio_y_swagger(self):
        for url in ["/", "/api/docs/"]:
            html = self.client.get(url).content.decode()
            self.assertIn("footer-alumno", html, url)
        self.assertEqual(self.client.get("/api/schema/").status_code, 200)
