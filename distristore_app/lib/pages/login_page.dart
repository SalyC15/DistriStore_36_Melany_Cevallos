import 'package:flutter/material.dart';
import '../api.dart';
import 'menu_page.dart';

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final correoCtrl = TextEditingController(text: "admin@distristore.com");
  final passwordCtrl = TextEditingController();
  bool cargando = false;
  String error = "";

  Future<void> ingresar() async {
    setState(() {
      cargando = true;
      error = "";
    });
    try {
      await Api.login(correoCtrl.text.trim(), passwordCtrl.text);
      if (!mounted) return;
      Navigator.pushReplacement(
          context, MaterialPageRoute(builder: (_) => const MenuPage()));
    } catch (e) {
      setState(() => error = mensajeError(e));
    } finally {
      if (mounted) setState(() => cargando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text("DistriStore 360 - Login")),
      body: Center(
        child: SizedBox(
          width: 350,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.store, size: 80),
              TextField(
                controller: correoCtrl,
                decoration: const InputDecoration(labelText: "Correo"),
              ),
              TextField(
                controller: passwordCtrl,
                obscureText: true,
                decoration: const InputDecoration(labelText: "Contraseña"),
              ),
              const SizedBox(height: 20),
              ElevatedButton(
                onPressed: cargando ? null : ingresar,
                child: Text(cargando ? "Ingresando..." : "Ingresar"),
              ),
              const SizedBox(height: 10),
              Text(error, style: const TextStyle(color: Colors.red)),
            ],
          ),
        ),
      ),
    );
  }
}
