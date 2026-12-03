"""
===============================================================================
 Pruebas de autenticación JWT, claims de rol y permisos por rol.
 Ejecutar:  python manage.py test   (crea una BD de prueba en PostgreSQL)
===============================================================================
"""
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from catalogo.models import Categoria
from usuarios.models import Usuario

CLAVE = "ClaveSegura#2026"


def crear_usuario(username, rol=Usuario.Rol.CLIENTE):
    return Usuario.objects.create_user(username=username, password=CLAVE, rol=rol)


def login(client, username):
    resp = client.post("/api/auth/login/", {"username": username, "password": CLAVE}, format="json")
    return resp


class JWTTests(APITestCase):
    def setUp(self):
        self.cliente = crear_usuario("cliente")
        self.admin = crear_usuario("jefe", Usuario.Rol.ADMIN)

    def test_login_retorna_access_refresh_y_claim_rol(self):
        resp = login(self.client, "cliente")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("access", resp.data)
        self.assertIn("refresh", resp.data)
        self.assertEqual(AccessToken(resp.data["access"])["rol"], "CLIENTE")
        self.assertEqual(AccessToken(login(self.client, "jefe").data["access"])["rol"], "ADMIN")

    def test_registro_siempre_crea_cliente(self):
        resp = self.client.post("/api/auth/registro/", {"username": "nuevo", "password": CLAVE, "rol": "ADMIN"}, format="json")
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(Usuario.objects.get(username="nuevo").rol, Usuario.Rol.CLIENTE)

    def test_admin_siempre_es_staff(self):
        self.assertTrue(self.admin.is_staff)

    def test_cliente_no_puede_crear_categoria_y_admin_si(self):
        datos = {"nombre": "Placas Madre"}
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + login(self.client, "cliente").data["access"])
        self.assertEqual(self.client.post("/api/categorias/", datos, format="json").status_code, 403)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + login(self.client, "jefe").data["access"])
        self.assertEqual(self.client.post("/api/categorias/", datos, format="json").status_code, 201)
        self.assertTrue(Categoria.objects.filter(nombre="Placas Madre").exists())

    def test_sin_token_no_accede_al_carro(self):
        self.assertEqual(self.client.get("/api/carro/").status_code, 401)

    def test_token_adulterado_es_rechazado(self):
        access = login(self.client, "cliente").data["access"]
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + access[:-3] + "abc")
        self.assertEqual(self.client.get("/api/carro/").status_code, 401)

    def test_logout_invalida_refresh(self):
        tokens = login(self.client, "cliente").data
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + tokens["access"])
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh": tokens["refresh"]}, format="json").status_code, 205)
        resp = self.client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(resp.status_code, 401)
