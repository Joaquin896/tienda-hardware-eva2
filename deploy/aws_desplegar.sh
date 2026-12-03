#!/bin/bash
# =============================================================================
# aws_desplegar.sh - Crea la infraestructura en AWS y publica la API.
# Se ejecuta en AWS CloudShell (us-east-1):
#
#   git clone https://github.com/Joaquin896/tienda-hardware-eva2.git
#   bash tienda-hardware-eva2/deploy/aws_desplegar.sh
#
# Arquitectura:
#   Internet --HTTP:80--> EC2 Ubuntu (Nginx -> Gunicorn -> Django/DRF)
#                              |  TLS verify-full, puerto 5432
#                              v
#                         Amazon RDS PostgreSQL 16 "tienda-db" (privada, cifrada).
#                         Base tienda_hardware y rol propio tienda_app.
# Secretos en SSM Parameter Store (SecureString). Idempotente.
# =============================================================================
set -euo pipefail
export AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
REPO_URL="${REPO_URL:-https://github.com/Joaquin896/tienda-hardware-eva2.git}"
DB_ID="${DB_ID:-tienda-db}"
RDS_MASTER_PARAM="${RDS_MASTER_PARAM:-/tienda/rds_master_password}"
NOMBRE=tienda-hardware-eva2
log() { echo -e "\n\033[1;32m==> $*\033[0m"; }

VPC_ID=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)

# --- 1. Secretos y parámetros en SSM --------------------------------------------
log "Parametros SSM /tienda/*"
nuevo() { openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c "$1"; }
secreto() { aws ssm get-parameter --name "$1" >/dev/null 2>&1 || \
  aws ssm put-parameter --name "$1" --type SecureString --value "$2" --description "Tienda EVA2" >/dev/null; }
texto() { aws ssm get-parameter --name "$1" >/dev/null 2>&1 || \
  aws ssm put-parameter --name "$1" --type String --value "$2" --description "Tienda EVA2" >/dev/null; }
secreto "$RDS_MASTER_PARAM" "$(nuevo 24)"
secreto /tienda/db_password "$(nuevo 24)"
secreto /tienda/django_secret_key "$(nuevo 60)"
secreto /tienda/seed_admin_password "Admin-$(nuevo 10)"
secreto /tienda/seed_cliente_password "Cliente-$(nuevo 10)"
texto /tienda/alumno_nombre "${ALUMNO_NOMBRE:-Joaquin Alfredo Figueroa Aguilera}"
texto /tienda/alumno_seccion "${ALUMNO_SECCION:-IEC-N4-C1}"
texto /tienda/alumno_anio "${ALUMNO_ANIO:-2026}"

# --- 2. Security Groups: EC2 (80 público) y RDS (5432 solo desde la EC2) --------
log "Security Groups"
sg() {  # nombre descripcion
  local id
  id=$(aws ec2 describe-security-groups --filters Name=group-name,Values="$1" Name=vpc-id,Values="$VPC_ID" \
    --query 'SecurityGroups[0].GroupId' --output text)
  [ "$id" = "None" ] && id=$(aws ec2 create-security-group --group-name "$1" --vpc-id "$VPC_ID" \
    --description "$2" --query GroupId --output text)
  echo "$id"
}
SG_EC2=$(sg tienda-ec2-sg "Tienda Hardware EVA2: HTTP publico")
SG_RDS=$(sg tienda-rds-sg "Tienda Hardware EVA2: PostgreSQL solo desde la EC2")
aws ec2 authorize-security-group-ingress --group-id "$SG_EC2" --ip-permissions \
  'IpProtocol=tcp,FromPort=80,ToPort=80,IpRanges=[{CidrIp=0.0.0.0/0,Description="HTTP API"}]' >/dev/null 2>&1 || true
aws ec2 authorize-security-group-ingress --group-id "$SG_RDS" --ip-permissions \
  "IpProtocol=tcp,FromPort=5432,ToPort=5432,UserIdGroupPairs=[{GroupId=$SG_EC2,Description=\"PostgreSQL desde EC2 tienda\"}]" >/dev/null 2>&1 || true
echo "sg_ec2=$SG_EC2 (80 abierto) -> sg_rds=$SG_RDS (5432 solo desde sg_ec2)"

# --- 3. RDS PostgreSQL (se crea si no existe; tarda 5-10 min) -------------------
log "RDS $DB_ID"
if ! aws rds describe-db-instances --db-instance-identifier "$DB_ID" >/dev/null 2>&1; then
  aws rds create-db-instance --db-instance-identifier "$DB_ID" \
    --engine postgres --engine-version 16 --db-instance-class db.t3.micro \
    --allocated-storage 20 --storage-type gp3 --storage-encrypted \
    --master-username tienda_admin \
    --master-user-password "$(aws ssm get-parameter --name "$RDS_MASTER_PARAM" --with-decryption --query Parameter.Value --output text)" \
    --vpc-security-group-ids "$SG_RDS" --no-publicly-accessible \
    --backup-retention-period 1 --tags Key=Proyecto,Value=EVA2 >/dev/null
fi
ESTADO=$(aws rds describe-db-instances --db-instance-identifier "$DB_ID" --query 'DBInstances[0].DBInstanceStatus' --output text)
[ "$ESTADO" = "stopped" ] && aws rds start-db-instance --db-instance-identifier "$DB_ID" >/dev/null
echo "Esperando a que RDS este disponible..."
aws rds wait db-instance-available --db-instance-identifier "$DB_ID"
read -r DB_HOST RDS_MASTER_USER < <(aws rds describe-db-instances --db-instance-identifier "$DB_ID" \
  --query 'DBInstances[0].[Endpoint.Address,MasterUsername]' --output text)
echo "endpoint=$DB_HOST usuario_maestro=$RDS_MASTER_USER"

# --- 4. IP elástica (dirección fija para la demo) -------------------------------
log "IP elastica"
ALLOC=$(aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NOMBRE" --query 'Addresses[0].AllocationId' --output text)
if [ "$ALLOC" = "None" ]; then
  ALLOC=$(aws ec2 allocate-address --domain vpc \
    --tag-specifications "ResourceType=elastic-ip,Tags=[{Key=Name,Value=$NOMBRE}]" --query AllocationId --output text)
fi
PUBLIC_IP=$(aws ec2 describe-addresses --allocation-ids "$ALLOC" --query 'Addresses[0].PublicIp' --output text)
echo "ip=$PUBLIC_IP"

# --- 5. Instancia EC2 Ubuntu 24.04 con User data --------------------------------
log "EC2 $NOMBRE"
EC2_ID=$(aws ec2 describe-instances --filters "Name=tag:Name,Values=$NOMBRE" \
  "Name=instance-state-name,Values=pending,running,stopping,stopped" --query 'Reservations[0].Instances[0].InstanceId' --output text)
if [ "$EC2_ID" = "None" ]; then
  AMI=$(aws ssm get-parameter --name /aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id \
    --query Parameter.Value --output text)
  cat > /tmp/tienda-userdata.sh <<UD
#!/bin/bash
export HOME=/root PATH=\$PATH:/snap/bin AWS_REGION=us-east-1
export DB_HOST=$DB_HOST RDS_MASTER_USER=$RDS_MASTER_USER RDS_MASTER_PARAM=$RDS_MASTER_PARAM PUBLIC_IP=$PUBLIC_IP
apt-get update -y && apt-get install -y git
git clone $REPO_URL /opt/tienda
bash /opt/tienda/deploy/ec2_instalar.sh
UD
  EC2_ID=$(aws ec2 run-instances --image-id "$AMI" --instance-type t3.small --key-name vockey \
    --security-group-ids "$SG_EC2" --iam-instance-profile Name=LabInstanceProfile \
    --metadata-options HttpTokens=required,HttpEndpoint=enabled \
    --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=12,VolumeType=gp3,Encrypted=true}' \
    --user-data file:///tmp/tienda-userdata.sh \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NOMBRE},{Key=Proyecto,Value=EVA2}]" \
    --query 'Instances[0].InstanceId' --output text)
fi
aws ec2 wait instance-running --instance-ids "$EC2_ID"
aws ec2 associate-address --allocation-id "$ALLOC" --instance-id "$EC2_ID" >/dev/null
echo "instancia=$EC2_ID"

cat > ./tienda-estado.env <<EST
EC2_ID=$EC2_ID
PUBLIC_IP=$PUBLIC_IP
DB_HOST=$DB_HOST
RDS_MASTER_USER=$RDS_MASTER_USER
RDS_MASTER_PARAM=$RDS_MASTER_PARAM
SG_EC2=$SG_EC2
SG_RDS=$SG_RDS
EST

log "Listo. La instalacion dentro de la EC2 tarda ~4 min."
echo "  Inicio:   http://$PUBLIC_IP/"
echo "  Swagger:  http://$PUBLIC_IP/api/docs/"
echo "  Avance:   bash tienda-hardware-eva2/deploy/aws_redesplegar.sh   (o espere y abra la URL)"
