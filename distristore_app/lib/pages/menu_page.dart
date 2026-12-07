import 'package:flutter/material.dart';
import '../api.dart';
import 'consultas_page.dart';
import 'crud_page.dart';
import 'login_page.dart';
import 'mapa_page.dart';
import 'pedido_page.dart';

class MenuPage extends StatelessWidget {
  const MenuPage({super.key});

  void abrir(BuildContext context, Widget pagina) {
    Navigator.push(context, MaterialPageRoute(builder: (_) => pagina));
  }

  /// Muestra qué instancia de pedidos respondió (sirve para probar el balanceo)
  Future<void> verificarHealth(BuildContext context) async {
    try {
      final datos = await Api.get("/api/health");
      if (!context.mounted) return;
      mostrarMensaje(context, "Respondió: ${datos['instancia']} (puerto ${datos['puerto']}) - ${datos['hora']}");
    } catch (e) {
      if (!context.mounted) return;
      mostrarMensaje(context, mensajeError(e));
    }
  }

  @override
  Widget build(BuildContext context) {
    // Pantallas solo para el administrador (CRUD)
    final opcionesAdmin = <Map<String, dynamic>>[
      {
        "titulo": "Categorías",
        "icono": Icons.category,
        "pagina": const CrudPage(
          titulo: "Categorías",
          ruta: "/api/categorias",
          campos: [Campo("nombre", "Nombre")],
        ),
      },
      {
        "titulo": "Productos",
        "icono": Icons.inventory_2,
        "pagina": const CrudPage(
          titulo: "Productos",
          ruta: "/api/productos",
          campos: [
            Campo("categoria_id", "ID categoría", numero: true),
            Campo("nombre", "Nombre"),
            Campo("precio", "Precio", numero: true),
          ],
        ),
      },
      {
        "titulo": "Sucursales",
        "icono": Icons.store,
        "pagina": const CrudPage(
          titulo: "Sucursales",
          ruta: "/api/sucursales",
          campos: [
            Campo("nombre", "Nombre"),
            Campo("ciudad", "Ciudad"),
            Campo("direccion", "Dirección"),
            Campo("latitud", "Latitud", numero: true),
            Campo("longitud", "Longitud", numero: true),
          ],
        ),
      },
      {
        "titulo": "Clientes",
        "icono": Icons.people,
        "pagina": const CrudPage(
          titulo: "Clientes",
          ruta: "/api/clientes",
          campos: [
            Campo("cedula", "Cédula"),
            Campo("nombres", "Nombres"),
            Campo("correo", "Correo"),
            Campo("telefono", "Teléfono"),
          ],
        ),
      },
      {
        "titulo": "Inventarios",
        "icono": Icons.warehouse,
        "pagina": const CrudPage(
          titulo: "Inventarios",
          ruta: "/api/inventarios",
          campos: [
            Campo("sucursal_id", "ID sucursal", numero: true),
            Campo("producto_id", "ID producto", numero: true),
            Campo("stock", "Stock", numero: true),
          ],
        ),
      },
    ];

    // Pantallas para todos (admin y cliente)
    final opcionesComunes = <Map<String, dynamic>>[
      {"titulo": "Mapa de sucursales", "icono": Icons.map, "pagina": const MapaPage()},
      {"titulo": "Nuevo pedido", "icono": Icons.add_shopping_cart, "pagina": const PedidoPage()},
      {"titulo": "Consultas", "icono": Icons.receipt_long, "pagina": const ConsultasPage()},
    ];

    // El cliente solo ve el mapa, su nuevo pedido y sus consultas; el admin ve todo
    final opciones = [if (Api.esAdmin) ...opcionesAdmin, ...opcionesComunes];

    return Scaffold(
      appBar: AppBar(
        title: Text("Hola, ${Api.usuario} (${Api.rol})"),
        actions: [
          IconButton(
            tooltip: "Health / instancia",
            icon: const Icon(Icons.favorite),
            onPressed: () => verificarHealth(context),
          ),
          IconButton(
            tooltip: "Salir",
            icon: const Icon(Icons.logout),
            onPressed: () {
              Api.token = "";
              Api.rol = "";
              Navigator.pushReplacement(
                  context, MaterialPageRoute(builder: (_) => const LoginPage()));
            },
          ),
        ],
      ),
      body: GridView.count(
        crossAxisCount: 2,
        padding: const EdgeInsets.all(16),
        crossAxisSpacing: 12,
        mainAxisSpacing: 12,
        children: opciones.map((o) {
          return Card(
            child: InkWell(
              onTap: () => abrir(context, o["pagina"] as Widget),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(o["icono"] as IconData, size: 48),
                  const SizedBox(height: 8),
                  Text(o["titulo"] as String, textAlign: TextAlign.center),
                ],
              ),
            ),
          );
        }).toList(),
      ),
    );
  }
}
