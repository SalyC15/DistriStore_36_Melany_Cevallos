import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import '../api.dart';

class ConsultasPage extends StatelessWidget {
  const ConsultasPage({super.key});

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 4,
      child: Scaffold(
        appBar: AppBar(
          title: const Text("Consultas"),
          bottom: const TabBar(isScrollable: true, tabs: [
            Tab(text: "Pedidos"),
            Tab(text: "Facturas"),
            Tab(text: "Despachos"),
            Tab(text: "Historial (Mongo)"),
          ]),
        ),
        body: TabBarView(children: [
          Lista(
            ruta: "/api/pedidos",
            titulo: (p) => "Pedido #${p['id']} - ${p['cliente']}",
            subtitulo: (p) => "${p['sucursal']} | \$${p['total']} | ${p['estado']}",
            alTocar: (context, p) => Navigator.push(context,
                MaterialPageRoute(builder: (_) => DetallePedidoPage(pedidoId: p["id"]))),
          ),
          Lista(
            ruta: "/api/facturas",
            titulo: (f) => "${f['numero']} - ${f['cliente']}",
            subtitulo: (f) => "Pedido #${f['pedido_id']} | Subtotal \$${f['subtotal']} | "
                "IVA \$${f['impuesto']} | Total \$${f['total']}",
            alTocar: (context, f) => Navigator.push(context,
                MaterialPageRoute(builder: (_) => DetallePedidoPage(pedidoId: f["pedido_id"]))),
          ),
          Lista(
            ruta: "/api/despachos",
            titulo: (d) => "Despacho #${d['id']} - Pedido #${d['pedido_id']}",
            subtitulo: (d) => "${d['estado']} | ${d['direccion']} | Envío \$${d['costo_envio']}",
            alTocar: (context, d) => Navigator.push(context,
                MaterialPageRoute(builder: (_) => DetallePedidoPage(pedidoId: d["pedido_id"]))),
          ),
          Lista(
            ruta: "/api/historial",
            titulo: (h) => "Pedido #${h['pedido_id']} - ${h['cliente']}",
            subtitulo: (h) => "${h['sucursal']} | \$${h['total']} | ${h['estado']} (solo lectura)",
          ),
        ]),
      ),
    );
  }
}

/// Lista sencilla que carga datos de una ruta de la API
class Lista extends StatefulWidget {
  final String ruta;
  final String Function(Map) titulo;
  final String Function(Map) subtitulo;
  final void Function(BuildContext, Map)? alTocar;

  const Lista({super.key, required this.ruta, required this.titulo, required this.subtitulo, this.alTocar});

  @override
  State<Lista> createState() => _ListaState();
}

class _ListaState extends State<Lista> {
  List<dynamic> datos = [];
  String error = "";
  bool cargando = true;

  @override
  void initState() {
    super.initState();
    cargar();
  }

  Future<void> cargar() async {
    setState(() {
      cargando = true;
      error = "";
    });
    try {
      final r = await Api.get(widget.ruta);
      setState(() => datos = r);
    } catch (e) {
      setState(() => error = mensajeError(e));
    } finally {
      if (mounted) setState(() => cargando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (cargando) return const Center(child: CircularProgressIndicator());
    if (error.isNotEmpty) {
      return Center(child: Text(error, style: const TextStyle(color: Colors.red)));
    }
    return RefreshIndicator(
      onRefresh: cargar,
      child: ListView.builder(
        itemCount: datos.length,
        itemBuilder: (context, i) {
          final item = datos[i] as Map;
          return Card(
            child: ListTile(
              title: Text(widget.titulo(item)),
              subtitle: Text(widget.subtitulo(item)),
              onTap: widget.alTocar == null ? null : () => widget.alTocar!(context, item),
            ),
          );
        },
      ),
    );
  }
}

/// Detalle de un pedido con su factura (XML) y despacho
class DetallePedidoPage extends StatefulWidget {
  final int pedidoId;
  const DetallePedidoPage({super.key, required this.pedidoId});

  @override
  State<DetallePedidoPage> createState() => _DetallePedidoPageState();
}

class _DetallePedidoPageState extends State<DetallePedidoPage> {
  Map? pedido;
  bool facturando = false;

  @override
  void initState() {
    super.initState();
    cargar();
  }

  Future<void> cargar() async {
    try {
      final r = await Api.get("/api/pedidos/${widget.pedidoId}");
      setState(() => pedido = r);
    } catch (e) {
      if (!mounted) return;
      mostrarMensaje(context, mensajeError(e));
    }
  }

  Future<void> facturar() async {
    setState(() => facturando = true);
    try {
      final r = await Api.post("/api/pedidos/${widget.pedidoId}/facturar");
      if (!mounted) return;
      mostrarMensaje(context, "Factura ${r['factura']['numero']} - despacho registrado");
    } catch (e) {
      if (!mounted) return;
      mostrarMensaje(context, mensajeError(e));
    } finally {
      if (mounted) setState(() => facturando = false);
      cargar();
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = pedido;
    if (p == null) {
      return Scaffold(
        appBar: AppBar(title: Text("Pedido #${widget.pedidoId}")),
        body: const Center(child: CircularProgressIndicator()),
      );
    }
    final factura = p["factura"];
    final despacho = p["despacho"];
    final destino = LatLng((p["latitud_destino"] as num).toDouble(), (p["longitud_destino"] as num).toDouble());
    final sucursal = LatLng((p["latitud_sucursal"] as num).toDouble(), (p["longitud_sucursal"] as num).toDouble());

    return Scaffold(
      appBar: AppBar(title: Text("Pedido #${p['id']}")),
      body: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          Text("Cliente: ${p['cliente']} (${p['cedula']})"),
          Text("Fecha: ${p['fecha']}"),
          Text("Sucursal asignada: ${p['sucursal']}"),
          Text("Distancia: ${p['distancia_km']} km"),
          Text("Destino: ${p['direccion_destino']}"),
          Text("Estado: ${p['estado']}", style: const TextStyle(fontWeight: FontWeight.bold)),
          const Divider(),
          const Text("Detalle", style: TextStyle(fontWeight: FontWeight.bold)),
          for (final d in p["detalles"])
            Text("• ${d['producto']}  x${d['cantidad']}  \$${d['precio']}  = \$${d['subtotal']}"),
          Text("Total (sin IVA): \$${p['total']}"),
          const Divider(),
          if (factura == null || despacho == null)
            ElevatedButton.icon(
              onPressed: facturando ? null : facturar,
              icon: const Icon(Icons.receipt),
              label: Text(facturando ? "Facturando..." : "Generar / reintentar factura"),
            ),
          if (factura != null) ...[
            Text("Factura ${factura['numero']} | Subtotal \$${factura['subtotal']} | "
                "IVA \$${factura['impuesto']} | Total \$${factura['total']}",
                style: const TextStyle(fontWeight: FontWeight.bold)),
            Container(
              color: Colors.grey.shade200,
              padding: const EdgeInsets.all(8),
              child: SelectableText(factura["xml"],
                  style: const TextStyle(fontFamily: "monospace", fontSize: 11)),
            ),
          ],
          const Divider(),
          Text(despacho == null
              ? "Despacho: aún no registrado (se registra después de facturar)"
              : "Despacho #${despacho['id']} | Estado: ${despacho['estado']} | "
                  "Envío \$${despacho['costo_envio']}"),
          const SizedBox(height: 8),
          SizedBox(
            height: 250,
            child: FlutterMap(
              options: MapOptions(initialCenter: destino, initialZoom: 9),
              children: [
                TileLayer(
                  urlTemplate: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
                  userAgentPackageName: "com.example.distristore_app",
                ),
                MarkerLayer(markers: [
                  Marker(point: sucursal, child: const Icon(Icons.store, color: Colors.indigo, size: 30)),
                  Marker(point: destino, child: const Icon(Icons.location_pin, color: Colors.red, size: 36)),
                ]),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
