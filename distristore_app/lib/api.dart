import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

/// Todas las llamadas pasan por la IP VIRTUAL (Keepalived + NGINX).
/// Esta dirección NO cambia durante las pruebas de balanceo y failover.
class Api {
  static const String baseUrl = "http://192.168.100.200";

  static String token = "";
  static String rol = "";
  static String usuario = "";

  static bool get esAdmin => rol == "admin";

  static Map<String, String> get _headers => {
        "Content-Type": "application/json",
        if (token.isNotEmpty) "Authorization": "Bearer $token",
      };

  static dynamic _procesar(http.Response r) {
    final cuerpo = r.body.isEmpty ? null : jsonDecode(utf8.decode(r.bodyBytes));
    if (r.statusCode >= 200 && r.statusCode < 300) return cuerpo;
    if (cuerpo is Map && cuerpo["error"] != null)
      throw Exception(cuerpo["error"]);
    throw Exception("Error ${r.statusCode}");
  }

  static Uri _url(String ruta) => Uri.parse("$baseUrl$ruta");
  static const _espera = Duration(seconds: 60); // el pedido hace varias consultas a Supabase

  static Future<dynamic> get(String ruta) async =>
      _procesar(await http.get(_url(ruta), headers: _headers).timeout(_espera));

  static Future<dynamic> post(String ruta,
          [Map<String, dynamic>? datos]) async =>
      _procesar(await http
          .post(_url(ruta), headers: _headers, body: jsonEncode(datos ?? {}))
          .timeout(_espera));

  static Future<dynamic> put(String ruta, Map<String, dynamic> datos) async =>
      _procesar(await http
          .put(_url(ruta), headers: _headers, body: jsonEncode(datos))
          .timeout(_espera));

  static Future<dynamic> delete(String ruta) async => _procesar(
      await http.delete(_url(ruta), headers: _headers).timeout(_espera));

  static Future<void> login(String correo, String password) async {
    final datos =
        await post("/api/auth/login", {"correo": correo, "password": password});
    token = datos["token"];
    rol = datos["rol"];
    usuario = datos["usuario"];
  }
}

/// Quita el "Exception: " del mensaje para mostrarlo al usuario
String mensajeError(Object e) => e.toString().replaceFirst("Exception: ", "");

void mostrarMensaje(BuildContext context, String texto) {
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(texto)));
}
