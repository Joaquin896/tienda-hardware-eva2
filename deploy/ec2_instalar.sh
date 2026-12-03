#!/bin/bash
# =============================================================================
# ec2_instalar.sh - Instala / actualiza la API en la EC2 (Ubuntu 24.04)
# -----------------------------------------------------------------------------
# Lo ejecuta el User data al crear la instancia y también deploy/aws_redesplegar.sh.
# Variables requeridas:
#   DB_HOST          endpoint de Amazon RDS (PostgreSQL)
#   RDS_MASTER_USER  usuario maestro de RDS (solo para crear la BD y el rol)
#   PUBLIC_IP        IP elástica de la EC2 (ALLOWED_HOSTS / CSRF)
# Los secretos se leen de SSM Parameter Store con el rol IAM de la instancia
# (LabInstanceProfile): no quedan en el repositorio ni en el User data.
# Es idempotente: se puede ejecutar varias veces.
# =============================================================================
set -euo pipefail
exec > >(tee -a /var/log/tienda-setup.log) 2>&1
echo "== $(date -Is) instalación de la API Tienda de Hardware"
: "${DB_HOST:?}" "${RDS_MASTER_USER:?}" "${PUBLIC_IP:?}"
REGION="${AWS_REGION:-us-east-1}"
APP_DIR=/opt/tienda
export DEBIAN_FRONTEND=noninteractive HOME="${HOME:-/root}" PATH="$PATH:/snap/bin"

# --- 1. Paquetes del sistema ----------------------------------------------------
apt-get update -y
apt-get install -y python3-venv python3-pip nginx git curl postgresql-client
command -v aws >/dev/null || snap install aws-cli --classic
timedatectl set-timezone America/Santiago || true
id tienda &>/dev/null || useradd --system --shell /usr/sbin/nologin --home-dir "$APP_DIR" tienda

# --- 2. Secretos desde SSM Parameter Store --------------------------------------
param() { aws ssm get-parameter --region "$REGION" --with-decryption --name "$1" --query Parameter.Value --output text; }
RDS_MASTER_PASSWORD=$(param "${RDS_MASTER_PARAM:-/tienda/rds_master_password}")
DB_PASSWORD=$(param /tienda/db_password)
SECRET_KEY=$(param /tienda/django_secret_key)
SEED_ADMIN=$(param /tienda/seed_admin_password)
SEED_CLIENTE=$(param /tienda/seed_cliente_password)
ALUMNO_NOMBRE=$(param /tienda/alumno_nombre)
ALUMNO_SECCION=$(param /tienda/alumno_seccion)
ALUMNO_ANIO=$(param /tienda/alumno_anio)

# --- 3. Certificado de la CA de RDS (TLS verify-full) ---------------------------
mkdir -p /etc/tienda
curl -fsSL https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem -o /etc/tienda/rds-ca.pem
chmod 644 /etc/tienda/rds-ca.pem

# --- 4. Base de datos y rol propios dentro de la instancia RDS ------------------
#   Rol tienda_app (dueño de la BD tienda_hardware, con CREATEDB para tests).
export PGPASSWORD="$RDS_MASTER_PASSWORD" PGSSLMODE=verify-full PGSSLROOTCERT=/etc/tienda/rds-ca.pem
PSQL=(psql -h "$DB_HOST" -U "$RDS_MASTER_USER" -d postgres -v ON_ERROR_STOP=1 -tA)
if [ -z "$("${PSQL[@]}" -c "select 1 from pg_roles where rolname='tienda_app'")" ]; then
  "${PSQL[@]}" -c "CREATE ROLE tienda_app LOGIN CREATEDB PASSWORD '${DB_PASSWORD}'"
else
  "${PSQL[@]}" -c "ALTER ROLE tienda_app LOGIN CREATEDB PASSWORD '${DB_PASSWORD}'"
fi
"${PSQL[@]}" -c "GRANT tienda_app TO \"${RDS_MASTER_USER}\"" >/dev/null
[ -n "$("${PSQL[@]}" -c "select 1 from pg_database where datname='tienda_hardware'")" ] || \
  "${PSQL[@]}" -c "CREATE DATABASE tienda_hardware OWNER tienda_app"
unset PGPASSWORD

# --- 5. Variables de entorno de Django ------------------------------------------
umask 077
cat > "$APP_DIR/.env" <<ENV
DJANGO_SECRET_KEY=${SECRET_KEY}
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=${PUBLIC_IP},localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=http://${PUBLIC_IP}
DB_NAME=tienda_hardware
DB_USER=tienda_app
DB_PASSWORD=${DB_PASSWORD}
DB_HOST=${DB_HOST}
DB_PORT=5432
DB_SSLMODE=verify-full
DB_SSLROOTCERT=/etc/tienda/rds-ca.pem
ALUMNO_NOMBRE="${ALUMNO_NOMBRE}"
ALUMNO_SECCION="${ALUMNO_SECCION}"
ALUMNO_ANIO=${ALUMNO_ANIO}
SEED_ADMIN_PASSWORD=${SEED_ADMIN}
SEED_CLIENTE_PASSWORD=${SEED_CLIENTE}
ENV
umask 022

# --- 6. Entorno Python, migraciones, estáticos y datos demo ---------------------
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install --quiet --upgrade pip
"$APP_DIR/venv/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
cd "$APP_DIR"
PY="$APP_DIR/venv/bin/python"
$PY manage.py migrate --noinput
$PY manage.py collectstatic --noinput
$PY manage.py cargar_demo
chown -R tienda:www-data "$APP_DIR"
chmod 600 "$APP_DIR/.env"

# --- 7. Gunicorn (systemd) + Nginx (proxy inverso en el puerto 80) --------------
install -m 644 "$APP_DIR/deploy/tienda.service" /etc/systemd/system/tienda.service
install -m 644 "$APP_DIR/deploy/nginx-tienda.conf" /etc/nginx/sites-available/tienda
ln -sf /etc/nginx/sites-available/tienda /etc/nginx/sites-enabled/tienda
rm -f /etc/nginx/sites-enabled/default
systemctl daemon-reload
systemctl enable --now tienda nginx
systemctl restart tienda
nginx -t && systemctl reload nginx

sleep 3
curl -fsS -o /dev/null -w "GET /api/productos/ -> HTTP %{http_code}\n" http://127.0.0.1/api/productos/
echo "== $(date -Is) API lista en http://${PUBLIC_IP}/"
