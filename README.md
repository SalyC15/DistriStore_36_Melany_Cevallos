# DistriStore 360 — Supletorio Fase 1 (Aplicaciones Distribuidas)

Sistema distribuido de gestión comercial y logística georreferenciada.

- **APIs:** Flask (pedidos x2, inventario, logística) + facturación SOAP (Flask con WSDL)
- **Base principal:** Supabase (PostgreSQL) · **Réplica:** Kafka → MongoDB Atlas
- **Alta disponibilidad:** NGINX (Docker) + Keepalived (IP virtual) en dos VMs
- **Cliente:** Flutter (flutter_map + OpenStreetMap)

## Ejecución rápida
1. Ejecutar `sql/01_esquema.sql` y `sql/02_datos.sql` en Supabase.
2. En cada VM: `python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`
3. Copiar cada `.env.example` como `.env` y completar credenciales.
4. `./iniciar_servicios.sh` en cada VM.
5. `cd nginx && docker compose up -d` en cada VM.
6. Copiar la configuración de `keepalived/` y `sudo systemctl restart keepalived`.
7. En VM2: `cd kafka && docker compose up -d && python consumidor.py`
8. Flutter (carpeta `distristore_app`): `flutter pub get && flutter run -d chrome` (baseUrl = IP virtual en `lib/api.dart`).
9. Si cambian las IPs: `./cambiar_ips.sh IP_VM1 IP_VM2` en cada VM.

Detalle completo y pruebas de la rúbrica: **GUIA_PASO_A_PASO.md**

| Servicio | Puerto |
|---|---|
| Pedidos (instancia 1 / 2) | 5001 / 5002 |
| Inventario | 5003 |
| Facturación SOAP (`/soap?wsdl`) | 5004 |
| Logística | 5005 |
| NGINX | 80 |
| Kafka | 9092 |

Usuarios de prueba: `admin@distristore.com / admin123` (admin) · `cliente@distristore.com / cliente123` (cliente)

Repositorio: https://github.com/SalyC15/DistriStore_36_Melany_Cevallos.git
