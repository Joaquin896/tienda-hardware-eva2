#!/bin/bash
# =============================================================================
# aws_redesplegar.sh - Publica la última versión de GitHub en la EC2 sin SSH
# (AWS Systems Manager Run Command). Ejecutar en CloudShell, en la misma
# carpeta donde quedó tienda-estado.env:
#
#   bash tienda-hardware-eva2/deploy/aws_redesplegar.sh
# =============================================================================
set -euo pipefail
export AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
. ./tienda-estado.env

cat > /tmp/tienda-cmd.json <<JSON
{"commands":[
 "export HOME=/root PATH=\$PATH:/snap/bin AWS_REGION=us-east-1",
 "export DB_HOST=$DB_HOST RDS_MASTER_USER=$RDS_MASTER_USER RDS_MASTER_PARAM=$RDS_MASTER_PARAM PUBLIC_IP=$PUBLIC_IP",
 "git config --global --add safe.directory /opt/tienda",
 "cd /opt/tienda && git fetch -q origin && git reset -q --hard origin/main",
 "bash /opt/tienda/deploy/ec2_instalar.sh > /tmp/redeploy.log 2>&1; tail -4 /tmp/redeploy.log"
]}
JSON
CID=$(aws ssm send-command --instance-ids "$EC2_ID" --document-name AWS-RunShellScript --timeout-seconds 900 \
  --parameters file:///tmp/tienda-cmd.json --comment "Tienda EVA2: redesplegar" --query Command.CommandId --output text)
for _ in $(seq 120); do
  ESTADO=$(aws ssm get-command-invocation --command-id "$CID" --instance-id "$EC2_ID" --query Status --output text 2>/dev/null || echo Pending)
  case "$ESTADO" in Success|Failed|Cancelled|TimedOut) break ;; esac
  sleep 5
done
aws ssm get-command-invocation --command-id "$CID" --instance-id "$EC2_ID" --query '[Status,StandardOutputContent,StandardErrorContent]' --output text
curl -fsS -o /dev/null -w "Verificacion externa: GET /api/productos/ -> HTTP %{http_code}\n" "http://$PUBLIC_IP/api/productos/"
