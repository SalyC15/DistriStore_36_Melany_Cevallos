# =========================================================
# Servicio de PEDIDOS (REST) - puertos 5001 (VM1) y 5002 (VM2)
# Login con JWT, clientes, pedidos, facturación (llama al SOAP),
# historial (MongoDB) y health.
# =========================================================
import datetime
import os
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import jwt
import psycopg2
import requests
from flask import Flask, request, jsonify
from pymongo import MongoClient
from werkzeug.security import check_password_hash

from db import conectar, consultar, ejecutar
from productor import publicar_pedido
from seguridad import token_requerido, cliente_actual

app = Flask(__name__)
app.json.ensure_ascii = False

INSTANCIA = os.getenv("INSTANCIA", "pedidos")
PUERTO = int(os.getenv("PUERTO", 5001))
LOGISTICA_URL = os.getenv("LOGISTICA_URL", "http://127.0.0.1:5005")
FACTURACION_URL = os.getenv("FACTURACION_URL", "http://127.0.0.1:5004/soap")


@app.after_request
def agregar_instancia(respuesta):
    respuesta.headers["X-Instancia"] = INSTANCIA   # para ver qué instancia respondió
    return respuesta


@app.errorhandler(psycopg2.OperationalError)
def bd_no_disponible(e):
    return jsonify({"error": "La base de datos principal no está disponible. No se permiten "
                             "nuevas escrituras. Puede consultar el historial replicado "
                             "(solo lectura)."}), 503


@app.errorhandler(psycopg2.errors.UniqueViolation)
def duplicado(e):
    return jsonify({"error": "Registro duplicado"}), 409


def sin_permiso(cliente_id):
    """True si el usuario es cliente y el registro no es suyo."""
    cid = cliente_actual()
    return cid is not None and cid != cliente_id


# =================== HEALTH Y LOGIN ===================
@app.route("/api/health")
def health():
    return jsonify({"estado": "OK", "instancia": INSTANCIA, "puerto": PUERTO,
                    "hora": datetime.datetime.now().strftime("%H:%M:%S")})


@app.route("/api/auth/login", methods=["POST"])
def login():
    datos = request.get_json(silent=True) or {}
    usuario = consultar("SELECT * FROM usuarios WHERE correo=%s AND estado=TRUE",
                        (datos.get("correo"),), uno=True)
    if not usuario or not check_password_hash(usuario["password_hash"], datos.get("password", "")):
        return jsonify({"error": "Credenciales incorrectas"}), 401

    minutos = int(os.getenv("JWT_EXPIRA_MINUTOS", 60))
    expiracion = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=minutos)
    token = jwt.encode({"id": usuario["id"], "nombre": usuario["nombre"], "correo": usuario["correo"],
                        "rol": usuario["rol"], "exp": expiracion},
                       os.getenv("JWT_SECRET"), algorithm="HS256")
    return jsonify({"token": token, "usuario": usuario["nombre"], "rol": usuario["rol"],
                    "expiracion": expiracion.isoformat()})


# =================== CLIENTES (CRUD, solo admin modifica) ===================
def validar_cliente(datos):
    for campo in ["cedula", "nombres", "correo", "telefono"]:
        if not datos.get(campo):
            return f"El campo {campo} es obligatorio"
    if len(str(datos["cedula"])) != 10 or not str(datos["cedula"]).isdigit():
        return "La cédula debe tener 10 dígitos"
    if "@" not in datos["correo"]:
        return "Correo no válido"
    return None


@app.route("/api/clientes")
@token_requerido()
def listar_clientes():
    cid = cliente_actual()
    if cid is not None:   # el cliente solo ve su propio registro
        return jsonify(consultar("SELECT * FROM clientes WHERE id=%s", (cid,)))
    return jsonify(consultar("SELECT * FROM clientes ORDER BY id"))


@app.route("/api/clientes", methods=["POST"])
@token_requerido(["admin"])
def crear_cliente():
    d = request.get_json(silent=True) or {}
    error = validar_cliente(d)
    if error:
        return jsonify({"error": error}), 400
    fila = ejecutar("INSERT INTO clientes (cedula, nombres, correo, telefono) VALUES (%s,%s,%s,%s) RETURNING *",
                    (d["cedula"], d["nombres"], d["correo"], d["telefono"]))
    return jsonify(fila), 201


@app.route("/api/clientes/<int:id>", methods=["PUT"])
@token_requerido(["admin"])
def modificar_cliente(id):
    d = request.get_json(silent=True) or {}
    error = validar_cliente(d)
    if error:
        return jsonify({"error": error}), 400
    fila = ejecutar("""UPDATE clientes SET cedula=%s, nombres=%s, correo=%s, telefono=%s, estado=%s
                       WHERE id=%s RETURNING *""",
                    (d["cedula"], d["nombres"], d["correo"], d["telefono"], d.get("estado", True), id))
    return jsonify(fila) if fila else (jsonify({"error": "Cliente no encontrado"}), 404)


@app.route("/api/clientes/<int:id>", methods=["DELETE"])
@token_requerido(["admin"])
def desactivar_cliente(id):
    fila = ejecutar("UPDATE clientes SET estado=FALSE WHERE id=%s RETURNING *", (id,))
    return jsonify({"mensaje": "Cliente desactivado"}) if fila else (jsonify({"error": "Cliente no encontrado"}), 404)


# =================== PEDIDOS ===================
def armar_evento(pedido_id):
    """Datos del pedido que se envían a Kafka (y de ahí a MongoDB)."""
    pedido = consultar("""
        SELECT p.id AS pedido_id, p.fecha, p.total, p.distancia_km, p.estado, p.direccion_destino,
               p.latitud_destino, p.longitud_destino, c.cedula, c.nombres AS cliente, s.nombre AS sucursal
        FROM pedidos p JOIN clientes c ON c.id = p.cliente_id JOIN sucursales s ON s.id = p.sucursal_id
        WHERE p.id=%s""", (pedido_id,), uno=True)
    pedido["detalles"] = consultar("""
        SELECT pr.nombre AS producto, d.cantidad, d.precio, d.subtotal
        FROM detalle_pedido d JOIN productos pr ON pr.id = d.producto_id WHERE d.pedido_id=%s""", (pedido_id,))
    return pedido


@app.route("/api/pedidos", methods=["POST"])
@token_requerido()
def crear_pedido():
    """Body: {"cliente_id": 1, "productos": [{"producto_id": 1, "cantidad": 2}],
              "destino": {"direccion": "...", "latitud": -1.2, "longitud": -78.6}}"""
    datos = request.get_json(silent=True) or {}
    cliente_id = datos.get("cliente_id")
    destino = datos.get("destino") or {}

    # El cliente solo puede pedir a su nombre
    cid = cliente_actual()
    if cid == 0:
        return jsonify({"error": "Su usuario no tiene un cliente asociado"}), 403
    if cid:
        cliente_id = cid

    # ---- 1. Validaciones ----
    if not cliente_id or not datos.get("productos"):
        return jsonify({"error": "cliente_id y productos son obligatorios"}), 400
    if not destino.get("direccion") or destino.get("latitud") is None or destino.get("longitud") is None:
        return jsonify({"error": "Debe seleccionar el destino de entrega en el mapa"}), 400
    cantidades = {}   # producto_id -> cantidad
    try:
        for item in datos["productos"]:
            pid, cant = int(item["producto_id"]), int(item["cantidad"])
            if cant <= 0:
                return jsonify({"error": "La cantidad debe ser mayor a 0"}), 400
            cantidades[pid] = cantidades.get(pid, 0) + cant
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "producto_id y cantidad deben ser enteros"}), 400

    if not consultar("SELECT id FROM clientes WHERE id=%s AND estado=TRUE", (cliente_id,), uno=True):
        return jsonify({"error": "Cliente no existe o está inactivo"}), 400
    productos = {p["id"]: p for p in consultar(
        "SELECT * FROM productos WHERE id = ANY(%s) AND estado=TRUE", (list(cantidades),))}
    if len(productos) != len(cantidades):
        return jsonify({"error": "Algún producto no existe o está inactivo"}), 400

    # ---- 2. Total calculado en el servidor con los precios de la BD ----
    detalles = [(pid, cant, productos[pid]["precio"], round(productos[pid]["precio"] * cant, 2))
                for pid, cant in sorted(cantidades.items())]
    total = round(sum(d[3] for d in detalles), 2)

    # ---- 3. Sucursales ordenadas por distancia (servicio de logística) ----
    try:
        r = requests.post(f"{LOGISTICA_URL}/api/logistica/distancias", json=destino,
                          headers={"Authorization": request.headers["Authorization"]}, timeout=5)
        r.raise_for_status()
        sucursales = r.json()
    except requests.RequestException:
        return jsonify({"error": "El servicio de logística no está disponible"}), 503

    # ---- 4. Transacción: probar desde la sucursal más cercana ----
    conn = conectar()
    try:
        cur = conn.cursor()
        for sucursal in sucursales:
            hay_stock = True
            for pid, cant, precio, subtotal in detalles:
                # Solo descuenta si alcanza el stock. Si otro pedido usa la misma fila,
                # PostgreSQL lo hace esperar (así se resuelve la concurrencia).
                cur.execute("""UPDATE inventarios SET stock = stock - %s
                               WHERE sucursal_id=%s AND producto_id=%s AND stock >= %s""",
                            (cant, sucursal["sucursal_id"], pid, cant))
                if cur.rowcount == 0:
                    hay_stock = False
                    break
            if not hay_stock:
                conn.rollback()   # deshace lo descontado en esta sucursal y prueba la siguiente
                continue

            cur.execute("""INSERT INTO pedidos (cliente_id, sucursal_id, total, distancia_km,
                           direccion_destino, latitud_destino, longitud_destino)
                           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                        (cliente_id, sucursal["sucursal_id"], total, sucursal["distancia_km"],
                         destino["direccion"], destino["latitud"], destino["longitud"]))
            pedido_id = cur.fetchone()["id"]
            for pid, cant, precio, subtotal in detalles:
                cur.execute("INSERT INTO detalle_pedido (pedido_id, producto_id, cantidad, precio, subtotal) "
                            "VALUES (%s,%s,%s,%s,%s)", (pedido_id, pid, cant, precio, subtotal))
            conn.commit()   # <- aquí el pedido queda confirmado
            break
        else:
            return jsonify({"error": "Stock insuficiente: ninguna sucursal tiene todos los productos"}), 409
    finally:
        conn.close()

    # ---- 5. Después del COMMIT: Kafka, luego factura (SOAP) y despacho ----
    publicar_pedido(armar_evento(pedido_id))
    resultado, codigo = facturar_y_despachar(pedido_id)
    return jsonify({"mensaje": "Pedido confirmado", "pedido_id": pedido_id,
                    "sucursal_asignada": sucursal["nombre"], "distancia_km": sucursal["distancia_km"],
                    "total": total, "facturacion": resultado, "atendido_por": INSTANCIA}), 201


@app.route("/api/pedidos")
@token_requerido()
def listar_pedidos():
    return jsonify(consultar("""
        SELECT p.*, c.nombres AS cliente, s.nombre AS sucursal
        FROM pedidos p JOIN clientes c ON c.id = p.cliente_id JOIN sucursales s ON s.id = p.sucursal_id
        WHERE %s IS NULL OR p.cliente_id = %s
        ORDER BY p.id DESC""", (cliente_actual(),) * 2))


@app.route("/api/pedidos/<int:id>")
@token_requerido()
def obtener_pedido(id):
    pedido = consultar("""
        SELECT p.*, c.nombres AS cliente, c.cedula, s.nombre AS sucursal,
               s.latitud AS latitud_sucursal, s.longitud AS longitud_sucursal
        FROM pedidos p JOIN clientes c ON c.id = p.cliente_id JOIN sucursales s ON s.id = p.sucursal_id
        WHERE p.id=%s""", (id,), uno=True)
    if not pedido:
        return jsonify({"error": "Pedido no encontrado"}), 404
    if sin_permiso(pedido["cliente_id"]):
        return jsonify({"error": "No tiene permisos para ver este pedido"}), 403
    pedido["detalles"] = consultar("""SELECT d.*, pr.nombre AS producto FROM detalle_pedido d
                                      JOIN productos pr ON pr.id = d.producto_id WHERE d.pedido_id=%s""", (id,))
    pedido["factura"] = consultar("SELECT * FROM facturas WHERE pedido_id=%s", (id,), uno=True)
    pedido["despacho"] = consultar("SELECT * FROM despachos WHERE pedido_id=%s", (id,), uno=True)
    return jsonify(pedido)


# =================== FACTURACIÓN (cliente del servicio SOAP) ===================
def llamar_soap(pedido, detalles):
    """Envía los datos al servicio SOAP y devuelve la factura XML que responde."""
    productos = "".join(
        f"<producto><nombre>{escape(d['producto'])}</nombre><cantidad>{d['cantidad']}</cantidad>"
        f"<precio_unitario>{d['precio']:.2f}</precio_unitario></producto>" for d in detalles)
    mensaje = f"""<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
      <soap:Body>
        <GenerarFactura>
          <numero>F001-{pedido['id']:09d}</numero>
          <fecha>{pedido['fecha']:%Y-%m-%d %H:%M}</fecha>
          <cliente>
            <nombre>{escape(pedido['cliente'])}</nombre><cedula_ruc>{pedido['cedula']}</cedula_ruc>
            <correo>{escape(pedido['correo'])}</correo><direccion>{escape(pedido['direccion_destino'])}</direccion>
          </cliente>
          <productos>{productos}</productos>
        </GenerarFactura>
      </soap:Body>
    </soap:Envelope>"""
    r = requests.post(FACTURACION_URL, data=mensaje.encode("utf-8"), timeout=5,
                      headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "GenerarFactura"})
    respuesta = ET.fromstring(r.content)
    if r.status_code != 200:   # SOAP Fault
        raise Exception(respuesta.findtext(".//faultstring"))
    factura = respuesta.find(".//Factura")
    return {"numero": factura.findtext("Cabecera/Numero"),
            "subtotal": float(factura.findtext("Totales/Subtotal")),
            "impuesto": float(factura.findtext("Totales/IVA")),
            "total": float(factura.findtext("Totales/Total")),
            "xml": ET.tostring(factura, encoding="unicode")}


def facturar_y_despachar(pedido_id):
    """Genera la factura (si no existe) y luego el despacho.
    No toca el stock, por eso se puede reintentar sin problema."""
    factura = consultar("SELECT * FROM facturas WHERE pedido_id=%s", (pedido_id,), uno=True)
    if not factura:
        pedido = consultar("""SELECT p.*, c.nombres AS cliente, c.cedula, c.correo FROM pedidos p
                              JOIN clientes c ON c.id = p.cliente_id WHERE p.id=%s""", (pedido_id,), uno=True)
        detalles = consultar("""SELECT d.*, pr.nombre AS producto FROM detalle_pedido d
                                JOIN productos pr ON pr.id = d.producto_id WHERE d.pedido_id=%s""", (pedido_id,))
        try:
            f = llamar_soap(pedido, detalles)
        except Exception as e:
            print(f"[SOAP] Error al facturar pedido {pedido_id}: {e}")
            return {"estado": "PENDIENTE_FACTURA",
                    "error": "No se pudo facturar. El pedido quedó pendiente, puede reintentar."}, 502
        # UNIQUE(pedido_id) + ON CONFLICT: nunca hay dos facturas del mismo pedido
        factura = ejecutar("""INSERT INTO facturas (pedido_id, numero, subtotal, impuesto, total, xml)
                              VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (pedido_id) DO NOTHING RETURNING *""",
                           (pedido_id, f["numero"], f["subtotal"], f["impuesto"], f["total"], f["xml"]))
        ejecutar("UPDATE pedidos SET estado='FACTURADO' WHERE id=%s RETURNING id", (pedido_id,))
        factura = factura or consultar("SELECT * FROM facturas WHERE pedido_id=%s", (pedido_id,), uno=True)
        publicar_pedido(armar_evento(pedido_id))   # actualiza el estado en MongoDB

    # El despacho solo se registra después de facturar
    try:
        r = requests.post(f"{LOGISTICA_URL}/api/despachos", json={"pedido_id": pedido_id}, timeout=5,
                          headers={"Authorization": request.headers["Authorization"]})
        r.raise_for_status()
    except requests.RequestException:
        return {"estado": "FACTURADO", "factura": factura,
                "error": "Factura generada, pero no se pudo registrar el despacho. Reintente."}, 502
    return {"estado": "FACTURADO", "factura": factura, "despacho": r.json()}, 200


@app.route("/api/pedidos/<int:id>/facturar", methods=["POST"])
@token_requerido()
def facturar(id):
    """Genera o reintenta la factura. Si ya existe devuelve la misma."""
    pedido = consultar("SELECT cliente_id FROM pedidos WHERE id=%s", (id,), uno=True)
    if not pedido:
        return jsonify({"error": "Pedido no encontrado"}), 404
    if sin_permiso(pedido["cliente_id"]):
        return jsonify({"error": "No tiene permisos para este pedido"}), 403
    resultado, codigo = facturar_y_despachar(id)
    return jsonify(resultado), codigo


@app.route("/api/facturas")
@token_requerido()
def listar_facturas():
    return jsonify(consultar("""
        SELECT f.id, f.pedido_id, f.numero, f.subtotal, f.impuesto, f.total, c.nombres AS cliente
        FROM facturas f JOIN pedidos p ON p.id = f.pedido_id JOIN clientes c ON c.id = p.cliente_id
        WHERE %s IS NULL OR p.cliente_id = %s
        ORDER BY f.id DESC""", (cliente_actual(),) * 2))


# =================== HISTORIAL (MongoDB Atlas, solo lectura) ===================
@app.route("/api/historial")
@token_requerido()
def historial():
    filtro = {}
    cid = cliente_actual()
    if cid is not None:   # el cliente solo ve su historial (por su cédula)
        cliente = consultar("SELECT cedula FROM clientes WHERE id=%s", (cid,), uno=True)
        filtro = {"cedula": cliente["cedula"] if cliente else "-"}
    try:
        coleccion = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)["distristore"]["historial_pedidos"]
        return jsonify(list(coleccion.find(filtro, {"_id": 0}).sort("pedido_id", -1)))
    except Exception:
        return jsonify({"error": "No se pudo conectar a MongoDB Atlas"}), 503


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PUERTO, threaded=True)
