#!/bin/bash
# Inicia los servicios Flask de ESTA máquina en segundo plano.
# Uso (desde la carpeta distristore360):   ./iniciar_servicios.sh
# Los logs quedan en la carpeta logs/
cd "$(dirname "$0")"
source venv/bin/activate
mkdir -p logs

for servicio in servicio_inventario servicio_facturacion servicio_logistica servicio_pedidos; do
    (cd $servicio && nohup python app.py > ../logs/$servicio.log 2>&1 &)
    echo "Iniciado: $servicio"
done

sleep 2
echo "Puertos escuchando:"
ss -tlnp | grep -E ':500[1-5]'
