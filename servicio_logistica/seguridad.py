# Validación de JWT (mismo archivo en los servicios que lo necesitan)
import os
from functools import wraps

import jwt
from flask import request, jsonify, g


def token_requerido(roles=None):
    """Protege un endpoint. roles=None -> cualquier usuario logueado."""
    def decorador(funcion):
        @wraps(funcion)
        def envoltura(*args, **kwargs):
            auth = request.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return jsonify({"error": "No autorizado. Token no enviado"}), 401
            token = auth[7:]
            try:
                datos = jwt.decode(token, os.getenv("JWT_SECRET"), algorithms=["HS256"])
            except jwt.ExpiredSignatureError:
                return jsonify({"error": "Token expirado, inicie sesión nuevamente"}), 401
            except jwt.InvalidTokenError:
                return jsonify({"error": "Token inválido"}), 401

            if roles and datos.get("rol") not in roles:
                return jsonify({"error": "No tiene permisos para esta operación"}), 403

            g.usuario = datos
            return funcion(*args, **kwargs)
        return envoltura
    return decorador


def cliente_actual():
    """Rol cliente: devuelve el id de SU registro en la tabla clientes (se enlaza por correo).
    Rol admin: devuelve None (puede ver todo). Si el cliente no tiene registro devuelve 0."""
    if g.usuario.get("rol") == "admin":
        return None
    from db import consultar
    fila = consultar("SELECT id FROM clientes WHERE correo=%s AND estado=TRUE",
                     (g.usuario.get("correo"),), uno=True)
    return fila["id"] if fila else 0
