import 'package:flutter/material.dart';

import '../app/theme.dart';

class KannaLogo extends StatelessWidget {
  final double size;

  const KannaLogo({super.key, this.size = 40});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [KannaTheme.seed, KannaTheme.secondaryAccent],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(size * 0.28),
      ),
      child: Icon(
        Icons.auto_awesome,
        color: Colors.white,
        size: size * 0.56,
      ),
    );
  }
}
