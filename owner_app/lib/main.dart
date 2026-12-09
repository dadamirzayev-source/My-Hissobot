import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'screens/home.dart';
import 'screens/lock.dart';
import 'screens/login.dart';

final navKey = GlobalKey<NavigatorState>();

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Api.i.load();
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
      title: 'MY HISSOBOT',
      navigatorKey: navKey,
      debugShowCheckedModeBanner: false,
      theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF1F6FEB)), useMaterial3: true),
      home: Api.i.token == null ? const LoginScreen() : const LockScreen(next: HomeScreen()),
    );
  }
}
