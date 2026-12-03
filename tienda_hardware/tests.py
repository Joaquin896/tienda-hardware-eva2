"""
===============================================================================
 tienda_hardware/tests.py - Pruebas de las vistas HTML y del endpoint de salud
-------------------------------------------------------------------------------
 - El frontend /tienda/ responde 200, incluye su JS y muestra el footer.
 - /api/salud/ es público y confirma que la base de datos es PostgreSQL.
===============================================================================
"""
from django.conf import settings
from django.test import TestCase
from rest_framework.test import APIClient


class FrontendYSaludTests(TestCase):
    def test_frontend_tienda_con_footer_del_alumno(self):
        resp = self.client.get("/tienda/")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn('id="footer-alumno"', html)
        self.assertIn(settings.ALUMNO["nombre"], html)
        self.assertIn("/api/auth/login/", html)      # el JS consume la API real

    def test_inicio_enlaza_al_frontend(self):
        self.assertContains(self.client.get("/"), "/tienda/")

    def test_salud_publica_confirma_postgresql(self):
        resp = APIClient().get("/api/salud/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["estado"], "ok")
        self.assertEqual(resp.data["base_datos"]["motor"], "postgresql")
        self.assertIn("PostgreSQL", resp.data["base_datos"]["version"])
