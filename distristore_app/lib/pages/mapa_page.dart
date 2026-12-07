import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import '../api.dart';
import 'botones_zoom.dart';

/// Mapa con las sucursales (marcadores obtenidos desde la API).
/// Al tocar una sucursal se consulta su inventario.
class MapaPage extends StatefulWidget {
  const MapaPage({super.key});

  @override
  State<MapaPage> createState() => _MapaPageState();
}

class _MapaPageState extends State<MapaPage> {
  List<dynamic> sucursales = [];

  @override
  void initState() {
    super.initState();
    cargar();
  }

  Future<void> cargar() async {
    try {
      final datos = await Api.get("/api/sucursales");
      setState(() => sucursales = datos.where((s) => s["estado"] == true).toList());
    } catch (e) {
      if (!mounted) return;
      mostrarMensaje(context, mensajeError(e));
    }
  }

  Future<void> verInventario(Map sucursal) async {
    try {
      final datos = await Api.get("/api/sucursales/${sucursal['id']}/inventario");
      if (!mounted) return;
      final inventario = datos["inventario"] as List;
      showModalBottomSheet(
        context: context,
        builder: (_) => Column(
          children: [
            ListTile(
              leading: const Icon(Icons.store),
              title: Text(sucursal["nombre"]),
              subtitle: Text("${sucursal['ciudad']} - ${sucursal['direccion']}"),
            ),
            Expanded(
              child: ListView(
                children: inventario
                    .map((p) => ListTile(
                          dense: true,
                          title: Text(p["producto"]),
                          trailing: Text("Stock: ${p['stock']}"),
                        ))
                    .toList(),
              ),
            ),
          ],
        ),
      );
    } catch (e) {
      if (!mounted) return;
      mostrarMensaje(context, mensajeError(e));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text("Mapa de sucursales")),
      body: FlutterMap(
        options: const MapOptions(initialCenter: LatLng(-1.0, -78.6), initialZoom: 8),
        children: [
          TileLayer(
            urlTemplate: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            userAgentPackageName: "com.example.distristore_app",
          ),
          MarkerLayer(
            markers: sucursales
                .map((s) => Marker(
                      point: LatLng((s["latitud"] as num).toDouble(), (s["longitud"] as num).toDouble()),
                      width: 120,
                      height: 60,
                      child: GestureDetector(
                        onTap: () => verInventario(s),
                        child: Column(
                          children: [
                            const Icon(Icons.store, color: Colors.indigo, size: 32),
                            Text(s["nombre"],
                                style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold)),
                          ],
                        ),
                      ),
                    ))
                .toList(),
          ),
          const BotonesZoom(),
        ],
      ),
    );
  }
}
