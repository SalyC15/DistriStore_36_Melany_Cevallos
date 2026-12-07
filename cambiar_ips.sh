#!/bin/bash
# =========================================================
# Cambia las IPs de VM1, VM2 (y opcionalmente la IP virtual) en TODOS los archivos.
#
# Uso (desde la carpeta distristore360, en VM1 y luego en VM2):
#     ./cambiar_ips.sh IP_VM1 IP_VM2            # la IP virtual sigue igual
#     ./cambiar_ips.sh IP_VM1 IP_VM2 IP_VIRTUAL # también cambia la IP virtual
#
# Ejemplo:  ./cambiar_ips.sh 192.168.1.20 192.168.1.21
#
# En las VMs además copia el keepalived.conf y reinicia NGINX, Keepalived, pedidos
# (y en VM2 Kafka y el consumidor). En tu PC (Git Bash) solo edita los archivos
# (incluido distristore_app/lib/api.dart si cambia la IP virtual).
# =========================================================
set -e
cd "$(dirname "$0")"

if [ $# -lt 2 ]; then
    echo "Uso: ./cambiar_ips.sh IP_VM1 IP_VM2 [IP_VIRTUAL]"
    exit 1
fi
NUEVA1=$1
NUEVA2=$2

# IPs actuales (se leen de los archivos de keepalived del proyecto)
VIEJA1=$(awk '/unicast_src_ip/ {print $2}' keepalived/keepalived_vm1_master.conf)
VIEJA2=$(awk '/unicast_src_ip/ {print $2}' keepalived/keepalived_vm2_backup.conf)
VIEJA_VIP=$(grep -A1 virtual_ipaddress keepalived/keepalived_vm1_master.conf | tail -1 | tr -d ' ' | cut -d/ -f1)
NUEVA_VIP=${3:-$VIEJA_VIP}

echo "VM1:        $VIEJA1 -> $NUEVA1"
echo "VM2:        $VIEJA2 -> $NUEVA2"
echo "IP virtual: $VIEJA_VIP -> $NUEVA_VIP"

# Reemplaza una IP exacta por otra en los archivos indicados (puntos escapados)
reemplazar() {
    local vieja=${1//./\\.} nueva=$2; shift 2
    for f in "$@"; do
        [ -f "$f" ] && sed -i -E "s/(^|[^0-9.])${vieja}([^0-9]|$)/\1${nueva}\2/g" "$f"
    done
    return 0
}

ARCHIVOS="nginx/nginx.conf keepalived/keepalived_vm1_master.conf keepalived/keepalived_vm2_backup.conf
          kafka/docker-compose.yml kafka/.env kafka/.env.example
          servicio_pedidos/.env servicio_pedidos/.env.example"

# Se usa un valor temporal para que no se mezclen si VM1 y VM2 intercambian IPs
reemplazar "$VIEJA1" "IPTEMPORAL1" $ARCHIVOS
reemplazar "$VIEJA2" "IPTEMPORAL2" $ARCHIVOS
sed -i "s/IPTEMPORAL1/$NUEVA1/g; s/IPTEMPORAL2/$NUEVA2/g" $ARCHIVOS 2>/dev/null || true
if [ "$NUEVA_VIP" != "$VIEJA_VIP" ]; then
    reemplazar "$VIEJA_VIP" "$NUEVA_VIP" keepalived/keepalived_vm1_master.conf \
        keepalived/keepalived_vm2_backup.conf distristore_app/lib/api.dart flutter_app/lib/api.dart
fi
echo "Archivos actualizados."

# ---------- Solo en las VMs (Linux con keepalived): aplicar y reiniciar ----------
if ! command -v keepalived >/dev/null 2>&1; then
    echo "No es una VM: solo se editaron los archivos."
    exit 0
fi

MIS_IPS=$(hostname -I)
if [[ " $MIS_IPS " == *" $NUEVA1 "* ]]; then
    SOY=VM1; CONF=keepalived/keepalived_vm1_master.conf
elif [[ " $MIS_IPS " == *" $NUEVA2 "* ]]; then
    SOY=VM2; CONF=keepalived/keepalived_vm2_backup.conf
else
    echo "Esta máquina no tiene la IP $NUEVA1 ni $NUEVA2 (tiene: $MIS_IPS). Revisa con 'ip a'."
    exit 1
fi
echo "Esta máquina es la $SOY. Aplicando cambios (pedirá la contraseña de sudo)..."

(cd nginx && docker compose restart)
sudo cp "$CONF" /etc/keepalived/keepalived.conf
sudo systemctl restart keepalived

pkill -f "^python app.py" || true
sleep 1
./iniciar_servicios.sh

if [ "$SOY" = "VM2" ]; then
    (cd kafka && docker compose up -d)          # recrea Kafka con la nueva IP
    pkill -f "consumidor.py" || true
    (cd kafka && setsid nohup ../venv/bin/python -u consumidor.py > ../logs/consumidor.log 2>&1 < /dev/null &)
    echo "Consumidor reiniciado (ver: tail -f logs/consumidor.log)"
fi

echo "Listo en $SOY. Prueba: curl http://$NUEVA_VIP/api/health"
