import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import '../api.dart';
import 'botones_zoom.dart';

/// Registrar pedido: cliente, productos, cantidades y destino en el mapa.
/// El servidor verifica stock, asigna la sucursal más cercana y factura.
class PedidoPage extends StatefulWidget {
  const PedidoPage({super.key});

  @override
  State<PedidoPage> createState() => _PedidoPageState();
}

class _PedidoPageState extends State<PedidoPage> {
  List<dynamic> clientes = [];
  List<dynamic> productos = [];
  List<dynamic> sucursales = [];
  final Map<int, int> stock = {}; // producto_id -> stock total (todas las sucursales)
  List<dynamic> distancias = [];
  final Map<int, int> cantidades = {}; // producto_id -> cantidad
  int? clienteId;
  LatLng? destino;
  final direccionCtrl = TextEditingController();
  bool enviando = false;

  @override
  void initState() {
    super.initState();
    cargar();
  }

  Future<void> cargar() async {
    try {
      final c = await Api.get("/api/clientes");
      final p = await Api.get("/api/productos");
      final s = await Api.get("/api/sucursales");
      final inv = await Api.get("/api/inventarios");
      stock.clear();
      for (final i in inv) {
        final id = i["producto_id"] as int;
        stock[id] = (stock[id] ?? 0) + (i["stock"] as num).toInt();
      }
      setState(() {
        clientes = c.where((x) => x["estado"] == true).toList();
        // El cliente solo recibe su propio registro: se selecciona solo
        if (!Api.esAdmin && clientes.isNotEmpty) clienteId = clientes.first["id"];
        productos = p.where((x) => x["estado"] == true).toList();
        sucursales = s.where((x) => x["estado"] == true).toList();
      });
    } catch (e) {
      if (!mounted) return;
      mostrarMensaje(context, mensajeError(e));
    }
  }

  /// Al tocar el mapa se marca el destino y se calculan las distancias
  Future<void> seleccionarDestino(LatLng punto) async {
    setState(() => destino = punto);
    try {
      final datos = await Api.post("/api/logistica/distancias",
          {"latitud": punto.latitude, "longitud": punto.longitude});
      setState(() => distancias = datos);
    } catch (e) {
      if (!mounted) return;
      mostrarMensaje(context, mensajeError(e));
    }
  }

  void cambiarCantidad(int productoId, int cambio) {
    setState(() {
      final nueva = (cantidades[productoId] ?? 0) + cambio;
      if (nueva <= 0) {
        cantidades.remove(productoId);
      } else {
        cantidades[productoId] = nueva;
      }
    });
  }

  Future<void> confirmar() async {
    // Dice exactamente qué falta (al cliente nunca se le pide elegir cliente)
    final faltan = <String>[
      if (Api.esAdmin && clienteId == null) "el cliente",
      if (cantidades.isEmpty) "al menos un producto",
      if (destino == null) "el destino en el mapa",
      if (direccionCtrl.text.trim().isEmpty) "la dirección",
    ];
    if (clienteId == null && !Api.esAdmin) {
      mostrarMensaje(context, "Su usuario no tiene un cliente asociado");
      return;
    }
    if (faltan.isNotEmpty) {
      mostrarMensaje(context, "Falta: ${faltan.join(', ')}");
      return;
    }
    setState(() => enviando = true);
    try {
      final r = await Api.post("/api/pedidos", {
        "cliente_id": clienteId,
        "productos": cantidades.entries
            .map((e) => {"producto_id": e.key, "cantidad": e.value})
            .toList(),
        "destino": {
          "direccion": direccionCtrl.text.trim(),
          "latitud": destino!.latitude,
          "longitud": destino!.longitude,
        },
      });
      if (!mounted) return;
      final fact = r["facturacion"] ?? {};
      final factura = fact["factura"];
      await showDialog(
        context: context,
        builder: (_) => AlertDialog(
          title: Text("Pedido #${r['pedido_id']} confirmado"),
          content: Text(
            "Sucursal asignada: ${r['sucursal_asignada']}\n"
            "Distancia: ${r['distancia_km']} km\n"
            "Destino: ${direccionCtrl.text} "
            "(${destino!.latitude.toStringAsFixed(5)}, ${destino!.longitude.toStringAsFixed(5)})\n"
            "Total (sin IVA): \$${r['total']}\n"
            "Estado: ${fact['estado']}\n"
            "${factura != null ? 'Factura: ${factura['numero']} - Total \$${factura['total']}' : fact['error'] ?? ''}\n"
            "Atendido por: ${r['atendido_por']}",
          ),
          actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text("OK"))],
        ),
      );
      setState(() {
        cantidades.clear();
        destino = null;
        distancias = [];
        direccionCtrl.clear();
      });
      cargar(); // actualiza el stock después del pedido
    } catch (e) {
      if (!mounted) return;
      mostrarMensaje(context, mensajeError(e));
    } finally {
      if (mounted) setState(() => enviando = false);
    }
  }

  /// Subtotal estimado con los precios de la lista (el servidor calcula el definitivo)
  double get subtotal => productos
      .where((p) => cantidades.containsKey(p["id"]))
      .fold(0.0, (suma, p) => suma + (p["precio"] as num) * cantidades[p["id"]]!);

  /// Tarjeta con número de paso y título
  Widget paso(int numero, String titulo, Widget contenido) {
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              CircleAvatar(radius: 13, child: Text("$numero", style: const TextStyle(fontSize: 13))),
              const SizedBox(width: 8),
              Text(titulo, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
            ]),
            const SizedBox(height: 8),
            contenido,
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final marcadores = <Marker>[
      for (final s in sucursales)
        Marker(
          point: LatLng((s["latitud"] as num).toDouble(), (s["longitud"] as num).toDouble()),
          child: const Icon(Icons.store, color: Colors.indigo, size: 30),
        ),
      if (destino != null)
        Marker(point: destino!, child: const Icon(Icons.location_pin, color: Colors.red, size: 36)),
    ];

    // 1. Cliente: solo el admin lo elige (el cliente ya inició sesión)
    final Widget seccionCliente = DropdownButtonFormField<int>(
      key: ValueKey(clientes.length),
      initialValue: clienteId,
      isExpanded: true,
      decoration: const InputDecoration(labelText: "Seleccione el cliente", border: OutlineInputBorder()),
      items: clientes
          .map((c) => DropdownMenuItem<int>(value: c["id"], child: Text("${c['nombres']} (${c['cedula']})")))
          .toList(),
      onChanged: (v) => setState(() => clienteId = v),
    );

    // 2. Productos con botones - y +
    final seccionProductos = Column(
      children: [
        for (final p in productos)
          ListTile(
            dense: true,
            contentPadding: EdgeInsets.zero,
            title: Text(p["nombre"]),
            subtitle: Text(
              (stock[p["id"]] ?? 0) == 0
                  ? "\$${p['precio']}  ·  Agotado"
                  : "\$${p['precio']}  ·  Stock: ${stock[p['id']]}",
              style: TextStyle(color: (stock[p["id"]] ?? 0) == 0 ? Colors.red : null),
            ),
            trailing: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                IconButton(
                  icon: const Icon(Icons.remove_circle_outline),
                  onPressed: cantidades.containsKey(p["id"]) ? () => cambiarCantidad(p["id"], -1) : null,
                ),
                SizedBox(
                  width: 28,
                  child: Text("${cantidades[p['id']] ?? 0}",
                      textAlign: TextAlign.center, style: const TextStyle(fontSize: 16)),
                ),
                IconButton(
                  icon: const Icon(Icons.add_circle_outline),
                  // No deja pedir más de lo que hay en stock
                  onPressed: (cantidades[p["id"]] ?? 0) < (stock[p["id"]] ?? 0)
                      ? () => cambiarCantidad(p["id"], 1)
                      : null,
                ),
              ],
            ),
          ),
      ],
    );

    // 3. Destino: mapa + dirección + distancias
    final seccionDestino = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text("Toque el mapa para marcar el lugar de entrega (marcador rojo)."),
        const SizedBox(height: 8),
        ClipRRect(
          borderRadius: BorderRadius.circular(8),
          child: SizedBox(
            height: 320,
            child: FlutterMap(
              options: MapOptions(
                initialCenter: const LatLng(-1.0, -78.6),
                initialZoom: 7,
                // Sin zoom con la rueda del mouse, así la página se desplaza normal
                interactionOptions: const InteractionOptions(
                    flags: InteractiveFlag.all & ~InteractiveFlag.scrollWheelZoom),
                onTap: (_, punto) => seleccionarDestino(punto),
              ),
              children: [
                TileLayer(
                  urlTemplate: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
                  userAgentPackageName: "com.example.distristore_app",
                ),
                MarkerLayer(markers: marcadores),
                const BotonesZoom(),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: direccionCtrl,
          decoration: const InputDecoration(
              labelText: "Dirección de entrega", border: OutlineInputBorder(), prefixIcon: Icon(Icons.home)),
        ),
        if (distancias.isNotEmpty) ...[
          const SizedBox(height: 12),
          const Text("Distancia a cada sucursal:"),
          const SizedBox(height: 4),
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              for (final d in distancias) Chip(label: Text("${d['nombre']}: ${d['distancia_km']} km")),
            ],
          ),
        ],
      ],
    );

    final unidades = cantidades.values.fold(0, (a, b) => a + b);

    return Scaffold(
      appBar: AppBar(
        title: Text(Api.esAdmin || clientes.isEmpty
            ? "Nuevo pedido"
            : "Nuevo pedido - ${clientes.first['nombres']}"),
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 720),
          child: ListView(
            padding: const EdgeInsets.all(12),
            children: [
              // El cliente ya inició sesión: no se le muestra el paso de elegir cliente
              if (Api.esAdmin) paso(1, "Cliente", seccionCliente),
              paso(Api.esAdmin ? 2 : 1, "Productos y cantidades", seccionProductos),
              paso(Api.esAdmin ? 3 : 2, "Destino de entrega", seccionDestino),
              Card(
                child: ListTile(
                  leading: const Icon(Icons.shopping_cart),
                  title: Text("$unidades producto(s) - Subtotal \$${subtotal.toStringAsFixed(2)}"),
                  subtitle: Text(destino == null ? "Falta marcar el destino en el mapa" : "Destino marcado"),
                ),
              ),
              const SizedBox(height: 8),
              SizedBox(
                height: 48,
                child: ElevatedButton.icon(
                  onPressed: enviando ? null : confirmar,
                  icon: const Icon(Icons.check),
                  label: Text(enviando ? "Enviando..." : "Confirmar pedido"),
                ),
              ),
              const SizedBox(height: 24),
            ],
          ),
        ),
      ),
    );
  }
}
