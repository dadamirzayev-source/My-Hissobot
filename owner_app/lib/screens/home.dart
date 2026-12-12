import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../update.dart';
import 'catalog.dart';
import 'clients.dart';
import 'login.dart';
import 'requests.dart';
import 'settings.dart';
import 'stock.dart';
import '../l10n.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tab = 0;
  static List<String> get _titles => [tr('Заявки', 'Arizalar'), tr('Клиенты', 'Mijozlar'), tr('Каталог', 'Katalog'), tr('Склад', 'Ombor')];

  bool _hasUpdate = false;

  @override
  void initState() {
    super.initState();
    // тихая проверка: если есть новая версия — точка на шестерёнке и подсказка
    Updater.check().then((u) {
      if (u == null || !mounted) return;
      setState(() => _hasUpdate = true);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(tr('Доступна новая версия приложения (${u.latest.build})', 'Ilovaning yangi versiyasi bor (${u.latest.build})')),
        action: SnackBarAction(label: tr('Обновить', 'Yangilash'), onPressed: _openSettings),
        duration: const Duration(seconds: 8),
      ));
    }).catchError((_) {});
  }

  void _openSettings() {
    Navigator.of(context).push(MaterialPageRoute(builder: (_) => SettingsScreen(onLogout: _logout)));
  }

  Future<void> _logout() async {
    try {
      await Api.i.post('/api/auth/logout');
    } catch (_) {}
    await Api.i.clearSession();
    if (!mounted) return;
    Navigator.of(context).pushAndRemoveUntil(MaterialPageRoute(builder: (_) => const LoginScreen()), (_) => false);
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      appBar: AppBar(
        title: Text(_titles[_tab]),
        actions: [
          IconButton(
            tooltip: tr('Настройки', 'Sozlamalar'),
            icon: Badge(isLabelVisible: _hasUpdate, child: const Icon(Icons.settings_outlined)),
            onPressed: _openSettings,
          ),
        ],
      ),
      body: IndexedStack(index: _tab, children: const [
        RequestsTab(),
        ClientsTab(),
        CatalogTab(),
        StockTab(),
      ]),
      bottomNavigationBar: FloatingNavBar(
        index: _tab,
        onTap: (i) => setState(() => _tab = i),
        items: [
          (Icons.notifications_none_rounded, tr('Заявки', 'Arizalar')),
          (Icons.people_outline_rounded, tr('Клиенты', 'Mijozlar')),
          (Icons.category_outlined, tr('Каталог', 'Katalog')),
          (Icons.inventory_2_outlined, tr('Склад', 'Ombor')),
        ],
      ),
    );
  }
}
