"""Тексты бота для клиента на двух языках: русский (ru) и узбекский латиницей (uz).
Владелец всегда видит русский."""

T: dict[str, dict[str, str]] = {
    # меню клиента
    "btn_balance": {"ru": "💰 Баланс", "uz": "💰 Balans"},
    "btn_goods": {"ru": "📦 Мои товары", "uz": "📦 Tovarlarim"},
    "btn_history": {"ru": "📜 История", "uz": "📜 Tarix"},
    "btn_pay": {"ru": "💵 Я оплатил", "uz": "💵 To‘ladim"},
    "btn_return": {"ru": "↩️ Вернуть товар", "uz": "↩️ Tovarni qaytarish"},
    "btn_requests": {"ru": "🕓 Мои заявки", "uz": "🕓 Arizalarim"},
    "btn_give": {"ru": "📤 Отдал", "uz": "📤 Berdim"},
    "btn_take": {"ru": "📥 Получил", "uz": "📥 Oldim"},
    "take_what": {"ru": "Что вы получили?", "uz": "Nima oldingiz?"},
    "take_cur": {"ru": "В какой валюте получили?", "uz": "Qaysi valyutada oldingiz?"},
    "take_amount": {"ru": "Введите сумму в {cur}, например 150 или 1 250 000.",
                    "uz": "Summani {cur} da kiriting, masalan 150 yoki 1 250 000."},
    "take_list": {"ru": "📦 Вы получили:\n{items}\n\nДобавить ещё товар или отправить?",
                  "uz": "📦 Siz oldingiz:\n{items}\n\nYana tovar qo‘shasizmi yoki yuborasizmi?"},
    "took_goods_sent": {"ru": "📥 Отправлено: передача №{id} на {total}. Баланс изменится после подтверждения.",
                        "uz": "📥 Yuborildi: №{id}, {total}. Tasdiqlangach, balans o‘zgaradi."},
    "took_money_sent": {"ru": "📥 Отправлено: получили {amount} (№{id}). Баланс изменится после подтверждения.",
                        "uz": "📥 Yuborildi: {amount} oldingiz (№{id}). Tasdiqlangach, balans o‘zgaradi."},
    "owner_gave_goods": {"ru": "✅ Подтверждено: вы получили товар — {name} на {total}",
                         "uz": "✅ Tasdiqlandi: siz tovar oldingiz — {name}, {total}"},
    "owner_not_gave_goods": {"ru": "❌ Не подтверждено: {name}",
                             "uz": "❌ Tasdiqlanmadi: {name}"},
    "owner_gave_money": {"ru": "✅ Подтверждено: вы получили {amount} (№{id})",
                         "uz": "✅ Tasdiqlandi: siz {amount} oldingiz (№{id})"},
    "owner_not_gave_money": {"ru": "❌ Не подтверждено: {amount} (№{id})",
                             "uz": "❌ Tasdiqlanmadi: {amount} (№{id})"},
    "give_what": {"ru": "Что вы отдали?", "uz": "Nima berdingiz?"},
    "give_money": {"ru": "💵 Деньги", "uz": "💵 Pul"},
    "give_goods": {"ru": "📦 Товар", "uz": "📦 Tovar"},
    "give_name": {"ru": "Напишите название товара:", "uz": "Tovar nomini yozing:"},
    "give_qty": {"ru": "«{name}»: сколько штук? Напишите число.", "uz": "«{name}»: necha dona? Raqam yozing."},
    "give_cur": {"ru": "В какой валюте цена?", "uz": "Narx qaysi valyutada?"},
    "give_price": {"ru": "Цена за 1 штуку в {cur}:", "uz": "1 dona narxi, {cur}:"},
    "bad_int": {"ru": "⚠️ Напишите целое число штук, например 3.", "uz": "⚠️ Butun son yozing, masalan 3."},
    "give_list": {"ru": "📦 Вы отдаёте:\n{items}\n\nДобавить ещё товар или отправить?",
                  "uz": "📦 Siz berasiz:\n{items}\n\nYana tovar qo‘shasizmi yoki yuborasizmi?"},
    "btn_more": {"ru": "➕ Ещё товар", "uz": "➕ Yana tovar"},
    "btn_send": {"ru": "✅ Отправить", "uz": "✅ Yuborish"},
    "goods_sent": {"ru": "📤 Отправлено: покупка №{id} на {total}. Баланс изменится после подтверждения.",
                   "uz": "📤 Yuborildi: xarid №{id}, {total}. Tasdiqlangach, balans o‘zgaradi."},
    "owner_got_goods": {"ru": "✅ Подтверждено: товар принят — {name} на {total}",
                        "uz": "✅ Tasdiqlandi: tovar qabul qilindi — {name}, {total}"},
    "owner_not_got_goods": {"ru": "❌ Не подтверждено: {name}",
                            "uz": "❌ Tasdiqlanmadi: {name}"},
    "btn_lang": {"ru": "🌐 Язык", "uz": "🌐 Til"},
    # общие
    "choose_lang": {"ru": "Выберите язык / Tilni tanlang:", "uz": "Выберите язык / Tilni tanlang:"},
    "lang_set": {"ru": "Язык: русский. Главное меню ниже.", "uz": "Til: o‘zbekcha. Asosiy menyu pastda."},
    "welcome": {
        "ru": "🔋 <b>{shop}</b>\n\n✅ Готово, <b>{name}</b>! Вы подключены.\n"
              "Здесь вы подтверждаете сделки, сообщаете, что отдали или получили деньги или товар, "
              "и видите свой баланс и историю.",
        "uz": "🔋 <b>{shop}</b>\n\n✅ Tayyor, <b>{name}</b>! Siz ulandingiz.\n"
              "Bu yerda bitimlarni tasdiqlaysiz, pul yoki tovar berganingiz yoki olganingizni yozasiz, "
              "balans va tarixni ko‘rasiz.",
    },
    "main_menu": {"ru": "Главное меню.", "uz": "Asosiy menyu."},
    "use_menu": {"ru": "Выберите действие в меню.", "uz": "Menyudan amalni tanlang."},
    "client_button": {"ru": "Это кнопка клиента.", "uz": "Bu mijoz tugmasi."},
    "no_access": {"ru": "Нет доступа", "uz": "Ruxsat yo‘q"},
    "cancelled_action": {"ru": "Действие отменено.", "uz": "Amal bekor qilindi."},
    "stale": {"ru": "Действие устарело. Откройте меню заново: /start", "uz": "Amal eskirgan. Menyuni qayta oching: /start"},
    "btn_skip": {"ru": "Без комментария", "uz": "Izohsiz"},
    "btn_cancel": {"ru": "Отмена", "uz": "Bekor qilish"},
    "ask_comment": {
        "ru": "Напишите комментарий одним сообщением или нажмите «Без комментария».",
        "uz": "Izohni bitta xabarda yozing yoki «Izohsiz» tugmasini bosing.",
    },
    "after_decision_comment": {
        "ru": "Если нужно, напишите комментарий одним сообщением (он сохранится в истории), или нажмите «Без комментария».",
        "uz": "Kerak bo‘lsa, izohni bitta xabarda yozing (u tarixda saqlanadi) yoki «Izohsiz» tugmasini bosing.",
    },
    "comment_saved": {"ru": "💬 Комментарий сохранён и отправлен.", "uz": "💬 Izoh saqlandi va yuborildi."},
    "no_comment": {"ru": "Хорошо, без комментария.", "uz": "Yaxshi, izohsiz."},
    # передачи
    "btn_received": {"ru": "✅ Получил", "uz": "✅ Oldim"},
    "btn_refuse": {"ru": "❌ Отказаться", "uz": "❌ Rad etish"},
    "transfer_done": {"ru": "📦 <b>Вам передан товар — №{id}</b>\n\n{items}\n\nИтого: <b>{total}</b>{comment}",
                      "uz": "📦 <b>Sizga tovar berildi — №{id}</b>\n\n{items}\n\nJami: <b>{total}</b>{comment}"},
    "purchase_done": {"ru": "🛒 <b>У вас куплен товар — №{id}</b>\n\n{items}\n\nСумма: <b>{total}</b>{comment}",
                      "uz": "🛒 <b>Sizdan tovar sotib olindi — №{id}</b>\n\n{items}\n\nSumma: <b>{total}</b>{comment}"},
    "payout_done": {"ru": "💸 <b>Вам выданы деньги: {amount}</b> (№{id}){comment}",
                    "uz": "💸 <b>Sizga pul berildi: {amount}</b> (№{id}){comment}"},
    "between_us": {"ru": "📊 <b>Остаток между нами:</b>", "uz": "📊 <b>Oramizdagi qoldiq:</b>"},
    "comment_hint": {"ru": "Если что-то не так — нажмите «💬 Комментарий».",
                     "uz": "Agar biror narsa noto‘g‘ri bo‘lsa — «💬 Izoh» tugmasini bosing."},
    "transfer_new": {
        "ru": "📦 <b>Новая передача №{id}</b>\n\n{items}\n\nИтого: <b>{total}</b>{comment}\n\n"
              "Подтвердите, что получили товар. Долг изменится только после подтверждения.",
        "uz": "📦 <b>Yangi tovar berish №{id}</b>\n\n{items}\n\nJami: <b>{total}</b>{comment}\n\n"
              "Tovarni olganingizni tasdiqlang. Qarz faqat tasdiqlangandan keyin o‘zgaradi.",
    },
    "transfer_ok": {"ru": "✅ Получение подтверждено", "uz": "✅ Qabul qilish tasdiqlandi"},
    "transfer_no": {"ru": "❌ Вы отказались от передачи", "uz": "❌ Siz tovar berishdan voz kechdingiz"},
    "transfer_cancelled": {
        "ru": "🚫 Передача №{id} отменена. Подтверждать её не нужно.",
        "uz": "🚫 Tovar berish №{id} bekor qilindi. Uni tasdiqlash shart emas.",
    },
    "already_done": {"ru": "Заявка №{id} уже обработана: {status}.", "uz": "Ariza №{id} allaqachon ko‘rib chiqilgan: {status}."},
    "your_balance": {"ru": "Ваш баланс:", "uz": "Balansingiz:"},
    "label_owner_comment": {"ru": "Комментарий", "uz": "Izoh"},
    # оплата
    "pay_currency": {"ru": "В какой валюте вы оплатили?", "uz": "Qaysi valyutada to‘ladingiz?"},
    "cur_usd": {"ru": "Доллары (USD)", "uz": "Dollar (USD)"},
    "cur_uzs": {"ru": "Сумы (UZS)", "uz": "So‘m (UZS)"},
    "pay_amount": {"ru": "Введите сумму оплаты в {cur}, например 150 или 1 250 000.",
                   "uz": "To‘lov summasini {cur} da kiriting, masalan 150 yoki 1 250 000."},
    "bad_amount": {"ru": "⚠️ Неверная сумма. Введите сумму ещё раз.", "uz": "⚠️ Summa noto‘g‘ri. Qaytadan kiriting."},
    "pay_sent": {
        "ru": "✅ Заявка на оплату №{id} на {amount} отправлена. Баланс изменится после подтверждения.",
        "uz": "✅ {amount} to‘lov arizasi №{id} yuborildi. Balans tasdiqlangandan keyin o‘zgaradi.",
    },
    "pay_approved": {"ru": "✅ Оплата {amount} подтверждена (заявка №{id})",
                     "uz": "✅ {amount} to‘lov tasdiqlandi (ariza №{id})"},
    "pay_rejected": {
        "ru": "❌ Оплата {amount} отклонена (заявка №{id}). Заявка закрыта, баланс не изменился",
        "uz": "❌ {amount} to‘lov rad etildi (ariza №{id}). Ariza yopildi, balans o‘zgarmadi",
    },
    "pay_recorded": {"ru": "💵 Записана ваша оплата {amount}", "uz": "💵 {amount} to‘lovingiz yozib qo‘yildi"},
    # возврат
    "nothing_to_return": {
        "ru": "Сейчас нечего возвращать: на руках нет товара (или он уже в заявках на возврат).",
        "uz": "Hozir qaytaradigan narsa yo‘q: qo‘lingizda tovar yo‘q (yoki u allaqachon qaytarish arizasida).",
    },
    "which_return": {"ru": "Какой товар возвращаете?", "uz": "Qaysi tovarni qaytarasiz?"},
    "not_on_hand": {"ru": "Этого товара нет у вас на руках", "uz": "Bu tovar qo‘lingizda yo‘q"},
    "how_many": {"ru": "«{name}»: сколько возвращаете? Можно не больше {max} {unit}.",
                 "uz": "«{name}»: qanchasini qaytarasiz? Ko‘pi bilan {max} {unit}."},
    "bad_qty": {"ru": "⚠️ Неверное количество. Введите ещё раз.", "uz": "⚠️ Miqdor noto‘g‘ri. Qaytadan kiriting."},
    "too_many": {
        "ru": "⚠️ Нельзя вернуть больше, чем получено: не больше {max}. Введите количество ещё раз.",
        "uz": "⚠️ Olinganidan ko‘p qaytarib bo‘lmaydi: ko‘pi bilan {max}. Miqdorni qaytadan kiriting.",
    },
    "return_sent": {
        "ru": "✅ Заявка на возврат №{id} отправлена. Баланс изменится после подтверждения.",
        "uz": "✅ Qaytarish arizasi №{id} yuborildi. Balans tasdiqlangandan keyin o‘zgaradi.",
    },
    "return_approved": {"ru": "✅ Возврат №{id} принят: {what}", "uz": "✅ Qaytarish №{id} qabul qilindi: {what}"},
    "return_rejected": {
        "ru": "❌ Возврат №{id} отклонён: {what}. Заявка закрыта, товар остаётся у вас",
        "uz": "❌ Qaytarish №{id} rad etildi: {what}. Ariza yopildi, tovar sizda qoladi",
    },
    "owner_comment_to": {
        "ru": "💬 Комментарий к {what} №{id}: <i>{text}</i>",
        "uz": "💬 {what} №{id} ga izoh: <i>{text}</i>",
    },
    "what_payment": {"ru": "оплате", "uz": "to‘lov"},
    "what_return": {"ru": "возврату", "uz": "qaytarish"},
    # заявки клиента
    "no_requests": {"ru": "Заявок, ожидающих решения, нет.", "uz": "Ko‘rib chiqilishi kutilayotgan arizalar yo‘q."},
    "req_payment": {"ru": "💵 Оплата №{id} на {amount} — ждёт подтверждения.",
                    "uz": "💵 To‘lov №{id}, {amount} — tasdiq kutilmoqda."},
    "req_return": {"ru": "↩️ Возврат №{id} — ждёт решения.", "uz": "↩️ Qaytarish №{id} — qaror kutilmoqda."},
    "btn_edit_req": {"ru": "✏️ Изменить", "uz": "✏️ O‘zgartirish"},
    "ask_new_amount": {"ru": "Текущая сумма: {amount}. Напишите новую сумму числом:",
                       "uz": "Hozirgi summa: {amount}. Yangi summani raqam bilan yozing:"},
    "which_line": {"ru": "Какую строку изменить?", "uz": "Qaysi qatorni o‘zgartirasiz?"},
    "ask_new_qty": {"ru": "{name}: сейчас {qty}. Можно не больше {max}. Напишите новое количество:",
                    "uz": "{name}: hozir {qty}. Ko‘pi bilan {max}. Yangi miqdorni yozing:"},
    "req_edited": {"ru": "✏️ Заявка №{id} изменена и отправлена заново.",
                   "uz": "✏️ Ariza №{id} o‘zgartirildi va qayta yuborildi."},
    "btn_cancel_req": {"ru": "Отменить заявку", "uz": "Arizani bekor qilish"},
    "req_cancelled": {"ru": "Заявка отменена.", "uz": "Ariza bekor qilindi."},
    "req_already": {"ru": "Заявка уже обработана.", "uz": "Ariza allaqachon ko‘rib chiqilgan."},
    # отчёт
    "goods_title": {"ru": "📦 <b>Товары у вас на руках</b>", "uz": "📦 <b>Qo‘lingizdagi tovarlar</b>"},
    "balance": {"ru": "💰 Баланс:", "uz": "💰 Balans:"},
    "on_hand": {"ru": "📦 Товары на руках:", "uz": "📦 Qo‘ldagi tovarlar:"},
    "none": {"ru": "  нет", "uz": "  yo‘q"},
    "debt": {"ru": "долг", "uz": "qarz"},
    "prepaid": {"ru": "вам должны", "uz": "sizga qarz"},
    "at_price": {"ru": "по", "uz": "narxi"},
    "in_return": {"ru": "в заявке на возврат", "uz": "qaytarish arizasida"},
    "waiting": {"ru": "🕓 Ожидают решения:", "uz": "🕓 Qaror kutilmoqda:"},
    "w_transfer": {"ru": "  • передача №{id} — ждёт подтверждения клиента", "uz": "  • tovar berish №{id} — mijoz tasdig‘ini kutmoqda"},
    "w_payment": {"ru": "  • оплата №{id} на {amount} — ждёт подтверждения", "uz": "  • to‘lov №{id}, {amount} — tasdiq kutilmoqda"},
    "w_return": {"ru": "  • возврат №{id} — ждёт подтверждения", "uz": "  • qaytarish №{id} — tasdiq kutilmoqda"},
    "history_empty": {"ru": "История пока пустая.", "uz": "Tarix hozircha bo‘sh."},
    "history_title": {"ru": "📜 <b>История</b> (последние записи):", "uz": "📜 <b>Tarix</b> (oxirgi yozuvlar):"},
    "actor_owner": {"ru": "🔋 {shop}", "uz": "🔋 {shop}"},
    "actor_client": {"ru": "клиент", "uz": "mijoz"},
    "st_pending": {"ru": "⏳ ждёт решения", "uz": "⏳ qaror kutilmoqda"},
    "st_confirmed": {"ru": "✅ подтверждена", "uz": "✅ tasdiqlangan"},
    "st_approved": {"ru": "✅ подтверждена", "uz": "✅ tasdiqlangan"},
    "st_rejected": {"ru": "❌ отклонена", "uz": "❌ rad etilgan"},
    "st_cancelled": {"ru": "🚫 отменена", "uz": "🚫 bekor qilingan"},
    # клиент-поставщик: владелец покупает у клиента / отдаёт деньги
    "purchase_new": {
        "ru": "🛒 <b>Покупка у вас товара — №{id}</b>\n\n{items}\n\nСумма: <b>{total}</b>{comment}\n\n"
              "Подтвердите, что отдали товар. Сумма уменьшит ваш долг (или вам будут должны) "
              "только после подтверждения.",
        "uz": "🛒 <b>Sizdan tovar xaridi — №{id}</b>\n\n{items}\n\nSumma: <b>{total}</b>{comment}\n\n"
              "Tovarni berganingizni tasdiqlang. Summa faqat tasdiqlangandan keyin qarzingizni kamaytiradi "
              "(yoki sizga qarz bo‘ladi).",
    },
    "btn_gave": {"ru": "✅ Отдал", "uz": "✅ Berdim"},
    "btn_not_gave": {"ru": "❌ Не отдавал", "uz": "❌ Bermadim"},
    "purchase_ok": {"ru": "✅ Вы подтвердили, что отдали товар", "uz": "✅ Tovarni berganingizni tasdiqladingiz"},
    "purchase_no": {"ru": "❌ Вы отклонили покупку", "uz": "❌ Xaridni rad etdingiz"},
    "purchase_cancelled": {
        "ru": "🚫 Покупка №{id} отменена. Подтверждать её не нужно.",
        "uz": "🚫 Xarid №{id} bekor qilindi. Uni tasdiqlash shart emas.",
    },
    "w_purchase": {"ru": "  • покупка №{id} у клиента — ждёт подтверждения клиента",
                   "uz": "  • xarid №{id} — mijoz tasdig‘ini kutmoqda"},
    "payout_new": {
        "ru": "💸 <b>Вам выдано {amount}</b> (№{id}){comment}\n\n"
              "Подтвердите, что получили деньги. Баланс изменится только после подтверждения.",
        "uz": "💸 <b>Sizga {amount} berildi</b> (№{id}){comment}\n\n"
              "Pulni olganingizni tasdiqlang. Balans faqat tasdiqlangandan keyin o‘zgaradi.",
    },
    "btn_got_money": {"ru": "✅ Получил", "uz": "✅ Oldim"},
    "btn_not_got": {"ru": "❌ Не получал", "uz": "❌ Olmadim"},
    "payout_ok": {"ru": "✅ Вы подтвердили получение денег", "uz": "✅ Pul olganingizni tasdiqladingiz"},
    "payout_no": {"ru": "❌ Вы не подтвердили получение денег", "uz": "❌ Pul olganingizni tasdiqlamadingiz"},
    "payout_cancelled": {
        "ru": "🚫 Запись о выдаче вам {amount} (№{id}) отменена. Подтверждать не нужно.",
        "uz": "🚫 Sizga {amount} berilgani haqidagi yozuv bekor qilindi (№{id}). Tasdiqlash shart emas.",
    },
    "w_payout": {"ru": "  • выдача денег №{id}, {amount} — ждёт подтверждения клиента",
                 "uz": "  • pul berish №{id}, {amount} — mijoz tasdig‘ini kutmoqda"},
    # баланс глазами владельца
    "debt_o": {"ru": "клиент должен", "uz": "mijoz qarzdor"},
    "owes_o": {"ru": "вы должны клиенту", "uz": "siz mijozga qarzdorsiz"},
    # изменение сделки клиентом до подтверждения
    "btn_edit": {"ru": "✏️ Изменить", "uz": "✏️ O‘zgartirish"},
    "edit_which": {"ru": "Какую строку изменить?", "uz": "Qaysi qatorni o‘zgartirasiz?"},
    "edit_qty": {"ru": "«{name}»: сейчас {qty} шт. Напишите новое количество (или «-», чтобы не менять).",
                 "uz": "«{name}»: hozir {qty} dona. Yangi miqdorni yozing (o‘zgartirmaslik uchun «-»)."},
    "edit_price": {"ru": "Цена сейчас {price} за шт. Напишите новую цену (или «-», чтобы не менять).",
                   "uz": "Narx hozir {price} (1 dona). Yangi narxni yozing (o‘zgartirmaslik uchun «-»)."},
    "edit_sent": {"ru": "✅ Изменения отправлены на подтверждение.",
                  "uz": "✅ O‘zgarishlar tasdiqlash uchun yuborildi."},
    "edit_closed": {"ru": "Сделка уже подтверждена или закрыта — изменить нельзя.",
                    "uz": "Bitim allaqachon tasdiqlangan yoki yopilgan — o‘zgartirib bo‘lmaydi."},
    "owner_edited": {"ru": "✏️ <b>Сделка изменена</b>\n\n{text}", "uz": "✏️ <b>Bitim o‘zgartirildi</b>\n\n{text}"},
    "owner_confirmed_edit": {"ru": "✅ Ваша правка подтверждена: {name} на {total}",
                             "uz": "✅ Tuzatishingiz tasdiqlandi: {name}, {total}"},
    "owner_rejected_edit": {"ru": "❌ Ваша правка отклонена, сделка закрыта: {name}",
                            "uz": "❌ Tuzatishingiz rad etildi, bitim yopildi: {name}"},
    "wait_owner": {"ru": "⏳ Ждёт подтверждения (вы изменили сделку)",
                   "uz": "⏳ Tasdiq kutilmoqda (siz bitimni o‘zgartirdingiz)"},
    # клиент не отказывается — только подтверждает или комментирует
    "btn_comment": {"ru": "💬 Комментарий", "uz": "💬 Izoh"},
    "ask_pending_comment": {"ru": "Напишите комментарий одним сообщением.",
                            "uz": "Izohni bitta xabarda yozing."},
    "pending_comment_sent": {"ru": "💬 Комментарий отправлен.", "uz": "💬 Izoh yuborildi."},
    "no_edit": {"ru": "Изменить сделку нельзя. Если не согласны — оставьте комментарий.",
                "uz": "Bitimni o‘zgartirib bo‘lmaydi. Rozi bo‘lmasangiz — izoh qoldiring."},
    "no_refuse": {"ru": "Отказ недоступен. Если не согласны — оставьте комментарий.",
                  "uz": "Rad etib bo‘lmaydi. Rozi bo‘lmasangiz — izoh qoldiring."},
}

LANGS = ("ru", "uz")


def _shop() -> str:
    from hissobot.config import settings
    return settings.shop_name


def t(lang: str | None, key: str, **kw) -> str:
    lang = lang if lang in LANGS else "ru"
    s = T[key][lang]
    kw.setdefault("shop", _shop())
    return s.format(**kw)


def both(key: str) -> set[str]:
    """Обе версии надписи кнопки — для фильтров обработчиков."""
    return set(T[key].values())
