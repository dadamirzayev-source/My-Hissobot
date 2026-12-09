# Приложение владельца MY HISSOBOT (Flutter)

Работает с сервером из `backend/` через тот же API.

```bash
flutter pub get
flutter run                      # на подключённом телефоне
flutter build apk --release      # APK: build/app/outputs/flutter-apk/app-release.apk
```

APK собирается в GitHub Actions (`.github/workflows/owner-apk.yml`) и выкладывается на страницу github.io.
Вход: адрес сервера + пароль владельца → подтверждение в Telegram-боте → PIN-код или отпечаток пальца.
