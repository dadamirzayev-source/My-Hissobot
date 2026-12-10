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

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tab = 0;
  static const _titles = ['Заявки', 'Клиенты', 'Каталог', 'Склад'];

  bool _hasUpdate = false;

  @override
  void initState() {
    super.initState();
    // тихая проверка: если есть новая версия — точка на шестерёнке и подсказка
    Updater.check().then((u) {
      if (u == null || !mounted) return;
      setState(() => _hasUpdate = true);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('Доступна новая версия приложения (${u.latest.build})'),
        action: SnackBarAction(label: 'Обновить', onPressed: _openSettings),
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
            tooltip: 'Настройки',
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
        items: const [
          (Icons.notifications_none_rounded, 'Заявки'),
          (Icons.people_outline_rounded, 'Клиенты'),
          (Icons.category_outlined, 'Каталог'),
          (Icons.inventory_2_outlined, 'Склад'),
        ],
      ),
    );
  }
}
