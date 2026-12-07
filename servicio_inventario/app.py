# =========================================================
# Servicio de INVENTARIO (REST) - Puerto 5003
# CRUD de categorías, productos, sucursales e inventarios
# =========================================================
import os

import psycopg2
from flask import Flask, request, jsonify

from db import consultar, ejecutar
from seguridad import token_requerido

app = Flask(__name__)
app.json.ensure_ascii = False


# ---------- Manejo de errores de base de datos ----------
@app.errorhandler(psycopg2.OperationalError)
def bd_no_disponible(e):
    return jsonify({"error": "La base de datos principal no está disponible. "
                             "No se pueden registrar cambios en este momento."}), 503


@app.errorhandler(psycopg2.errors.UniqueViolation)
def duplicado(e):
    return jsonify({"error": "Registro duplicado"}), 409


@app.errorhandler(psycopg2.errors.ForeignKeyViolation)
def referencia_invalida(e):
    return jsonify({"error": "Referencia inválida (el registro relacionado no existe)"}), 400


@app.errorhandler(psycopg2.errors.CheckViolation)
def valor_invalido(e):
    return jsonify({"error": "Valor no permitido (revise precios, stock o coordenadas)"}), 400


def faltan_campos(datos, campos):
    """Devuelve la lista de campos obligatorios que no llegaron."""
    return [c for c in campos if datos.get(c) in (None, "")]


# =================== CATEGORÍAS ===================
@app.route("/api/categorias", methods=["GET"])
@token_requerido()
def listar_categorias():
    return jsonify(consultar("SELECT * FROM categorias ORDER BY id"))


@app.route("/api/categorias", methods=["POST"])
@token_requerido(["admin"])
def crear_categoria():
    datos = request.get_json(silent=True) or {}
    if faltan_campos(datos, ["nombre"]):
        return jsonify({"error": "El nombre es obligatorio"}), 400
    fila = ejecutar("INSERT INTO categorias (nombre) VALUES (%s) RETURNING *", (datos["nombre"],))
    return jsonify(fila), 201


@app.route("/api/categorias/<int:id>", methods=["PUT"])
@token_requerido(["admin"])
def modificar_categoria(id):
    datos = request.get_json(silent=True) or {}
    if faltan_campos(datos, ["nombre"]):
        return jsonify({"error": "El nombre es obligatorio"}), 400
    fila = ejecutar("UPDATE categorias SET nombre=%s, estado=%s WHERE id=%s RETURNING *",
                    (datos["nombre"], datos.get("estado", True), id))
    if not fila:
        return jsonify({"error": "Categoría no encontrada"}), 404
    return jsonify(fila)


@app.route("/api/categorias/<int:id>", methods=["DELETE"])
@token_requerido(["admin"])
def desactivar_categoria(id):
    # Eliminación lógica: solo se cambia el estado
    fila = ejecutar("UPDATE categorias SET estado=FALSE WHERE id=%s RETURNING *", (id,))
    if not fila:
        return jsonify({"error": "Categoría no encontrada"}), 404
    return jsonify({"mensaje": "Categoría desactivada", "categoria": fila})


# =================== PRODUCTOS ===================
@app.route("/api/productos", methods=["GET"])
@token_requerido()
def listar_productos():
    return jsonify(consultar("""
        SELECT p.*, c.nombre AS categoria
        FROM productos p JOIN categorias c ON c.id = p.categoria_id
        ORDER BY p.id"""))


@app.route("/api/productos/<int:id>", methods=["GET"])
@token_requerido()
def obtener_producto(id):
    fila = consultar("SELECT * FROM productos WHERE id=%s", (id,), uno=True)
    if not fila:
        return jsonify({"error": "Producto no encontrado"}), 404
    return jsonify(fila)


def validar_producto(datos):
    if faltan_campos(datos, ["categoria_id", "nombre", "precio"]):
        return "categoria_id, nombre y precio son obligatorios"
    try:
        if float(datos["precio"]) <= 0:
            return "El precio debe ser mayor a 0"
    except (ValueError, TypeError):
        return "El precio debe ser numérico"
    return None


@app.route("/api/productos", methods=["POST"])
@token_requerido(["admin"])
def crear_producto():
    datos = request.get_json(silent=True) or {}
    error = validar_producto(datos)
    if error:
        return jsonify({"error": error}), 400
    fila = ejecutar("""INSERT INTO productos (categoria_id, nombre, precio)
                       VALUES (%s, %s, %s) RETURNING *""",
                    (datos["categoria_id"], datos["nombre"], datos["precio"]))
    return jsonify(fila), 201


@app.route("/api/productos/<int:id>", methods=["PUT"])
@token_requerido(["admin"])
def modificar_producto(id):
    datos = request.get_json(silent=True) or {}
    error = validar_producto(datos)
    if error:
        return jsonify({"error": error}), 400
    fila = ejecutar("""UPDATE productos SET categoria_id=%s, nombre=%s, precio=%s, estado=%s
                       WHERE id=%s RETURNING *""",
                    (datos["categoria_id"], datos["nombre"], datos["precio"],
                     datos.get("estado", True), id))
    if not fila:
        return jsonify({"error": "Producto no encontrado"}), 404
    return jsonify(fila)


@app.route("/api/productos/<int:id>", methods=["DELETE"])
@token_requerido(["admin"])
def desactivar_producto(id):
    fila = ejecutar("UPDATE productos SET estado=FALSE WHERE id=%s RETURNING *", (id,))
    if not fila:
        return jsonify({"error": "Producto no encontrado"}), 404
    return jsonify({"mensaje": "Producto desactivado", "producto": fila})


# =================== SUCURSALES ===================
@app.route("/api/sucursales", methods=["GET"])
@token_requerido()
def listar_sucursales():
    return jsonify(consultar("SELECT * FROM sucursales ORDER BY id"))


def validar_sucursal(datos):
    if faltan_campos(datos, ["nombre", "ciudad", "direccion", "latitud", "longitud"]):
        return "nombre, ciudad, direccion, latitud y longitud son obligatorios"
    try:
        lat, lng = float(datos["latitud"]), float(datos["longitud"])
    except (ValueError, TypeError):
        return "Latitud y longitud deben ser numéricas"
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return "Coordenadas fuera de rango"
    return None


@app.route("/api/sucursales", methods=["POST"])
@token_requerido(["admin"])
def crear_sucursal():
    datos = request.get_json(silent=True) or {}
    error = validar_sucursal(datos)
    if error:
        return jsonify({"error": error}), 400
    fila = ejecutar("""INSERT INTO sucursales (nombre, ciudad, direccion, latitud, longitud)
                       VALUES (%s, %s, %s, %s, %s) RETURNING *""",
                    (datos["nombre"], datos["ciudad"], datos["direccion"],
                     datos["latitud"], datos["longitud"]))
    return jsonify(fila), 201


@app.route("/api/sucursales/<int:id>", methods=["PUT"])
@token_requerido(["admin"])
def modificar_sucursal(id):
    datos = request.get_json(silent=True) or {}
    error = validar_sucursal(datos)
    if error:
        return jsonify({"error": error}), 400
    fila = ejecutar("""UPDATE sucursales SET nombre=%s, ciudad=%s, direccion=%s,
                       latitud=%s, longitud=%s, estado=%s WHERE id=%s RETURNING *""",
                    (datos["nombre"], datos["ciudad"], datos["direccion"], datos["latitud"],
                     datos["longitud"], datos.get("estado", True), id))
    if not fila:
        return jsonify({"error": "Sucursal no encontrada"}), 404
    return jsonify(fila)


@app.route("/api/sucursales/<int:id>", methods=["DELETE"])
@token_requerido(["admin"])
def desactivar_sucursal(id):
    fila = ejecutar("UPDATE sucursales SET estado=FALSE WHERE id=%s RETURNING *", (id,))
    if not fila:
        return jsonify({"error": "Sucursal no encontrada"}), 404
    return jsonify({"mensaje": "Sucursal desactivada", "sucursal": fila})


@app.route("/api/sucursales/<int:id>/inventario", methods=["GET"])
@token_requerido()
def inventario_sucursal(id):
    sucursal = consultar("SELECT * FROM sucursales WHERE id=%s", (id,), uno=True)
    if not sucursal:
        return jsonify({"error": "Sucursal no encontrada"}), 404
    productos = consultar("""
        SELECT i.id, i.producto_id, p.nombre AS producto, p.precio, i.stock
        FROM inventarios i JOIN productos p ON p.id = i.producto_id
        WHERE i.sucursal_id=%s AND p.estado=TRUE
        ORDER BY p.nombre""", (id,))
    return jsonify({"sucursal": sucursal, "inventario": productos})


# =================== INVENTARIOS ===================
@app.route("/api/inventarios", methods=["GET"])
@token_requerido()
def listar_inventarios():
    return jsonify(consultar("""
        SELECT i.*, s.nombre AS sucursal, p.nombre AS producto
        FROM inventarios i
        JOIN sucursales s ON s.id = i.sucursal_id
        JOIN productos p ON p.id = i.producto_id
        ORDER BY i.sucursal_id, i.producto_id"""))


def validar_inventario(datos):
    if faltan_campos(datos, ["sucursal_id", "producto_id", "stock"]):
        return "sucursal_id, producto_id y stock son obligatorios"
    try:
        if int(datos["stock"]) < 0:
            return "El stock no puede ser negativo"
    except (ValueError, TypeError):
        return "El stock debe ser un número entero"
    return None


@app.route("/api/inventarios", methods=["POST"])
@token_requerido(["admin"])
def crear_inventario():
    datos = request.get_json(silent=True) or {}
    error = validar_inventario(datos)
    if error:
        return jsonify({"error": error}), 400
    # Si ya existe sucursal-producto la BD responde 409 (restricción UNIQUE)
    fila = ejecutar("""INSERT INTO inventarios (sucursal_id, producto_id, stock)
                       VALUES (%s, %s, %s) RETURNING *""",
                    (datos["sucursal_id"], datos["producto_id"], datos["stock"]))
    return jsonify(fila), 201


@app.route("/api/inventarios/<int:id>", methods=["PUT"])
@token_requerido(["admin"])
def modificar_inventario(id):
    datos = request.get_json(silent=True) or {}
    error = validar_inventario(datos)
    if error:
        return jsonify({"error": error}), 400
    fila = ejecutar("""UPDATE inventarios SET sucursal_id=%s, producto_id=%s, stock=%s
                       WHERE id=%s RETURNING *""",
                    (datos["sucursal_id"], datos["producto_id"], datos["stock"], id))
    if not fila:
        return jsonify({"error": "Inventario no encontrado"}), 404
    return jsonify(fila)


@app.route("/api/inventarios/<int:id>", methods=["DELETE"])
@token_requerido(["admin"])
def eliminar_inventario(id):
    # Un registro de inventario no es referenciado por otras tablas,
    # por eso se puede eliminar físicamente.
    fila = ejecutar("DELETE FROM inventarios WHERE id=%s RETURNING *", (id,))
    if not fila:
        return jsonify({"error": "Inventario no encontrado"}), 404
    return jsonify({"mensaje": "Inventario eliminado"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PUERTO", 5003)))
