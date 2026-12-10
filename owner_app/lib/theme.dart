import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

/// Оформление: тёмно-синий фон со светящимися волнами, «стеклянные» карточки с голубой подсветкой.
class AppColors {
  static const bgTop = Color(0xFF08142E);
  static const bgBottom = Color(0xFF030814);
  static const card = Color(0xCC0B1834);
  static const cardBorder = Color(0x662F7BFF);
  static const accent = Color(0xFF2F7BFF);
  static const accentLight = Color(0xFF5CA8FF);
  static const text = Color(0xFFF2F6FF);
  static const muted = Color(0xFF9FB0CF);
  static const divider = Color(0x1FFFFFFF);
  static const green = Color(0xFF34D399);
  static const red = Color(0xFFFF6B7A);
  static const purple = Color(0xFF8B7BFF);
  static const orange = Color(0xFFFFB454);
}

ThemeData buildTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: AppColors.accent,
    brightness: Brightness.dark,
    primary: AppColors.accent,
    surface: const Color(0xFF0B1834),
  );
  final border = OutlineInputBorder(
    borderRadius: BorderRadius.circular(14),
    borderSide: const BorderSide(color: Color(0x332F7BFF)),
  );
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: Colors.transparent,
    canvasColor: const Color(0xFF0B1834),
    dividerColor: AppColors.divider,
    textTheme: Typography.whiteMountainView.apply(bodyColor: AppColors.text, displayColor: AppColors.text),
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.transparent,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      scrolledUnderElevation: 0,
      toolbarHeight: 72,
      foregroundColor: AppColors.text,
      titleTextStyle: TextStyle(fontSize: 28, fontWeight: FontWeight.w800, color: AppColors.text, letterSpacing: -0.5),
    ),
    cardTheme: CardThemeData(
      color: AppColors.card,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: const BorderSide(color: AppColors.cardBorder),
      ),
    ),
    listTileTheme: const ListTileThemeData(iconColor: AppColors.accentLight, textColor: AppColors.text),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: const Color(0x990B1834),
      border: border,
      enabledBorder: border,
      focusedBorder: border.copyWith(borderSide: const BorderSide(color: AppColors.accentLight, width: 1.5)),
      labelStyle: const TextStyle(color: AppColors.muted),
      hintStyle: const TextStyle(color: AppColors.muted),
      prefixIconColor: AppColors.muted,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: AppColors.accent,
        foregroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        textStyle: const TextStyle(fontWeight: FontWeight.w600),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: AppColors.accentLight,
        side: const BorderSide(color: AppColors.cardBorder),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      ),
    ),
    textButtonTheme: TextButtonThemeData(style: TextButton.styleFrom(foregroundColor: AppColors.accentLight)),
    floatingActionButtonTheme: const FloatingActionButtonThemeData(
      backgroundColor: AppColors.accent,
      foregroundColor: Colors.white,
      shape: StadiumBorder(),
    ),
    dialogTheme: DialogThemeData(
      backgroundColor: const Color(0xFF0D1C3D),
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(24),
        side: const BorderSide(color: AppColors.cardBorder),
      ),
    ),
    popupMenuTheme: PopupMenuThemeData(
      color: const Color(0xFF0D1C3D),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14), side: const BorderSide(color: AppColors.cardBorder)),
    ),
    chipTheme: ChipThemeData(
      backgroundColor: const Color(0x990B1834),
      selectedColor: AppColors.accent,
      side: const BorderSide(color: AppColors.cardBorder),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      labelStyle: const TextStyle(color: AppColors.text),
    ),
    snackBarTheme: SnackBarThemeData(
      backgroundColor: const Color(0xFF13254D),
      contentTextStyle: const TextStyle(color: AppColors.text),
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
    ),
    progressIndicatorTheme: const ProgressIndicatorThemeData(color: AppColors.accentLight),
    switchTheme: SwitchThemeData(
      thumbColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.selected) ? Colors.white : AppColors.muted),
      trackColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.selected) ? AppColors.accent : const Color(0x33FFFFFF)),
    ),
  );
}

/// Тёмный градиент со светящимися синими волнами.
class AppBackground extends StatelessWidget {
  final Widget child;
  const AppBackground({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [AppColors.bgTop, AppColors.bgBottom],
        ),
      ),
      child: Stack(children: [
        const Positioned.fill(child: CustomPaint(painter: _WavesPainter())),
        child,
      ]),
    );
  }
}

class _WavesPainter extends CustomPainter {
  const _WavesPainter();

  // Волна: слева выше, провал посередине, справа поднимается — как на макете
  Path _wave(Size s, double y0, double yMid, double y1, {bool closed = true}) {
    final p = Path()
      ..moveTo(0, y0)
      ..cubicTo(s.width * 0.3, yMid + (yMid - y0) * 0.5, s.width * 0.55, yMid, s.width, y1);
    if (closed) {
      p
        ..lineTo(s.width, s.height)
        ..lineTo(0, s.height)
        ..close();
    }
    return p;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final h = size.height;
    // мягкое свечение вокруг волны
    final glow = Paint()
      ..color = AppColors.accent.withValues(alpha: 0.7)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 22
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 24);
    final fill = Paint()
      ..shader = LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [AppColors.accent.withValues(alpha: 0.38), AppColors.bgBottom.withValues(alpha: 0.0)],
      ).createShader(Rect.fromLTWH(0, h * 0.6, size.width, h * 0.4));
    final line = Paint()
      ..color = AppColors.accentLight.withValues(alpha: 0.9)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6;
    final w1 = _wave(size, h * 0.70, h * 0.80, h * 0.63);
    final l1 = _wave(size, h * 0.70, h * 0.80, h * 0.63, closed: false);
    canvas.drawPath(w1, fill);
    canvas.drawPath(l1, glow);
    canvas.drawPath(l1, line);
    final w2 = _wave(size, h * 0.78, h * 0.86, h * 0.74);
    canvas.drawPath(w2, Paint()..color = AppColors.accent.withValues(alpha: 0.08));
    canvas.drawPath(_wave(size, h * 0.78, h * 0.86, h * 0.74, closed: false),
        line..color = AppColors.accentLight.withValues(alpha: 0.3));
    // свечение сверху справа
    canvas.drawCircle(
      Offset(size.width * 0.95, h * 0.08),
      size.width * 0.45,
      Paint()
        ..color = AppColors.accent.withValues(alpha: 0.12)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 80),
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

/// Scaffold с фоном приложения. background=false — для вкладок внутри главного экрана.
class GlowScaffold extends StatelessWidget {
  final PreferredSizeWidget? appBar;
  final Widget? body;
  final Widget? floatingActionButton;
  final Widget? bottomNavigationBar;
  final bool background;
  const GlowScaffold({
    super.key,
    this.appBar,
    this.body,
    this.floatingActionButton,
    this.bottomNavigationBar,
    this.background = true,
  });

  @override
  Widget build(BuildContext context) {
    final s = Scaffold(
      backgroundColor: Colors.transparent,
      appBar: appBar,
      body: body,
      floatingActionButton: floatingActionButton,
      bottomNavigationBar: bottomNavigationBar,
    );
    return background ? AppBackground(child: s) : s;
  }
}

/// Цветная скруглённая плитка с иконкой.
class IconTile extends StatelessWidget {
  final IconData icon;
  final Color color;
  final double size;
  const IconTile(this.icon, {super.key, this.color = AppColors.accentLight, this.size = 44});

  @override
  Widget build(BuildContext context) => Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          color: color.withValues(alpha: 0.16),
          borderRadius: BorderRadius.circular(size * 0.3),
          border: Border.all(color: color.withValues(alpha: 0.25)),
        ),
        child: Icon(icon, color: color, size: size * 0.55),
      );
}

/// «Стеклянная» карточка с голубой подсветкой края.
class GlassCard extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry margin;
  final EdgeInsetsGeometry padding;
  const GlassCard({
    super.key,
    required this.child,
    this.margin = const EdgeInsets.fromLTRB(16, 8, 16, 8),
    this.padding = const EdgeInsets.symmetric(vertical: 8),
  });

  @override
  Widget build(BuildContext context) => Container(
        margin: margin,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(22),
          gradient: const LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [Color(0xE60E1F45), Color(0xE6081430)],
          ),
          border: Border.all(color: AppColors.accent.withValues(alpha: 0.55), width: 1.2),
          boxShadow: [
            BoxShadow(color: AppColors.accent.withValues(alpha: 0.25), blurRadius: 24, spreadRadius: -4),
          ],
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(22),
          child: Stack(children: [
            // светящийся изгиб в правом верхнем углу, как на макете
            const Positioned(top: 0, right: 0, width: 220, height: 70, child: CustomPaint(painter: _CornerGlowPainter())),
            Padding(padding: padding, child: child),
          ]),
        ),
      );
}

class _CornerGlowPainter extends CustomPainter {
  const _CornerGlowPainter();
  @override
  void paint(Canvas canvas, Size s) {
    final p = Path()
      ..moveTo(0, s.height * 0.95)
      ..quadraticBezierTo(s.width * 0.45, s.height * 0.95, s.width * 0.7, s.height * 0.4)
      ..quadraticBezierTo(s.width * 0.85, s.height * 0.05, s.width, 0);
    canvas.drawPath(
        p,
        Paint()
          ..color = AppColors.accent.withValues(alpha: 0.55)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 10
          ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 12));
    canvas.drawPath(
        p,
        Paint()
          ..color = AppColors.accentLight.withValues(alpha: 0.8)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.2);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

/// Картинка пустого состояния: листок с галочкой.
class EmptyState extends StatelessWidget {
  final String text;
  final IconData icon;
  const EmptyState(this.text, {super.key, this.icon = Icons.description_outlined});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 40, horizontal: 32),
        child: Column(children: [
          SizedBox(
            width: 170,
            height: 140,
            child: Stack(alignment: Alignment.center, children: [
              Transform.rotate(
                angle: -0.18,
                child: Container(
                  width: 92,
                  height: 112,
                  decoration: BoxDecoration(
                    color: const Color(0xFF14254A),
                    borderRadius: BorderRadius.circular(16),
                  ),
                ),
              ),
              Container(
                width: 96,
                height: 116,
                decoration: BoxDecoration(
                  color: const Color(0xFF0E1E42),
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: AppColors.accent, width: 2),
                  boxShadow: [BoxShadow(color: AppColors.accent.withValues(alpha: 0.35), blurRadius: 24)],
                ),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 26, 16, 0),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    for (final w in [60.0, 60.0, 34.0])
                      Container(
                        width: w,
                        height: 5,
                        margin: const EdgeInsets.only(bottom: 12),
                        decoration: BoxDecoration(color: AppColors.accent, borderRadius: BorderRadius.circular(3)),
                      ),
                  ]),
                ),
              ),
              Positioned(
                right: 22,
                bottom: 6,
                child: Container(
                  width: 40,
                  height: 40,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: AppColors.accent,
                    border: Border.all(color: AppColors.accentLight, width: 2),
                    boxShadow: [BoxShadow(color: AppColors.accent.withValues(alpha: 0.6), blurRadius: 16)],
                  ),
                  child: Icon(icon == Icons.description_outlined ? Icons.check : icon, color: Colors.white, size: 24),
                ),
              ),
            ]),
          ),
          const SizedBox(height: 20),
          Text(text, textAlign: TextAlign.center, style: const TextStyle(fontSize: 18, color: AppColors.text, height: 1.3)),
        ]),
      );
}

/// Плавающая нижняя панель вкладок.
class FloatingNavBar extends StatelessWidget {
  final int index;
  final ValueChanged<int> onTap;
  final List<(IconData, String)> items;
  const FloatingNavBar({super.key, required this.index, required this.onTap, required this.items});

  @override
  Widget build(BuildContext context) => SafeArea(
        top: false,
        child: Container(
          margin: const EdgeInsets.fromLTRB(14, 0, 14, 10),
          padding: const EdgeInsets.all(6),
          decoration: BoxDecoration(
            color: const Color(0xE60A1631),
            borderRadius: BorderRadius.circular(26),
            border: Border.all(color: AppColors.accent.withValues(alpha: 0.35)),
            boxShadow: [BoxShadow(color: Colors.black.withValues(alpha: 0.5), blurRadius: 20)],
          ),
          child: Row(children: [
            for (var i = 0; i < items.length; i++)
              Expanded(
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: () => onTap(i),
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 200),
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    decoration: i == index
                        ? BoxDecoration(
                            borderRadius: BorderRadius.circular(20),
                            gradient: const LinearGradient(
                              begin: Alignment.topCenter,
                              end: Alignment.bottomCenter,
                              colors: [Color(0xFF2F7BFF), Color(0xFF1546B8)],
                            ),
                            boxShadow: [BoxShadow(color: AppColors.accent.withValues(alpha: 0.55), blurRadius: 14)],
                          )
                        : null,
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      Icon(items[i].$1, color: i == index ? Colors.white : AppColors.muted),
                      const SizedBox(height: 4),
                      Text(items[i].$2,
                          style: TextStyle(
                            fontSize: 12.5,
                            fontWeight: i == index ? FontWeight.w700 : FontWeight.w500,
                            color: i == index ? Colors.white : AppColors.muted,
                          )),
                    ]),
                  ),
                ),
              ),
          ]),
        ),
      );
}
