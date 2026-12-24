import 'dart:io';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../l10n.dart';
import '../theme.dart';

/// Выбрать фото чека: снять камерой или взять из галереи. Фото сразу уменьшаем
/// на телефоне (сервер ещё раз сожмёт), чтобы отправка была быстрой.
Future<XFile?> pickReceipt(ImageSource src) =>
    ImagePicker().pickImage(source: src, maxWidth: 1600, maxHeight: 1600, imageQuality: 70);

/// Строка «Чек» в окне оплаты: кнопки «Снять» / «Галерея» или миниатюра выбранного фото.
Widget receiptPicker(XFile? file, ValueChanged<XFile?> onChanged) {
  if (file != null) {
    return Row(children: [
      ClipRRect(
        borderRadius: BorderRadius.circular(10),
        child: Image.file(File(file.path), width: 56, height: 56, fit: BoxFit.cover),
      ),
      const SizedBox(width: 12),
      Expanded(child: Text(tr('Чек приложен', 'Chek qo‘shildi'), style: const TextStyle(color: AppColors.green, fontWeight: FontWeight.w600))),
      IconButton(tooltip: tr('Убрать', 'Olib tashlash'), icon: const Icon(Icons.close), onPressed: () => onChanged(null)),
    ]);
  }
  Future<void> pick(ImageSource s) async {
    final f = await pickReceipt(s);
    if (f != null) onChanged(f);
  }

  return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
    Text(tr('🧾 Чек (необязательно)', '🧾 Chek (ixtiyoriy)'), style: const TextStyle(color: AppColors.muted, fontSize: 13)),
    const SizedBox(height: 4),
    Row(children: [
      Expanded(
        child: OutlinedButton.icon(
          onPressed: () => pick(ImageSource.camera),
          icon: const Icon(Icons.photo_camera_outlined, size: 20),
          label: Text(tr('Снять', 'Suratga olish')),
        ),
      ),
      const SizedBox(width: 8),
      Expanded(
        child: OutlinedButton.icon(
          onPressed: () => pick(ImageSource.gallery),
          icon: const Icon(Icons.photo_library_outlined, size: 20),
          label: Text(tr('Галерея', 'Galereya')),
        ),
      ),
    ]),
  ]);
}

/// Показать чек на весь экран (можно увеличить пальцами).
Future<void> showReceipt(BuildContext context, String refType, Object refId) => showDialog(
      context: context,
      builder: (ctx) => Dialog(
        insetPadding: const EdgeInsets.all(12),
        backgroundColor: Colors.black,
        child: Stack(children: [
          InteractiveViewer(
            maxScale: 5,
            child: Center(
              child: Image.network(
                Api.i.url('/api/${refType}s/$refId/receipt'),
                headers: Api.i.authHeaders,
                loadingBuilder: (_, child, p) => p == null ? child : const Padding(padding: EdgeInsets.all(40), child: CircularProgressIndicator()),
                errorBuilder: (_, _, _) => Padding(
                  padding: const EdgeInsets.all(32),
                  child: Text(tr('Не удалось загрузить чек', 'Chekni yuklab bo‘lmadi'), style: const TextStyle(color: Colors.white)),
                ),
              ),
            ),
          ),
          Positioned(
            right: 4,
            top: 4,
            child: IconButton(icon: const Icon(Icons.close, color: Colors.white), onPressed: () => Navigator.pop(ctx)),
          ),
        ]),
      ),
    );
