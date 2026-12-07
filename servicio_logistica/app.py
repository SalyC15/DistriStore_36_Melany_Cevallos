# =========================================================
# Servicio de LOGÍSTICA (REST) - Puerto 5005
# Calcula distancias destino-sucursal y registra despachos
# =========================================================
import math
import os

import psycopg2
from flask import Flask, request, jsonify

from db import consultar, ejecutar
from seguridad import token_requerido, cliente_actual

app = Flask(__name__)
app.json.ensure_ascii = False


@app.errorhandler(psycopg2.OperationalError)
def bd_no_disponible(e):
    return jsonify({"error": "La base de datos principal no está disponible."}), 503


def distancia_km(lat1, lon1, lat2, lon2):
    """Fórmula de Haversine: distancia aproximada en línea recta (km)."""
    radio_tierra = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2)
    return radio_tierra * 2 * math.asin(math.sqrt(a))


@app.route("/api/logistica/distancias", methods=["POST"])
@token_requerido()
def distancias():
    """Recibe el destino y devuelve las sucursales activas ordenadas de la más cercana a la más lejana."""
    datos = request.get_json(silent=True) or {}
    try:
        lat = float(datos["latitud"])
        lng = float(datos["longitud"])
    except (KeyError, ValueError, TypeError):
        return jsonify({"error": "latitud y longitud son obligatorias y numéricas"}), 400

    sucursales = consultar("SELECT * FROM sucursales WHERE estado=TRUE")
    resultado = []
    for s in sucursales:
        km = distancia_km(lat, lng, s["latitud"], s["longitud"])
        resultado.append({"sucursal_id": s["id"], "nombre": s["nombre"],
                          "ciudad": s["ciudad"], "distancia_km": round(km, 2)})
    resultado.sort(key=lambda x: x["distancia_km"])
    return jsonify(resultado)


@app.route("/api/despachos", methods=["POST"])
@token_requerido()
def registrar_despacho():
    """Registra el despacho de un pedido. Solo se permite si el pedido ya fue facturado."""
    datos = request.get_json(silent=True) or {}
    pedido_id = datos.get("pedido_id")
    pedido = consultar("SELECT * FROM pedidos WHERE id=%s", (pedido_id,), uno=True)
    if not pedido:
        return jsonify({"error": "Pedido no encontrado"}), 404
    cid = cliente_actual()
    if cid is not None and pedido["cliente_id"] != cid:
        return jsonify({"error": "No tiene permisos para este pedido"}), 403

    factura = consultar("SELECT id FROM facturas WHERE pedido_id=%s", (pedido_id,), uno=True)
    if not factura:
        return jsonify({"error": "No se puede despachar un pedido sin factura"}), 409

    costo_envio = round(2.00 + 0.30 * pedido["distancia_km"], 2)   # $2 base + $0.30 por km
    # ON CONFLICT: si el despacho ya existe no se crea otro
    ejecutar("""INSERT INTO despachos (pedido_id, direccion, latitud_destino, longitud_destino, costo_envio)
                VALUES (%s, %s, %s, %s, %s) ON CONFLICT (pedido_id) DO NOTHING""",
             (pedido_id, pedido["direccion_destino"], pedido["latitud_destino"],
              pedido["longitud_destino"], costo_envio))
    despacho = consultar("SELECT * FROM despachos WHERE pedido_id=%s", (pedido_id,), uno=True)
    return jsonify(despacho), 201


@app.route("/api/despachos", methods=["GET"])
@token_requerido()
def listar_despachos():
    return jsonify(consultar("""
        SELECT d.*, c.nombres AS cliente, s.nombre AS sucursal
        FROM despachos d
        JOIN pedidos p ON p.id = d.pedido_id
        JOIN clientes c ON c.id = p.cliente_id
        JOIN sucursales s ON s.id = p.sucursal_id
        WHERE %s IS NULL OR p.cliente_id = %s
        ORDER BY d.id DESC""", (cliente_actual(),) * 2))


@app.route("/api/despachos/<int:id>", methods=["GET"])
@token_requerido()
def obtener_despacho(id):
    despacho = consultar("""
        SELECT d.*, c.nombres AS cliente, s.nombre AS sucursal,
               s.latitud AS latitud_sucursal, s.longitud AS longitud_sucursal, p.cliente_id
        FROM despachos d
        JOIN pedidos p ON p.id = d.pedido_id
        JOIN clientes c ON c.id = p.cliente_id
        JOIN sucursales s ON s.id = p.sucursal_id
        WHERE d.id=%s""", (id,), uno=True)
    if not despacho:
        return jsonify({"error": "Despacho no encontrado"}), 404
    cid = cliente_actual()
    if cid is not None and despacho["cliente_id"] != cid:
        return jsonify({"error": "No tiene permisos para ver este despacho"}), 403
    return jsonify(despacho)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PUERTO", 5005)))
