#!/bin/bash
# =============================================================================
# prueba_flujo.sh - Recorre el flujo completo contra la API desplegada
# (evidencia para la evaluación). Ejecutar en CloudShell:
#   bash tienda-hardware-eva2/deploy/prueba_flujo.sh
# Lee las contraseñas demo desde SSM (no las muestra).
# =============================================================================
set -euo pipefail
export AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
. ./tienda-estado.env
API="http://$PUBLIC_IP/api"
P_ADMIN=$(aws ssm get-parameter --name /tienda/seed_admin_password --with-decryption --query Parameter.Value --output text)
P_CLI=$(aws ssm get-parameter --name /tienda/seed_cliente_password --with-decryption --query Parameter.Value --output text)
j() { python3 -c "import sys,json; d=json.load(sys.stdin); print($1)"; }
paso() { echo -e "\n\033[1;36m--- $*\033[0m"; }
login() { curl -s -X POST "$API/auth/login/" -H 'Content-Type: application/json' -d "{\"username\":\"$1\",\"password\":\"$2\"}"; }
stock() { curl -s "$API/productos/$1/" | j 'd["stock"]'; }

paso "1. Catálogo público con filtros (sin token)"
curl -s "$API/productos/?categoria_nombre=procesadores&precio_max=300000&ordering=precio" | j '[(p["sku"],p["precio"],p["stock"]) for p in d["results"]]'
PID=$(curl -s "$API/productos/?search=7600" | j 'd["results"][0]["id"]')

paso "2. Login cliente1 -> tokens + claim rol"
TOK=$(login cliente1 "$P_CLI")
ACC=$(echo "$TOK" | j 'd["access"]'); REF=$(echo "$TOK" | j 'd["refresh"]')
echo "$ACC" | cut -d. -f2 | python3 -c "import sys,base64,json; s=sys.stdin.read().strip(); s+='='*(-len(s)%4); c=json.loads(base64.urlsafe_b64decode(s)); print('claims:', {k:c[k] for k in ('user_id','username','rol','token_type')})"
AUTH="Authorization: Bearer $ACC"

paso "3. Cliente intenta crear producto -> 403"
curl -s -o /dev/null -w "HTTP %{http_code}\n" -X POST "$API/productos/" -H "$AUTH" -H 'Content-Type: application/json' -d '{}'

paso "4. Agregar 2 unidades al carro (stock antes: $(stock "$PID"))"
curl -s -X DELETE "$API/carro/" -H "$AUTH" >/dev/null
curl -s -X POST "$API/carro/" -H "$AUTH" -H 'Content-Type: application/json' -d "{\"producto\":$PID,\"cantidad\":2}" | j '[(i["sku"],i["cantidad"]) for i in d["items"]]'
echo "stock después de agregar al carro: $(stock "$PID")  (no cambia)"

paso "5. Logout y nuevo login -> el carro sigue en PostgreSQL"
curl -s -o /dev/null -w "logout HTTP %{http_code}\n" -X POST "$API/auth/logout/" -H "$AUTH" -H 'Content-Type: application/json' -d "{\"refresh\":\"$REF\"}"
ACC=$(login cliente1 "$P_CLI" | j 'd["access"]'); AUTH="Authorization: Bearer $ACC"
curl -s "$API/carro/" -H "$AUTH" | j '"items tras re-login:", [(i["sku"],i["cantidad"]) for i in d["items"]]'

paso "6. Checkout -> orden PENDIENTE con precio congelado"
ORD=$(curl -s -X POST "$API/ordenes/checkout/" -H "$AUTH" -H 'Content-Type: application/json' -d '{}')
OID=$(echo "$ORD" | j 'd["id"]'); echo "$ORD" | j 'd["id"], d["codigo"], d["estado"], d["total"]'

paso "7. Pagar -> PAGADO y stock descontado"
curl -s -X POST "$API/ordenes/$OID/pagar/" -H "$AUTH" | j 'd["estado"], d["stock_descontado"]'
echo "stock después de pagar: $(stock "$PID")"

paso "8. Admin cancela -> stock repuesto"
ADM="Authorization: Bearer $(login admin_ti "$P_ADMIN" | j 'd["access"]')"
curl -s -X PATCH "$API/ordenes/$OID/estado/" -H "$ADM" -H 'Content-Type: application/json' -d '{"estado":"CANCELADO"}' | j 'd["estado"], d["stock_descontado"]'
echo "stock después de cancelar: $(stock "$PID")"

paso "9. Stock insuficiente -> 409 y rollback"
SKU_ID=$(curl -s "$API/productos/?search=SN580" | j 'd["results"][0]["id"]')
curl -s -X POST "$API/carro/" -H "$AUTH" -H 'Content-Type: application/json' -d "{\"producto\":$SKU_ID,\"cantidad\":1}" >/dev/null
O2=$(curl -s -X POST "$API/ordenes/checkout/" -H "$AUTH" -H 'Content-Type: application/json' -d '{}' | j 'd["id"]')
curl -s -X PATCH "$API/productos/$SKU_ID/" -H "$ADM" -H 'Content-Type: application/json' -d '{"stock":0}' >/dev/null
curl -s -w "\nHTTP %{http_code}\n" -X POST "$API/ordenes/$O2/pagar/" -H "$AUTH"
curl -s -X PATCH "$API/productos/$SKU_ID/" -H "$ADM" -H 'Content-Type: application/json' -d '{"stock":1}' >/dev/null
curl -s -X PATCH "$API/ordenes/$O2/estado/" -H "$ADM" -H 'Content-Type: application/json' -d '{"estado":"CANCELADO"}' >/dev/null

paso "10. Mis órdenes filtradas por estado=CANCELADO"
curl -s "$API/mis-ordenes/?estado=CANCELADO" -H "$AUTH" | j 'd["count"], "ordenes canceladas"'
echo -e "\nFlujo completo OK"
