import 'package:flutter/material.dart';

import '../state/kanna_controller.dart';
import 'router.dart';
import 'theme.dart';

class KannaApp extends StatefulWidget {
  const KannaApp({super.key});

  @override
  State<KannaApp> createState() => _KannaAppState();
}

class _KannaAppState extends State<KannaApp> {
  late final KannaController _controller;

  @override
  void initState() {
    super.initState();
    _controller = KannaController()..bootstrap();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        return MaterialApp(
          title: 'KANNA CODE — AI Automation Assistant',
          debugShowCheckedModeBanner: false,
          theme: KannaTheme.light(),
          darkTheme: KannaTheme.dark(),
          themeMode: _controller.themeMode,
          home: KannaRootShell(controller: _controller),
        );
      },
    );
  }
}
