import 'package:flutter/material.dart';
import '../api.dart';

/// Describe un campo del formulario
class Campo {
  final String clave;
  final String etiqueta;
  final bool numero;
  const Campo(this.clave, this.etiqueta, {this.numero = false});
}

/// Pantalla CRUD reutilizable: listar, registrar, modificar y desactivar.
/// Se usa para categorías, productos, sucursales, clientes e inventarios.
class CrudPage extends StatefulWidget {
  final String titulo;
  final String ruta;
  final List<Campo> campos;

  const CrudPage({super.key, required this.titulo, required this.ruta, required this.campos});

  @override
  State<CrudPage> createState() => _CrudPageState();
}

class _CrudPageState extends State<CrudPage> {
  List<dynamic> registros = [];
  bool cargando = true;
  String error = "";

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
      final datos = await Api.get(widget.ruta);
      setState(() => registros = datos);
    } catch (e) {
      setState(() => error = mensajeError(e));
    } finally {
      if (mounted) setState(() => cargando = false);
    }
  }

  String tituloDe(Map item) {
    if (item["nombre"] != null) return item["nombre"].toString();
    if (item["nombres"] != null) return item["nombres"].toString();
    return "${item['sucursal']} - ${item['producto']}"; // inventarios
  }

  Future<void> abrirFormulario([Map? item]) async {
    final controles = {
      for (final c in widget.campos)
        c.clave: TextEditingController(text: item == null ? "" : "${item[c.clave] ?? ''}")
    };
    bool activo = item == null ? true : (item["estado"] ?? true);

    final guardar = await showDialog<bool>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setStateDialog) => AlertDialog(
          title: Text(item == null ? "Nuevo registro" : "Modificar registro"),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                for (final c in widget.campos)
                  TextField(
                    controller: controles[c.clave],
                    keyboardType: c.numero
                        ? const TextInputType.numberWithOptions(decimal: true, signed: true)
                        : TextInputType.text,
                    decoration: InputDecoration(labelText: c.etiqueta),
                  ),
                if (item != null && item.containsKey("estado"))
                  SwitchListTile(
                    title: const Text("Activo"),
                    value: activo,
                    onChanged: (v) => setStateDialog(() => activo = v),
                  ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text("Cancelar")),
            ElevatedButton(onPressed: () => Navigator.pop(context, true), child: const Text("Guardar")),
          ],
        ),
      ),
    );
    if (guardar != true) return;

    final datos = <String, dynamic>{"estado": activo};
    for (final c in widget.campos) {
      final texto = controles[c.clave]!.text.trim();
      datos[c.clave] = c.numero ? num.tryParse(texto) : texto;
    }

    try {
      if (item == null) {
        await Api.post(widget.ruta, datos);
      } else {
        await Api.put("${widget.ruta}/${item['id']}", datos);
      }
      if (!mounted) return;
      mostrarMensaje(context, "Guardado correctamente");
      cargar();
    } catch (e) {
      if (!mounted) return;
      mostrarMensaje(context, mensajeError(e));
    }
  }

  Future<void> eliminar(Map item) async {
    try {
      final r = await Api.delete("${widget.ruta}/${item['id']}");
      if (!mounted) return;
      mostrarMensaje(context, r["mensaje"] ?? "Listo");
      cargar();
    } catch (e) {
      if (!mounted) return;
      mostrarMensaje(context, mensajeError(e));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.titulo)),
      floatingActionButton: Api.esAdmin
          ? FloatingActionButton(onPressed: () => abrirFormulario(), child: const Icon(Icons.add))
          : null,
      body: cargando
          ? const Center(child: CircularProgressIndicator())
          : error.isNotEmpty
              ? Center(child: Text(error, style: const TextStyle(color: Colors.red)))
              : RefreshIndicator(
                  onRefresh: cargar,
                  child: ListView.builder(
                    itemCount: registros.length,
                    itemBuilder: (context, i) {
                      final item = registros[i] as Map;
                      final inactivo = item["estado"] == false;
                      return Card(
                        color: inactivo ? Colors.grey.shade300 : null,
                        child: ListTile(
                          title: Text("${item['id']}. ${tituloDe(item)}${inactivo ? ' (inactivo)' : ''}"),
                          subtitle: Text(widget.campos
                              .map((c) => "${c.etiqueta}: ${item[c.clave]}")
                              .join(" | ")),
                          trailing: Api.esAdmin
                              ? Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    IconButton(
                                        icon: const Icon(Icons.edit),
                                        onPressed: () => abrirFormulario(item)),
                                    IconButton(
                                        icon: const Icon(Icons.delete),
                                        onPressed: inactivo ? null : () => eliminar(item)),
                                  ],
                                )
                              : null,
                        ),
                      );
                    },
                  ),
                ),
    );
  }
}
