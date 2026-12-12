import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'l10n.dart';
import 'theme.dart';
import 'screens/home.dart';
import 'screens/lock.dart';
import 'screens/login.dart';

final navKey = GlobalKey<NavigatorState>();

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Api.i.load();
  await loadLang();
  Api.i.onUnauthorized = () {
    navKey.currentState?.pushAndRemoveUntil(MaterialPageRoute(builder: (_) => const LoginScreen()), (_) => false);
  };
  runApp(const OwnerApp());
}

class OwnerApp extends StatelessWidget {
  const OwnerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Nano Energy',
      navigatorKey: navKey,
      debugShowCheckedModeBanner: false,
      theme: buildTheme(),
      home: Api.i.token == null ? const LoginScreen() : const LockScreen(next: HomeScreen()),
    );
  }
}
