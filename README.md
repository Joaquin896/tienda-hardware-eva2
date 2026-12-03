# Tienda de Hardware y Componentes PC — API REST (EVA-2 Desarrollo Backend)

Proyecto 1 (Retail). Backend con **Django REST Framework + PostgreSQL**, autenticación **JWT con claim de rol**,
**carro de compras persistente**, **checkout con control transaccional de stock**, **django-filter** y **Swagger/OpenAPI**.

**Alumno:** Joaquin Alfredo Figueroa Aguilera · **Sección:** IEC-N4-C1 · **Año:** 2026

| | |
|---|---|
| Demo en AWS | Tienda (frontend): http://184.194.147.128/tienda/ · Swagger: http://184.194.147.128/api/docs/ (disponible mientras el Learner Lab está iniciado) |
| Usuarios demo | `admin_ti` (Administrador de TI) · `cliente1`, `cliente2` (Cliente). Contraseñas en AWS SSM `/tienda/seed_*_password` |
| Proyecto Django | `tienda_hardware` |
| Apps | `usuarios` (rol + JWT) · `catalogo` (categorías/productos) · `carro` (carro persistente) · `ordenes` (checkout, pago, estados) |
| Base de datos | PostgreSQL (`django.db.backends.postgresql`); en AWS: Amazon RDS con TLS `verify-full` |
| Documentación | `/api/docs/` (Swagger) · `/api/redoc/` · `/api/schema/` |
| Frontend web | `/tienda/`: HTML + JavaScript (sin frameworks) que consume **la misma API** con JWT: catálogo con filtros, carro, checkout, pago, órdenes, panel ADMIN, estado del sistema y monitor de peticiones |
| Salud | `GET /api/salud/` (público): ejecuta `SELECT version()` en PostgreSQL y devuelve versión, latencia y conteos |
| Footer alumno | `templates/_footer.html` (inicio, tienda, Swagger, API navegable y admin) |

## Frontend (`/tienda/`)

Página única en `templates/tienda/` (`app.html` + `tienda.css` + `tienda.js`). No accede a la base de datos:
todo lo hace con `fetch()` contra la API y el header `Authorization: Bearer <access>`.

| Sección | Qué demuestra | Endpoints que usa |
|---|---|---|
| Catálogo | Lectura pública, django-filter, búsqueda, orden y paginación (muestra la URL consultada) | `GET /api/productos/?…`, `GET /api/categorias/` |
| Ingresar / JWT | Login, registro, claims `rol`/`username`/`es_admin`, renovación automática con refresh, logout con lista negra | `/api/auth/login/`, `/refresh/`, `/registro/`, `/logout/` |
| Carro | Carro persistente en PostgreSQL (sobrevive al logout), cambiar cantidades, vaciar | `/api/carro/`, `/api/carro/items/{id}/` |
| Mis órdenes | Checkout con precio congelado, pago transaccional, error 409 con detalle de stock | `/api/ordenes/checkout/`, `/api/ordenes/{id}/pagar/`, `/api/mis-ordenes/` |
| Administración (ADMIN) | KPIs, cambio de estados, inventario (precio/stock/activo), alta de productos y categorías | `/api/ordenes/`, `/api/ordenes/{id}/estado/`, `/api/productos/`, `/api/categorias/` |
| Estado del sistema | Salud de API + PostgreSQL y pruebas en vivo de permisos (401/403, token adulterado) | `/api/salud/` y otros |

El botón **Monitor API** lista cada petición real (método, ruta, status y tiempo) con su respuesta JSON.

## Modelo de datos

```
Usuario (rol: CLIENTE | ADMIN) 1 ── 1 Carro 1 ── N ItemCarro N ── 1 Producto N ── 1 Categoria
Usuario 1 ── N Orden (estado: PENDIENTE | PAGADO | ENTREGADO | CANCELADO) 1 ── N DetalleOrden N ── 1 Producto
```

* **CHOICES**: `Usuario.Rol` y `Orden.Estado` (`TextChoices`).
* **Precio congelado**: `DetalleOrden.precio_unitario` se copia en el checkout.
* **Integridad**: FK con `PROTECT`, `UNIQUE(carro, producto)`, `CHECK stock >= 0`, `CHECK precio >= 0`.

## Matriz de roles y permisos

| Rol | Endpoints |
|---|---|
| Público | `GET /api/productos/`, `GET /api/categorias/`, `GET /api/salud/`, `POST /api/auth/login/`, `POST /api/auth/registro/` |
| Cliente (JWT) | `GET/POST/DELETE /api/carro/`, `PATCH/DELETE /api/carro/items/{id}/`, `POST /api/ordenes/checkout/`, `POST /api/ordenes/{id}/pagar/`, `GET /api/mis-ordenes/` |
| Administrador de TI (claim `rol=ADMIN`) | `POST/PUT/PATCH/DELETE /api/productos/` y `/api/categorias/`, `GET /api/ordenes/`, `PATCH /api/ordenes/{id}/estado/` |

## Ciclo de la orden y stock

```
carro (ACTIVO) --checkout--> PENDIENTE --pagar--> PAGADO --admin--> ENTREGADO
                                 └──────admin──────┴──────admin──> CANCELADO
```

* Agregar al carro **no** descuenta stock.
* `PAGADO`: `transaction.atomic()` + `select_for_update()` sobre los productos; si alguno no alcanza → **409** y rollback total.
* `CANCELADO` desde `PAGADO`: repone el stock (`F('stock') + cantidad`). Lógica en `ordenes/services.py`.

## Filtros (django-filter)

`/api/productos/?categoria=1&categoria_nombre=procesadores&marca=amd&precio_min=100000&precio_max=300000&disponible=true&search=ryzen&ordering=-precio`
`/api/mis-ordenes/?estado=PAGADO&desde=2026-12-01&hasta=2026-12-31` · `/api/ordenes/?usuario=cliente1&total_min=100000`

## Ejecutar en local

```bash
python -m venv .venv && .venv\Scripts\activate      # Windows
pip install -r requirements.txt
copy .env.example .env                               # completar credenciales de PostgreSQL
python manage.py migrate
python manage.py cargar_demo                         # usuarios admin_ti / cliente1 / cliente2 + catálogo
python manage.py runserver
python manage.py test                                # 30 pruebas sobre PostgreSQL
```

## Despliegue en AWS (CloudShell)

```bash
git clone https://github.com/Joaquin896/tienda-hardware-eva2.git
bash tienda-hardware-eva2/deploy/aws_desplegar.sh      # SG, SSM, IP elástica, EC2 + BD en RDS
bash tienda-hardware-eva2/deploy/aws_redesplegar.sh    # publicar cambios nuevos (SSM Run Command)
```

## Prueba rápida con curl

```bash
TOKEN=$(curl -s -X POST http://HOST/api/auth/login/ -H "Content-Type: application/json" \
  -d '{"username":"cliente1","password":"..."}' | python -c "import sys,json;print(json.load(sys.stdin)['access'])")
curl -X POST http://HOST/api/carro/ -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"producto":1,"cantidad":2}'
curl -X POST http://HOST/api/ordenes/checkout/ -H "Authorization: Bearer $TOKEN"
curl -X POST http://HOST/api/ordenes/1/pagar/ -H "Authorization: Bearer $TOKEN"
```
