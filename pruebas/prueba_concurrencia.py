# Prueba de concurrencia: dos pedidos AL MISMO TIEMPO por la última unidad
# del producto 12 (Motorola G54, solo 1 unidad en Sucursal Ambato).
# Resultado esperado: un pedido 201 (aceptado) y el otro 409 (rechazado).
#
# Uso:  python prueba_concurrencia.py http://IP_VIRTUAL
import sys
import threading

import requests

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://192.168.100.200"

login = requests.post(f"{BASE}/api/auth/login",
                      json={"correo": "admin@distristore.com", "password": "admin123"})
token = login.json()["token"]
headers = {"Authorization": f"Bearer {token}"}

pedido = {
    "productos": [{"producto_id": 12, "cantidad": 1}],
    "destino": {"direccion": "Centro de Ambato", "latitud": -1.2417, "longitud": -78.6197},
}

barrera = threading.Barrier(2)   # para que los dos hilos salgan exactamente juntos


def enviar(cliente_id):
    datos = dict(pedido, cliente_id=cliente_id)
    barrera.wait()
    r = requests.post(f"{BASE}/api/pedidos", json=datos, headers=headers)
    print(f"Cliente {cliente_id} -> HTTP {r.status_code} | "
          f"instancia: {r.headers.get('X-Instancia')} | {r.json().get('mensaje') or r.json().get('error')}")


hilos = [threading.Thread(target=enviar, args=(c,)) for c in (4, 5)]
for h in hilos:
    h.start()
for h in hilos:
    h.join()
