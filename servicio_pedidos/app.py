# =========================================================
# Servicio de PEDIDOS (REST) - Instancias en puertos 5001 y 5002
# Login (JWT), clientes, pedidos, facturación (llama al SOAP),
# historial replicado (MongoDB) y health.
# Es el ÚNICO servicio que escribe pedidos y descuenta stock.
# =========================================================
import datetime
import os
import xml.etree.ElementTree as ET

import jwt
import psycopg2
import requests
from flask import Flask, request, jsonify, g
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
    # Cabecera para saber qué instancia respondió (útil al probar el balanceo)
    respuesta.headers["X-Instancia"] = INSTANCIA
    return respuesta


# ---------- Manejo de errores de base de datos ----------
@app.errorhandler(psycopg2.OperationalError)
def bd_no_disponible(e):
    return jsonify({"error": "La base de datos principal no está disponible. No se permiten "
                             "nuevas escrituras. Puede consultar el historial replicado "
                             "(solo lectura)."}), 503


@app.errorhandler(psycopg2.errors.UniqueViolation)
def duplicado(e):
    return jsonify({"error": "Registro duplicado"}), 409


# =================== HEALTH ===================
@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"estado": "OK", "instancia": INSTANCIA, "puerto": PUERTO,
                    "hora": datetime.datetime.now().strftime("%H:%M:%S")})


# =================== LOGIN (JWT) ===================
@app.route("/api/auth/login", methods=["POST"])
def login():
    datos = request.get_json(silent=True) or {}
    correo = datos.get("correo")
    password = datos.get("password")
    if not correo or not password:
        return jsonify({"error": "Correo y contraseña son obligatorios"}), 400

    usuario = consultar("SELECT * FROM usuarios WHERE correo=%s AND estado=TRUE", (correo,), uno=True)
    if not usuario or not check_password_hash(usuario["password_hash"], password):
        return jsonify({"error": "Credenciales incorrectas"}), 401

    minutos = int(os.getenv("JWT_EXPIRA_MINUTOS", 60))
    expiracion = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=minutos)
    token = jwt.encode({"id": usuario["id"], "nombre": usuario["nombre"], "correo": usuario["correo"],
                        "rol": usuario["rol"], "exp": expiracion},
                       os.getenv("JWT_SECRET"), algorithm="HS256")
    return jsonify({"token": token, "usuario": usuario["nombre"], "rol": usuario["rol"],
                    "expiracion": expiracion.isoformat()})


# =================== CLIENTES (CRUD) ===================
def validar_cliente(datos):
    for campo in ["cedula", "nombres", "correo", "telefono"]:
        if not datos.get(campo):
            return f"El campo {campo} es obligatorio"
    if len(str(datos["cedula"])) != 10 or not str(datos["cedula"]).isdigit():
        return "La cédula debe tener 10 dígitos"
    if "@" not in datos["correo"]:
        return "Correo no válido"
    return None


@app.route("/api/clientes", methods=["GET"])
@token_requerido()
def listar_clientes():
    cid = cliente_actual()
    if cid is not None:   # el cliente solo ve su propio registro
        return jsonify(consultar("SELECT * FROM clientes WHERE id=%s", (cid,)))
    return jsonify(consultar("SELECT * FROM clientes ORDER BY id"))


@app.route("/api/clientes", methods=["POST"])
@token_requerido(["admin"])
def crear_cliente():
    datos = request.get_json(silent=True) or {}
    error = validar_cliente(datos)
    if error:
        return jsonify({"error": error}), 400
    fila = ejecutar("""INSERT INTO clientes (cedula, nombres, correo, telefono)
                       VALUES (%s, %s, %s, %s) RETURNING *""",
                    (datos["cedula"], datos["nombres"], datos["correo"], datos["telefono"]))
    return jsonify(fila), 201


@app.route("/api/clientes/<int:id>", methods=["PUT"])
@token_requerido(["admin"])
def modificar_cliente(id):
    datos = request.get_json(silent=True) or {}
    error = validar_cliente(datos)
    if error:
        return jsonify({"error": error}), 400
    fila = ejecutar("""UPDATE clientes SET cedula=%s, nombres=%s, correo=%s, telefono=%s, estado=%s
                       WHERE id=%s RETURNING *""",
                    (datos["cedula"], datos["nombres"], datos["correo"], datos["telefono"],
                     datos.get("estado", True), id))
    if not fila:
        return jsonify({"error": "Cliente no encontrado"}), 404
    return jsonify(fila)


@app.route("/api/clientes/<int:id>", methods=["DELETE"])
@token_requerido(["admin"])
def desactivar_cliente(id):
    fila = ejecutar("UPDATE clientes SET estado=FALSE WHERE id=%s RETURNING *", (id,))
    if not fila:
        return jsonify({"error": "Cliente no encontrado"}), 404
    return jsonify({"mensaje": "Cliente desactivado", "cliente": fila})


# =================== PEDIDOS ===================
def armar_evento(pedido_id):
    """Datos del pedido que se envían a Kafka para replicarlos en MongoDB."""
    pedido = consultar("""
        SELECT p.id AS pedido_id, p.fecha, p.total, p.distancia_km, p.estado,
               p.direccion_destino, p.latitud_destino, p.longitud_destino,
               c.cedula, c.nombres AS cliente, s.nombre AS sucursal
        FROM pedidos p JOIN clientes c ON c.id = p.cliente_id
                       JOIN sucursales s ON s.id = p.sucursal_id
        WHERE p.id=%s""", (pedido_id,), uno=True)
    pedido["detalles"] = consultar("""
        SELECT pr.nombre AS producto, d.cantidad, d.precio, d.subtotal
        FROM detalle_pedido d JOIN productos pr ON pr.id = d.producto_id
        WHERE d.pedido_id=%s""", (pedido_id,))
    return pedido


@app.route("/api/pedidos", methods=["POST"])
@token_requerido()
def crear_pedido():
    """
    Body esperado:
    {
      "cliente_id": 1,
      "productos": [{"producto_id": 1, "cantidad": 2}],
      "destino": {"direccion": "Ficoa, Ambato", "latitud": -1.23, "longitud": -78.63}
    }
    """
    datos = request.get_json(silent=True) or {}
    cliente_id = datos.get("cliente_id")
    items = datos.get("productos") or []
    destino = datos.get("destino") or {}

    # El cliente solo puede hacer pedidos a su nombre
    cid = cliente_actual()
    if cid is not None:
        if not cid:
            return jsonify({"error": "Su usuario no tiene un cliente asociado"}), 403
        cliente_id = cid

    # ---- 1. Validaciones ----
    if not cliente_id or not items:
        return jsonify({"error": "cliente_id y productos son obligatorios"}), 400
    if not destino.get("direccion") or destino.get("latitud") is None or destino.get("longitud") is None:
        return jsonify({"error": "Debe seleccionar el destino de entrega en el mapa"}), 400

    cantidades = {}   # producto_id -> cantidad (si se repite un producto se suma)
    for item in items:
        try:
            producto_id = int(item.get("producto_id"))
            cantidad = int(item.get("cantidad"))
        except (TypeError, ValueError):
            return jsonify({"error": "producto_id y cantidad deben ser enteros"}), 400
        if cantidad <= 0:
            return jsonify({"error": "La cantidad debe ser mayor a 0"}), 400
        cantidades[producto_id] = cantidades.get(producto_id, 0) + cantidad

    cliente = consultar("SELECT * FROM clientes WHERE id=%s AND estado=TRUE", (cliente_id,), uno=True)
    if not cliente:
        return jsonify({"error": "Cliente no existe o está inactivo"}), 400

    productos = consultar("SELECT * FROM productos WHERE id = ANY(%s)", (list(cantidades),))
    productos = {p["id"]: p for p in productos}
    for producto_id in cantidades:
        if producto_id not in productos:
            return jsonify({"error": f"El producto {producto_id} no existe"}), 400
        if not productos[producto_id]["estado"]:
            return jsonify({"error": f"El producto {productos[producto_id]['nombre']} está inactivo"}), 400

    # ---- 2. Total calculado en el servidor (precios de la BD) ----
    detalles = []
    total = 0
    for producto_id in sorted(cantidades):   # orden fijo para evitar bloqueos cruzados
        precio = productos[producto_id]["precio"]
        subtotal = round(precio * cantidades[producto_id], 2)
        total += subtotal
        detalles.append((producto_id, cantidades[producto_id], precio, subtotal))

    # ---- 3. Sucursales ordenadas por distancia (servicio de logística) ----
    try:
        r = requests.post(f"{LOGISTICA_URL}/api/logistica/distancias",
                          json={"latitud": destino["latitud"], "longitud": destino["longitud"]},
                          headers={"Authorization": request.headers["Authorization"]}, timeout=5)
        r.raise_for_status()
        sucursales = r.json()
    except requests.RequestException:
        return jsonify({"error": "El servicio de logística no está disponible"}), 503

    # ---- 4. Transacción: probar sucursal por sucursal (de la más cercana) ----
    conn = conectar()
    try:
        cur = conn.cursor()
        for sucursal in sucursales:
            hay_stock = True
            for producto_id, cantidad, precio, subtotal in detalles:
                # Descuento atómico: solo resta si alcanza el stock.
                # Si otro pedido está usando la misma fila, PostgreSQL lo hace esperar
                # y luego vuelve a evaluar "stock >= cantidad".
                cur.execute("""UPDATE inventarios SET stock = stock - %s
                               WHERE sucursal_id=%s AND producto_id=%s AND stock >= %s""",
                            (cantidad, sucursal["sucursal_id"], producto_id, cantidad))
                if cur.rowcount == 0:
                    hay_stock = False
                    break

            if not hay_stock:
                conn.rollback()   # se deshace lo descontado en esta sucursal
                continue

            cur.execute("""INSERT INTO pedidos (cliente_id, sucursal_id, total, distancia_km,
                               direccion_destino, latitud_destino, longitud_destino)
                           VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                        (cliente_id, sucursal["sucursal_id"], round(total, 2), sucursal["distancia_km"],
                         destino["direccion"], destino["latitud"], destino["longitud"]))
            pedido_id = cur.fetchone()["id"]
            for producto_id, cantidad, precio, subtotal in detalles:
                cur.execute("""INSERT INTO detalle_pedido (pedido_id, producto_id, cantidad, precio, subtotal)
                               VALUES (%s, %s, %s, %s, %s)""",
                            (pedido_id, producto_id, cantidad, precio, subtotal))
            conn.commit()   # <- aquí el pedido queda confirmado
            break
        else:
            conn.rollback()
            return jsonify({"error": "Stock insuficiente: ninguna sucursal tiene todos los productos solicitados"}), 409
    finally:
        conn.close()

    # ---- 5. Solo después del COMMIT se publica el evento en Kafka ----
    publicar_pedido(armar_evento(pedido_id))

    # ---- 6. Facturar (SOAP) y despachar. Si falla, el pedido queda pendiente ----
    resultado, codigo = facturar_y_despachar(pedido_id)
    return jsonify({
        "mensaje": "Pedido confirmado",
        "pedido_id": pedido_id,
        "sucursal_asignada": sucursal["nombre"],
        "distancia_km": sucursal["distancia_km"],
        "total": round(total, 2),
        "facturacion": resultado,
        "atendido_por": INSTANCIA,
    }), 201


@app.route("/api/pedidos", methods=["GET"])
@token_requerido()
def listar_pedidos():
    return jsonify(consultar("""
        SELECT p.*, c.nombres AS cliente, s.nombre AS sucursal
        FROM pedidos p JOIN clientes c ON c.id = p.cliente_id
                       JOIN sucursales s ON s.id = p.sucursal_id
        WHERE %s IS NULL OR p.cliente_id = %s
        ORDER BY p.id DESC""", (cliente_actual(),) * 2))


@app.route("/api/pedidos/<int:id>", methods=["GET"])
@token_requerido()
def obtener_pedido(id):
    pedido = consultar("""
        SELECT p.*, c.nombres AS cliente, c.cedula, s.nombre AS sucursal,
               s.latitud AS latitud_sucursal, s.longitud AS longitud_sucursal
        FROM pedidos p JOIN clientes c ON c.id = p.cliente_id
                       JOIN sucursales s ON s.id = p.sucursal_id
        WHERE p.id=%s""", (id,), uno=True)
    if not pedido:
        return jsonify({"error": "Pedido no encontrado"}), 404
    cid = cliente_actual()
    if cid is not None and pedido["cliente_id"] != cid:
        return jsonify({"error": "No tiene permisos para ver este pedido"}), 403
    pedido["detalles"] = consultar("""
        SELECT d.*, pr.nombre AS producto FROM detalle_pedido d
        JOIN productos pr ON pr.id = d.producto_id WHERE d.pedido_id=%s""", (id,))
    pedido["factura"] = consultar("SELECT * FROM facturas WHERE pedido_id=%s", (id,), uno=True)
    pedido["despacho"] = consultar("SELECT * FROM despachos WHERE pedido_id=%s", (id,), uno=True)
    return jsonify(pedido)


# =================== FACTURACIÓN (cliente SOAP) ===================
def llamar_soap(pedido, detalles):
    """Arma el sobre SOAP, lo envía al servicio de facturación y lee la respuesta."""
    ns_soap = "http://schemas.xmlsoap.org/soap/envelope/"
    ns_fac = "http://distristore.com/facturacion"
    sobre = ET.Element(f"{{{ns_soap}}}Envelope")
    body = ET.SubElement(sobre, f"{{{ns_soap}}}Body")
    op = ET.SubElement(body, f"{{{ns_fac}}}GenerarFactura")
    ET.SubElement(op, f"{{{ns_fac}}}pedidoId").text = str(pedido["id"])
    ET.SubElement(op, f"{{{ns_fac}}}clienteNombre").text = pedido["cliente"]
    ET.SubElement(op, f"{{{ns_fac}}}clienteCedula").text = pedido["cedula"]
    lista = ET.SubElement(op, f"{{{ns_fac}}}productos")
    for d in detalles:
        p = ET.SubElement(lista, f"{{{ns_fac}}}producto")
        ET.SubElement(p, f"{{{ns_fac}}}nombre").text = d["producto"]
        ET.SubElement(p, f"{{{ns_fac}}}cantidad").text = str(d["cantidad"])
        ET.SubElement(p, f"{{{ns_fac}}}precio").text = f"{d['precio']:.2f}"

    r = requests.post(FACTURACION_URL, data=ET.tostring(sobre, encoding="utf-8"),
                      headers={"Content-Type": "text/xml; charset=utf-8",
                               "SOAPAction": "GenerarFactura"}, timeout=5)
    raiz = ET.fromstring(r.content)
    fault = raiz.find(f".//{{{ns_soap}}}Fault")
    if fault is not None:
        raise Exception(fault.findtext("faultstring"))
    resp = raiz.find(f".//{{{ns_fac}}}GenerarFacturaResponse")
    return {
        "numero": resp.findtext(f"{{{ns_fac}}}numero"),
        "subtotal": float(resp.findtext(f"{{{ns_fac}}}subtotal")),
        "impuesto": float(resp.findtext(f"{{{ns_fac}}}impuesto")),
        "total": float(resp.findtext(f"{{{ns_fac}}}total")),
        "xml": resp.findtext(f"{{{ns_fac}}}xmlFactura"),
    }


def facturar_y_despachar(pedido_id):
    """Genera la factura (si no existe) y luego registra el despacho.
    Nunca vuelve a tocar el stock, por eso se puede reintentar sin problema."""
    pedido = consultar("""SELECT p.*, c.nombres AS cliente, c.cedula FROM pedidos p
                          JOIN clientes c ON c.id = p.cliente_id WHERE p.id=%s""",
                       (pedido_id,), uno=True)
    if not pedido:
        return {"error": "Pedido no encontrado"}, 404

    factura = consultar("SELECT * FROM facturas WHERE pedido_id=%s", (pedido_id,), uno=True)
    if not factura:
        detalles = consultar("""SELECT d.*, pr.nombre AS producto FROM detalle_pedido d
                                JOIN productos pr ON pr.id = d.producto_id
                                WHERE d.pedido_id=%s""", (pedido_id,))
        try:
            f = llamar_soap(pedido, detalles)
        except Exception as e:
            print(f"[SOAP] Error al facturar pedido {pedido_id}: {e}")
            return {"estado": "PENDIENTE_FACTURA",
                    "error": "No se pudo facturar. El pedido quedó pendiente, puede reintentar."}, 502

        conn = conectar()
        try:
            cur = conn.cursor()
            # UNIQUE(pedido_id) + ON CONFLICT: aunque lleguen dos reintentos a la vez, solo hay una factura
            cur.execute("""INSERT INTO facturas (pedido_id, numero, subtotal, impuesto, total, xml)
                           VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (pedido_id) DO NOTHING""",
                        (pedido_id, f["numero"], f["subtotal"], f["impuesto"], f["total"], f["xml"]))
            cur.execute("UPDATE pedidos SET estado='FACTURADO' WHERE id=%s", (pedido_id,))
            conn.commit()
        finally:
            conn.close()
        factura = consultar("SELECT * FROM facturas WHERE pedido_id=%s", (pedido_id,), uno=True)
        publicar_pedido(armar_evento(pedido_id))   # actualiza el estado en el historial

    # Despacho: solo después de facturar
    try:
        r = requests.post(f"{LOGISTICA_URL}/api/despachos", json={"pedido_id": pedido_id},
                          headers={"Authorization": request.headers["Authorization"]}, timeout=5)
        r.raise_for_status()
        despacho = r.json()
    except requests.RequestException:
        return {"estado": "FACTURADO", "factura": factura,
                "error": "Factura generada, pero no se pudo registrar el despacho. Reintente."}, 502

    return {"estado": "FACTURADO", "factura": factura, "despacho": despacho}, 200


@app.route("/api/pedidos/<int:id>/facturar", methods=["POST"])
@token_requerido()
def facturar(id):
    """Genera o reintenta la factura. Si ya existe, devuelve la misma (no duplica)."""
    cid = cliente_actual()
    if cid is not None:
        dueno = consultar("SELECT cliente_id FROM pedidos WHERE id=%s", (id,), uno=True)
        if dueno and dueno["cliente_id"] != cid:
            return jsonify({"error": "No tiene permisos para este pedido"}), 403
    resultado, codigo = facturar_y_despachar(id)
    return jsonify(resultado), codigo


@app.route("/api/facturas", methods=["GET"])
@token_requerido()
def listar_facturas():
    return jsonify(consultar("""
        SELECT f.id, f.pedido_id, f.numero, f.subtotal, f.impuesto, f.total, c.nombres AS cliente
        FROM facturas f JOIN pedidos p ON p.id = f.pedido_id
                        JOIN clientes c ON c.id = p.cliente_id
        WHERE %s IS NULL OR p.cliente_id = %s
        ORDER BY f.id DESC""", (cliente_actual(),) * 2))


# =================== HISTORIAL REPLICADO (MongoDB Atlas, solo lectura) ===================
def coleccion_historial():
    cliente = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)
    return cliente["distristore"]["historial_pedidos"]


@app.route("/api/historial", methods=["GET"])
@token_requerido()
def historial():
    filtro = {}
    cid = cliente_actual()
    if cid is not None:   # el cliente solo ve su historial (se filtra por su cédula)
        fila = consultar("SELECT cedula FROM clientes WHERE id=%s", (cid,), uno=True)
        filtro = {"cedula": fila["cedula"] if fila else "-"}
    try:
        datos = list(coleccion_historial().find(filtro, {"_id": 0}).sort("pedido_id", -1))
    except Exception:
        return jsonify({"error": "No se pudo conectar a MongoDB Atlas"}), 503
    return jsonify(datos)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PUERTO, threaded=True)
