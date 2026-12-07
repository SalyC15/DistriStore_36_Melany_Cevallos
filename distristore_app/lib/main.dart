import 'package:flutter/material.dart';
import 'pages/login_page.dart';

void main() {
  runApp(const DistriStoreApp());
}

class DistriStoreApp extends StatelessWidget {
  const DistriStoreApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'DistriStore 360',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(useMaterial3: true, colorSchemeSeed: Colors.indigo),
      home: const LoginPage(),
    );
  }
}
