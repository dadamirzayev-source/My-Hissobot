import 'package:material_ui/material_ui.dart';

import '../api.dart';
import 'catalog.dart';
import 'clients.dart';
import 'login.dart';
import 'requests.dart';
import 'stock.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tab = 0;
  static const _titles = ['Заявки', 'Клиенты', 'Каталог', 'Склад'];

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
    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_tab]),
        actions: [
          PopupMenuButton<String>(
            onSelected: (v) => v == 'logout' ? _logout() : null,
            itemBuilder: (_) => const [PopupMenuItem(value: 'logout', child: Text('Выйти'))],
          ),
        ],
      ),
      body: IndexedStack(index: _tab, children: const [
        RequestsTab(),
        ClientsTab(),
        CatalogTab(),
        StockTab(),
      ]),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.notifications_outlined), label: 'Заявки'),
          NavigationDestination(icon: Icon(Icons.people_outline), label: 'Клиенты'),
          NavigationDestination(icon: Icon(Icons.category_outlined), label: 'Каталог'),
          NavigationDestination(icon: Icon(Icons.inventory_2_outlined), label: 'Склад'),
        ],
      ),
    );
  }
}
