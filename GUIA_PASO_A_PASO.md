# DistriStore 360 — Guía paso a paso (Supletorio Fase 1)

Esta guía explica cómo configurar las dos máquinas virtuales, la nube (Supabase y MongoDB Atlas) y cómo probar cada punto de la rúbrica.

---

## 0. Cómo queda armado todo

```
Flutter ──► IP VIRTUAL 192.168.100.50 (Keepalived)
                │
     ┌──────────┴───────────┐
     ▼                      ▼
  VM1 (MASTER)          VM2 (BACKUP)
  NGINX :80             NGINX :80
  pedidos-1   :5001     pedidos-2   :5002
  inventario  :5003     inventario  :5003
  facturación :5004     facturación :5004   (SOAP)
  logística   :5005     logística   :5005
                        Kafka :9092 + consumidor ──► MongoDB Atlas
     └──────────┬───────────┘
                ▼
        Supabase (PostgreSQL)
```

| Máquina | IP (ejemplo) | Qué corre |
|---|---|---|
| VM1 | 192.168.100.10 | NGINX + Keepalived MASTER + pedidos-1 (5001) + inventario + facturación + logística |
| VM2 | 192.168.100.11 | NGINX + Keepalived BACKUP + pedidos-2 (5002) + inventario + facturación + logística + Kafka + consumidor |
| IP virtual | 192.168.100.50 | La única dirección que usa Flutter |

> **Importante:** las IPs son de ejemplo. Antes de empezar revisa las tuyas con `ip a` en cada VM y reemplázalas en: `nginx/nginx.conf`, `keepalived/*.conf`, `kafka/docker-compose.yml`, los `.env` y `flutter_app/lib/api.dart`. La IP virtual debe ser una IP libre de tu misma red.

Carpetas del proyecto:

| Carpeta | Contenido |
|---|---|
| `sql/` | `01_esquema.sql` (tablas) y `02_datos.sql` (datos de prueba) |
| `servicio_pedidos/` | API REST de pedidos (login JWT, clientes, pedidos, facturar, historial, health) + `productor.py` (Kafka) |
| `servicio_inventario/` | API REST de categorías, productos, sucursales e inventarios |
| `servicio_facturacion/` | Servicio SOAP con WSDL (`/soap?wsdl`) que devuelve la factura en XML |
| `servicio_logistica/` | API REST de distancias (Haversine) y despachos |
| `kafka/` | `docker-compose.yml` de Kafka y `consumidor.py` (Kafka → MongoDB Atlas) |
| `nginx/` | `nginx.conf` y `docker-compose.yml` del balanceador |
| `keepalived/` | Configuración MASTER, BACKUP y `check_nginx.sh` |
| `flutter_app/` | Cliente Flutter (`pubspec.yaml` y carpeta `lib/`) |
| `pruebas/` | `prueba_concurrencia.py` |

---

## 1. Nube: Supabase (base principal)

1. Entra a https://supabase.com → **New project**. Guarda bien la contraseña de la base.
2. Menú **SQL Editor** → **New query** → pega el contenido de `sql/01_esquema.sql` → **Run**.
3. Nueva query → pega `sql/02_datos.sql` → **Run**.
4. Comprueba en **Table Editor** que existan las 10 tablas con datos.
5. Botón **Connect** (arriba) → pestaña **Connection string** → elige **Session pooler** (funciona con IPv4, la conexión directa a veces solo es IPv6).
   Copia la cadena, se ve así:
   ```
   postgresql://postgres.abcdefgh:TU_PASSWORD@aws-0-us-east-1.pooler.supabase.com:5432/postgres
   ```
   Reemplaza `[YOUR-PASSWORD]` por tu contraseña. Si tu contraseña tiene símbolos como `@` o `#`, cámbiala por una sin símbolos para evitar problemas.

Usuarios para iniciar sesión (ya vienen en `02_datos.sql`):

| Correo | Contraseña | Rol |
|---|---|---|
| admin@distristore.com | admin123 | admin (puede hacer CRUD) |
| cliente@distristore.com | cliente123 | cliente (consulta y hace pedidos) |

## 2. Nube: MongoDB Atlas (historial replicado)

1. Entra a https://cloud.mongodb.com → crea un cluster gratuito (**M0**).
2. **Database Access** → **Add New Database User** (usuario y contraseña).
3. **Network Access** → **Add IP Address** → para la práctica puedes usar `0.0.0.0/0`.
4. **Connect** → **Drivers** → copia la cadena:
   ```
   mongodb+srv://usuario:TU_PASSWORD@cluster0.xxxxx.mongodb.net/
   ```
   La base `distristore` y la colección `historial_pedidos` se crean solas cuando llega el primer evento.

---

## 3. Preparar las dos VMs (hacer en VM1 y en VM2)

Conéctate por SSH a cada VM y ejecuta:

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip curl docker.io docker-compose-v2 keepalived
sudo usermod -aG docker $USER      # para usar docker sin sudo (sal y vuelve a entrar por SSH)
```

Copia la carpeta del proyecto a cada VM (desde tu PC, en la carpeta donde descomprimiste el ZIP):

```bash
scp -r distristore360 usuario@192.168.100.10:~/
scp -r distristore360 usuario@192.168.100.11:~/
```

En cada VM crea el entorno virtual e instala las librerías:

```bash
cd ~/distristore360
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Si el firewall está activo (`sudo ufw status` dice *active*), abre los puertos:

```bash
sudo ufw allow 80/tcp
sudo ufw allow 5001:5005/tcp
sudo ufw allow 9092/tcp
sudo ufw allow from 192.168.100.0/24   # permite el tráfico VRRP de Keepalived entre las VMs
```

### 3.1 Archivos `.env` (credenciales fuera del código)

En cada carpeta de servicio hay un `.env.example`. Cópialo como `.env` y complétalo:

```bash
cd ~/distristore360
cp servicio_pedidos/.env.example     servicio_pedidos/.env
cp servicio_inventario/.env.example  servicio_inventario/.env
cp servicio_logistica/.env.example   servicio_logistica/.env
cp servicio_facturacion/.env.example servicio_facturacion/.env
nano servicio_pedidos/.env
```

- `DATABASE_URL` → la cadena de Supabase (la misma en pedidos, inventario y logística).
- `JWT_SECRET` → una clave larga cualquiera, **la misma en todos los servicios y en las dos VMs**.
- `MONGO_URI` → la cadena de MongoDB Atlas.
- `KAFKA_SERVER` → `IP_VM2:9092`.
- En **VM1**, `servicio_pedidos/.env`: `INSTANCIA=pedidos-1` y `PUERTO=5001`.
- En **VM2**, `servicio_pedidos/.env`: `INSTANCIA=pedidos-2` y `PUERTO=5002`.

> El archivo `.gitignore` ya excluye los `.env`, así las contraseñas no se suben al repositorio.

### 3.2 Iniciar los servicios Flask (en cada VM)

```bash
cd ~/distristore360
chmod +x iniciar_servicios.sh
./iniciar_servicios.sh
```

Debe mostrar los puertos 5001 (o 5002), 5003, 5004 y 5005 escuchando. Los logs están en `logs/`. Para ver uno en vivo: `tail -f logs/servicio_pedidos.log`.

Para detener un servicio por su puerto: `sudo fuser -k 5001/tcp`.

Prueba rápida en cada VM:

```bash
curl http://localhost:5001/api/health      # en VM2 usar 5002
curl http://localhost:5004/soap            # debe mostrar el WSDL
```

---

## 4. NGINX (en VM1 y en VM2)

1. Edita `nginx/nginx.conf` y pon las IPs reales de VM1 y VM2 (el archivo es igual en las dos).
2. Levanta el contenedor:

```bash
cd ~/distristore360/nginx
docker compose up -d
docker ps                              # debe aparecer balanceador_nginx
curl http://localhost/health           # OK
curl http://localhost/api/health       # responde pedidos-1 o pedidos-2
```

NGINX reparte así:
- `/api/productos`, `/api/categorias`, `/api/sucursales`, `/api/inventarios` → servicio de inventario
- `/api/logistica`, `/api/despachos` → servicio de logística
- el resto de `/api/...` → las dos instancias de pedidos (5001 y 5002)

Si cambias `nginx.conf`: `docker compose restart`.

---

## 5. Keepalived (IP virtual)

1. Mira el nombre de tu interfaz con `ip a` (por ejemplo `enp0s3`). Si es otro, cámbialo en los `.conf`.
2. Copia los archivos:

**En VM1 (MASTER):**
```bash
sudo cp ~/distristore360/keepalived/keepalived_vm1_master.conf /etc/keepalived/keepalived.conf
```

**En VM2 (BACKUP):**
```bash
sudo cp ~/distristore360/keepalived/keepalived_vm2_backup.conf /etc/keepalived/keepalived.conf
```

**En las dos:**
```bash
sudo cp ~/distristore360/keepalived/check_nginx.sh /etc/keepalived/check_nginx.sh
sudo chmod 755 /etc/keepalived/check_nginx.sh
sudo chown root:root /etc/keepalived/check_nginx.sh

sudo keepalived -t -f /etc/keepalived/keepalived.conf   # revisa que no tenga errores
sudo systemctl enable keepalived
sudo systemctl restart keepalived
sudo systemctl status keepalived
```

3. Verifica que la IP virtual está en VM1:
```bash
ip addr show enp0s3      # en VM1 debe aparecer 192.168.100.50
```

4. Desde tu PC: `curl http://192.168.100.50/api/health`

---

## 6. Kafka y consumidor (en VM2)

1. Edita `kafka/docker-compose.yml` y pon la IP real de VM2 en `KAFKA_ADVERTISED_LISTENERS`.
2. Levanta Kafka:

```bash
cd ~/distristore360/kafka
docker compose up -d
docker logs kafka | tail       # esperar a que diga "Kafka Server started"
```

3. Configura y arranca el consumidor (déjalo en una terminal abierta para ver los mensajes):

```bash
cd ~/distristore360/kafka
cp .env.example .env && nano .env    # KAFKA_SERVER=IP_VM2:9092 y MONGO_URI
source ../venv/bin/activate
python consumidor.py
```

Debe mostrar: `Consumidor escuchando el tópico 'pedidos_confirmados'...`

---

## 7. Flutter

1. Crea el proyecto y copia los archivos entregados:

```bash
flutter create distristore_app
```
   Reemplaza `pubspec.yaml` y la carpeta `lib/` por los de `flutter_app/`. Luego:
```bash
cd distristore_app
flutter pub get
```

2. En `lib/api.dart` revisa `baseUrl` = `http://IP_VIRTUAL` (ejemplo `http://192.168.100.50`). **No se cambia durante las pruebas.**

3. Solo Android: como se usa `http` (no `https`), en `android/app/src/main/AndroidManifest.xml`:
   - antes de `<application`, agrega: `<uses-permission android:name="android.permission.INTERNET"/>`
   - dentro de la etiqueta `<application ...>` agrega el atributo: `android:usesCleartextTraffic="true"`

4. Ejecuta: `flutter run` (en Windows o Chrome también funciona: `flutter run -d windows` / `-d chrome`).

> Las VMs deben estar en red **Adaptador puente** (bridge) para que el celular/emulador/PC llegue a la IP virtual.

Pantallas: Login · Categorías · Productos · Sucursales · Clientes · Inventarios (CRUD con desactivar) · Mapa de sucursales (tocar una sucursal muestra su inventario) · Nuevo pedido (cliente, productos, cantidades y destino tocando el mapa) · Consultas (pedidos, facturas con XML, despachos e historial de MongoDB) · botón ♥ que muestra qué instancia respondió.

---

## 8. Pruebas de la rúbrica (para la defensa)

En los comandos, `VIP=192.168.100.50`. Primero obtén un token:

```bash
VIP=192.168.100.50
curl -X POST http://$VIP/api/auth/login -H "Content-Type: application/json" \
     -d '{"correo":"admin@distristore.com","password":"admin123"}'
TOKEN=pega_aqui_el_token
```

### 8.1 Base de datos, CRUD y Flutter
Desde Flutter: registrar un producto (+), modificarlo (lápiz), desactivarlo (basurero → queda "inactivo", no se borra). Lo mismo con categorías, sucursales, clientes e inventarios.
Con curl:
```bash
curl http://$VIP/api/productos -H "Authorization: Bearer $TOKEN"
curl -X POST http://$VIP/api/productos -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"categoria_id":1,"nombre":"Tablet","precio":300}'
curl -X PUT  http://$VIP/api/productos/13 -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"categoria_id":1,"nombre":"Tablet X","precio":310}'
curl -X DELETE http://$VIP/api/productos/13 -H "Authorization: Bearer $TOKEN"
```

### 8.2 Mapa y sucursal más cercana
En Flutter → **Nuevo pedido**: elige cliente, productos, toca el mapa (marcador rojo), escribe la dirección y confirma. Se muestran las distancias a las 4 sucursales y el resultado indica la **sucursal asignada**, la distancia y el destino. Si la más cercana no tiene todo el stock, el servidor pasa a la siguiente más cercana.

### 8.3 Concurrencia (dos pedidos por la última unidad)
El producto 12 (Motorola G54) tiene **1 sola unidad** y solo en Sucursal Ambato.
```bash
python pruebas/prueba_concurrencia.py http://192.168.100.50
```
Resultado esperado: uno `HTTP 201 Pedido confirmado` y el otro `HTTP 409 Stock insuficiente`. El stock queda en 0, nunca negativo.
*(Para repetir la prueba, vuelve a poner stock 1 en Inventarios desde Flutter.)*

Cómo funciona: el descuento se hace con `UPDATE inventarios SET stock = stock - n WHERE ... AND stock >= n` dentro de una transacción. PostgreSQL bloquea la fila, el segundo pedido espera y, cuando el primero confirma, ya no cumple `stock >= n`, así que se hace `ROLLBACK`.

### 8.4 Balanceo (dos instancias)
```bash
for i in 1 2 3 4; do curl -s http://$VIP/api/health; echo; done
```
Debe alternar `pedidos-1` y `pedidos-2`. Detén una instancia:
```bash
sudo fuser -k 5001/tcp          # en VM1
```
Repite el `for`: ahora todas responden `pedidos-2` y el servicio sigue. Recupera la instancia:
```bash
cd ~/distristore360/servicio_pedidos && source ../venv/bin/activate && nohup python app.py > ../logs/servicio_pedidos.log 2>&1 &
```

### 8.5 Keepalived (IP virtual)
En VM2 deja corriendo: `sudo journalctl -u keepalived -f`
En VM1 detén NGINX:
```bash
docker stop balanceador_nginx
```
- En VM2, `ip addr show enp0s3` ahora muestra `192.168.100.50` (pasa a MASTER).
- Desde Flutter o curl, repite la consulta a la **misma** IP virtual: sigue funcionando.
- Vuelve a encender: `docker start balanceador_nginx` → la IP regresa a VM1.

(También se puede apagar la VM1 completa; la VM2 toma la IP virtual igual.)

### 8.6 JWT
```bash
curl -i http://$VIP/api/productos                                   # 401 Token no enviado
curl -i http://$VIP/api/productos -H "Authorization: Bearer abc"    # 401 Token inválido
```
Con el usuario `cliente@distristore.com`, intentar `POST /api/productos` → `403 No tiene permisos`. El token expira según `JWT_EXPIRA_MINUTOS` del `.env` (para demostrarlo, pon `1`, espera un minuto y verás `401 Token expirado`).

### 8.7 SOAP, factura sin duplicados y despacho
- WSDL: abre `http://IP_VM1:5004/soap?wsdl` en el navegador.
- Al confirmar un pedido se llama al SOAP y se genera la factura XML (número, cliente, productos, cantidades, precios, IVA 15 % y total). Se ve en Flutter → Consultas → Pedidos → detalle.
- **Sin duplicados:** llamar otra vez `POST /api/pedidos/{id}/facturar` devuelve la misma factura (la tabla tiene `UNIQUE(pedido_id)`).
- **Falla y reintento:** detén el SOAP en las dos VMs (`sudo fuser -k 5004/tcp`), haz un pedido → queda `PENDIENTE_FACTURA` y el stock ya se descontó una vez. Vuelve a iniciar el SOAP (`./iniciar_servicios.sh` o `cd servicio_facturacion && nohup python app.py &`) y en el detalle del pedido pulsa **Generar / reintentar factura**. El stock no se vuelve a descontar.
- El despacho se registra **solo después** de facturar (logística rechaza con 409 si no hay factura).

Pedidos de prueba 1, 2 y 3 vienen pendientes de facturar, sirven para mostrar el reintento.

### 8.8 Kafka → MongoDB Atlas
1. Con el consumidor corriendo (paso 6), confirma un pedido desde Flutter.
2. En el log de pedidos: `[Kafka] Evento publicado: pedido N`.
3. En la terminal del consumidor: `[MongoDB] Pedido N replicado`.
4. En Atlas → **Browse Collections** → `distristore.historial_pedidos` aparece el pedido (al facturar se actualiza el mismo documento, no se duplica).
5. En Flutter → Consultas → **Historial (Mongo)**.

Ver los mensajes del tópico directamente en Kafka:
```bash
docker exec -it kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic pedidos_confirmados --from-beginning
```

El evento se publica **después del COMMIT**; si la transacción hace ROLLBACK (por ejemplo, sin stock) no se publica nada.

### 8.9 Base principal caída
1. Inicia sesión en Flutter primero (el token sigue sirviendo).
2. En **las dos VMs** bloquea la salida hacia Supabase:
   ```bash
   sudo iptables -A OUTPUT -p tcp --dport 5432 -j REJECT
   ```
3. Intenta hacer un pedido → `503: La base de datos principal no está disponible. No se permiten nuevas escrituras...`
4. Consultas → Historial (Mongo) sigue funcionando (solo lectura).
5. Restablece: `sudo iptables -D OUTPUT -p tcp --dport 5432 -j REJECT`

---

## 9. Problemas comunes

| Problema | Solución |
|---|---|
| `could not translate host name` / timeout con Supabase | Usa la cadena **Session pooler**, no la directa. Revisa que la VM tenga internet. |
| La IP virtual aparece en las dos VMs | No se ven entre sí: revisa IPs de `unicast_src_ip`/`unicast_peer`, la interfaz y el firewall. |
| Flutter no conecta | VM en modo puente, `usesCleartextTraffic="true"`, y `baseUrl` con la IP virtual. |
| Kafka: el productor no publica | En `KAFKA_ADVERTISED_LISTENERS` debe ir la IP de VM2 (no `localhost`). |
| 401 en todo | `JWT_SECRET` distinto entre servicios o VMs. Debe ser el mismo. |

---

## Si cambian las IPs (script)

Mira las nuevas IPs con `ip a` en cada VM. Luego, en **VM1 y después en VM2**, desde `~/distristore360`:

```bash
./cambiar_ips.sh IP_NUEVA_VM1 IP_NUEVA_VM2              # la IP virtual no cambia
./cambiar_ips.sh IP_NUEVA_VM1 IP_NUEVA_VM2 IP_VIRTUAL   # si también cambias la IP virtual
```

El script actualiza `nginx/nginx.conf`, `keepalived/*.conf`, `kafka/docker-compose.yml`, `kafka/.env` y `servicio_pedidos/.env`, copia el `keepalived.conf` correcto y reinicia NGINX, Keepalived y pedidos (en VM2 también Kafka y el consumidor). Pide la contraseña de sudo.

Si cambias la IP virtual, córrelo también en tu PC con Git Bash dentro de la carpeta del proyecto (`bash cambiar_ips.sh ...`) para que actualice `distristore_app/lib/api.dart`.
