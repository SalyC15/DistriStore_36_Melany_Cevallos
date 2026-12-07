import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';


class BotonesZoom extends StatelessWidget {
  const BotonesZoom({super.key});

  @override
  Widget build(BuildContext context) {
    final controlador = MapController.of(context);
    final camara = MapCamera.of(context);

    void zoom(double cambio) => controlador.move(camara.center, camara.zoom + cambio);

    return Align(
      alignment: Alignment.bottomRight,
      child: Padding(
        padding: const EdgeInsets.all(10),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            FloatingActionButton.small(
              heroTag: null,
              tooltip: "Acercar",
              onPressed: () => zoom(1),
              child: const Icon(Icons.add),
            ),
            const SizedBox(height: 6),
            FloatingActionButton.small(
              heroTag: null,
              tooltip: "Alejar",
              onPressed: () => zoom(-1),
              child: const Icon(Icons.remove),
            ),
          ],
        ),
      ),
    );
  }
}
