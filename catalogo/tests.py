"""
===============================================================================
 Pruebas del catálogo público y de los filtros django-filter.
===============================================================================
"""
from rest_framework.test import APITestCase

from .models import Categoria, Producto


class CatalogoFiltrosTests(APITestCase):
    def setUp(self):
        cpu = Categoria.objects.create(nombre="Procesadores")
        gpu = Categoria.objects.create(nombre="Tarjetas de Video")
        Producto.objects.create(categoria=cpu, nombre="Ryzen 5", marca="AMD", sku="A1", precio=150000, stock=3)
        Producto.objects.create(categoria=cpu, nombre="Core i5", marca="Intel", sku="I1", precio=250000, stock=0)
        Producto.objects.create(categoria=gpu, nombre="RTX 4060", marca="NVIDIA", sku="N1", precio=330000, stock=2)
        Producto.objects.create(categoria=gpu, nombre="Oculto", marca="NVIDIA", sku="N2", precio=1, stock=1, activo=False)
        self.cpu = cpu

    def skus(self, url):
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        return sorted(p["sku"] for p in resp.data["results"])

    def test_catalogo_es_publico_y_oculta_inactivos(self):
        self.assertEqual(self.skus("/api/productos/"), ["A1", "I1", "N1"])
        self.assertEqual(self.client.get("/api/categorias/").status_code, 200)

    def test_filtros(self):
        self.assertEqual(self.skus(f"/api/productos/?categoria={self.cpu.id}"), ["A1", "I1"])
        self.assertEqual(self.skus("/api/productos/?categoria_nombre=tarjetas de video"), ["N1"])
        self.assertEqual(self.skus("/api/productos/?precio_min=200000&precio_max=300000"), ["I1"])
        self.assertEqual(self.skus("/api/productos/?marca=amd"), ["A1"])
        self.assertEqual(self.skus("/api/productos/?disponible=true"), ["A1", "N1"])
        self.assertEqual(self.skus("/api/productos/?search=rtx"), ["N1"])

    def test_anonimo_no_puede_crear_producto(self):
        resp = self.client.post("/api/productos/", {"nombre": "X"}, format="json")
        self.assertEqual(resp.status_code, 401)
