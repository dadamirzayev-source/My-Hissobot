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
    "take_what": {"ru": "Что вы получили от владельца?", "uz": "Egasidan nima oldingiz?"},
    "take_cur": {"ru": "В какой валюте получили?", "uz": "Qaysi valyutada oldingiz?"},
    "take_amount": {"ru": "Введите сумму в {cur}, например 150 или 1 250 000.",
                    "uz": "Summani {cur} da kiriting, masalan 150 yoki 1 250 000."},
    "take_list": {"ru": "📦 Вы получили:\n{items}\n\nДобавить ещё товар или отправить владельцу?",
                  "uz": "📦 Siz oldingiz:\n{items}\n\nYana tovar qo‘shasizmi yoki egasiga yuborasizmi?"},
    "took_goods_sent": {"ru": "📥 Отправлено владельцу: передача №{id} на {total}. Когда владелец подтвердит, баланс изменится.",
                        "uz": "📥 Egasiga yuborildi: №{id}, {total}. Egasi tasdiqlagach, balans o‘zgaradi."},
    "took_money_sent": {"ru": "📥 Отправлено владельцу: получили {amount} (№{id}). Когда владелец подтвердит, баланс изменится.",
                        "uz": "📥 Egasiga yuborildi: {amount} oldingiz (№{id}). Egasi tasdiqlagach, balans o‘zgaradi."},
    "owner_gave_goods": {"ru": "✅ Владелец подтвердил, что отдал вам товар: {name} на {total}",
                         "uz": "✅ Egasi sizga tovar berganini tasdiqladi: {name}, {total}"},
    "owner_not_gave_goods": {"ru": "❌ Владелец не подтвердил, что отдавал товар: {name}",
                             "uz": "❌ Egasi tovar berganini tasdiqlamadi: {name}"},
    "owner_gave_money": {"ru": "✅ Владелец подтвердил: вы получили {amount} (№{id})",
                         "uz": "✅ Egasi tasdiqladi: siz {amount} oldingiz (№{id})"},
    "owner_not_gave_money": {"ru": "❌ Владелец не подтвердил, что отдавал {amount} (№{id})",
                             "uz": "❌ Egasi {amount} berganini tasdiqlamadi (№{id})"},
    "give_what": {"ru": "Что вы отдали владельцу?", "uz": "Egasiga nima berdingiz?"},
    "give_money": {"ru": "💵 Деньги", "uz": "💵 Pul"},
    "give_goods": {"ru": "📦 Товар", "uz": "📦 Tovar"},
    "give_name": {"ru": "Напишите название товара:", "uz": "Tovar nomini yozing:"},
    "give_qty": {"ru": "«{name}»: сколько штук? Напишите число.", "uz": "«{name}»: necha dona? Raqam yozing."},
    "give_cur": {"ru": "В какой валюте цена?", "uz": "Narx qaysi valyutada?"},
    "give_price": {"ru": "Цена за 1 штуку в {cur}:", "uz": "1 dona narxi, {cur}:"},
    "bad_int": {"ru": "⚠️ Напишите целое число штук, например 3.", "uz": "⚠️ Butun son yozing, masalan 3."},
    "give_list": {"ru": "📦 Вы отдаёте:\n{items}\n\nДобавить ещё товар или отправить владельцу?",
                  "uz": "📦 Siz berasiz:\n{items}\n\nYana tovar qo‘shasizmi yoki egasiga yuborasizmi?"},
    "btn_more": {"ru": "➕ Ещё товар", "uz": "➕ Yana tovar"},
    "btn_send": {"ru": "✅ Отправить", "uz": "✅ Yuborish"},
    "goods_sent": {"ru": "📤 Отправлено владельцу: покупка №{id} на {total}. Когда владелец подтвердит, баланс изменится.",
                   "uz": "📤 Egasiga yuborildi: xarid №{id}, {total}. Egasi tasdiqlagach, balans o‘zgaradi."},
    "owner_got_goods": {"ru": "✅ Владелец подтвердил, что получил товар: {name} на {total}",
                        "uz": "✅ Egasi tovarni olganini tasdiqladi: {name}, {total}"},
    "owner_not_got_goods": {"ru": "❌ Владелец не подтвердил получение товара: {name}",
                            "uz": "❌ Egasi tovarni olganini tasdiqlamadi: {name}"},
    "btn_lang": {"ru": "🌐 Язык", "uz": "🌐 Til"},
    # общие
    "choose_lang": {"ru": "Выберите язык / Tilni tanlang:", "uz": "Выберите язык / Tilni tanlang:"},
    "lang_set": {"ru": "Язык: русский. Главное меню ниже.", "uz": "Til: o‘zbekcha. Asosiy menyu pastda."},
    "welcome": {
        "ru": "✅ Готово, <b>{name}</b>! Вы подключены.\nЗдесь вы будете подтверждать получение товара, "
              "сообщать об оплате и возвратах, и видеть свой баланс и историю.",
        "uz": "✅ Tayyor, <b>{name}</b>! Siz ulandingiz.\nBu yerda tovarni olganingizni tasdiqlaysiz, "
              "to‘lov va qaytarish haqida xabar berasiz, balans va tarixni ko‘rasiz.",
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
    "transfer_new": {
        "ru": "📦 <b>Новая передача №{id}</b>\n\n{items}\n\nИтого: <b>{total}</b>{comment}\n\n"
              "Подтвердите, что получили товар. Долг изменится только после подтверждения.",
        "uz": "📦 <b>Yangi tovar berish №{id}</b>\n\n{items}\n\nJami: <b>{total}</b>{comment}\n\n"
              "Tovarni olganingizni tasdiqlang. Qarz faqat tasdiqlangandan keyin o‘zgaradi.",
    },
    "transfer_ok": {"ru": "✅ Получение подтверждено", "uz": "✅ Qabul qilish tasdiqlandi"},
    "transfer_no": {"ru": "❌ Вы отказались от передачи", "uz": "❌ Siz tovar berishdan voz kechdingiz"},
    "transfer_cancelled": {
        "ru": "🚫 Владелец отменил передачу №{id}. Подтверждать её не нужно.",
        "uz": "🚫 Egasi tovar berish №{id} ni bekor qildi. Uni tasdiqlash shart emas.",
    },
    "already_done": {"ru": "Заявка №{id} уже обработана: {status}.", "uz": "Ariza №{id} allaqachon ko‘rib chiqilgan: {status}."},
    "your_balance": {"ru": "Ваш баланс:", "uz": "Balansingiz:"},
    "label_owner_comment": {"ru": "Комментарий владельца", "uz": "Egasining izohi"},
    # оплата
    "pay_currency": {"ru": "В какой валюте вы оплатили?", "uz": "Qaysi valyutada to‘ladingiz?"},
    "cur_usd": {"ru": "Доллары (USD)", "uz": "Dollar (USD)"},
    "cur_uzs": {"ru": "Сумы (UZS)", "uz": "So‘m (UZS)"},
    "pay_amount": {"ru": "Введите сумму оплаты в {cur}, например 150 или 1 250 000.",
                   "uz": "To‘lov summasini {cur} da kiriting, masalan 150 yoki 1 250 000."},
    "bad_amount": {"ru": "⚠️ Неверная сумма. Введите сумму ещё раз.", "uz": "⚠️ Summa noto‘g‘ri. Qaytadan kiriting."},
    "pay_sent": {
        "ru": "✅ Заявка на оплату №{id} на {amount} отправлена владельцу. Баланс изменится после его подтверждения.",
        "uz": "✅ {amount} to‘lov arizasi №{id} egasiga yuborildi. Balans u tasdiqlagandan keyin o‘zgaradi.",
    },
    "pay_approved": {"ru": "✅ Владелец подтвердил оплату {amount} (заявка №{id})",
                     "uz": "✅ Egasi {amount} to‘lovni tasdiqladi (ariza №{id})"},
    "pay_rejected": {
        "ru": "❌ Владелец отклонил оплату {amount} (заявка №{id}). Заявка закрыта, баланс не изменился",
        "uz": "❌ Egasi {amount} to‘lovni rad etdi (ariza №{id}). Ariza yopildi, balans o‘zgarmadi",
    },
    "pay_recorded": {"ru": "💵 Владелец записал вашу оплату {amount}", "uz": "💵 Egasi {amount} to‘lovingizni yozib qo‘ydi"},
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
        "ru": "✅ Заявка на возврат №{id} отправлена владельцу. Баланс изменится после его подтверждения.",
        "uz": "✅ Qaytarish arizasi №{id} egasiga yuborildi. Balans u tasdiqlagandan keyin o‘zgaradi.",
    },
    "return_approved": {"ru": "✅ Владелец принял возврат №{id}: {what}", "uz": "✅ Egasi qaytarish №{id} ni qabul qildi: {what}"},
    "return_rejected": {
        "ru": "❌ Владелец отклонил возврат №{id}: {what}. Заявка закрыта, товар остаётся у вас",
        "uz": "❌ Egasi qaytarish №{id} ni rad etdi: {what}. Ariza yopildi, tovar sizda qoladi",
    },
    "owner_comment_to": {
        "ru": "💬 Комментарий владельца к {what} №{id}: <i>{text}</i>",
        "uz": "💬 Egasining {what} №{id} ga izohi: <i>{text}</i>",
    },
    "what_payment": {"ru": "оплате", "uz": "to‘lov"},
    "what_return": {"ru": "возврату", "uz": "qaytarish"},
    # заявки клиента
    "no_requests": {"ru": "Заявок, ожидающих решения, нет.", "uz": "Ko‘rib chiqilishi kutilayotgan arizalar yo‘q."},
    "req_payment": {"ru": "💵 Оплата №{id} на {amount} — ждёт подтверждения владельца.",
                    "uz": "💵 To‘lov №{id}, {amount} — egasining tasdig‘ini kutmoqda."},
    "req_return": {"ru": "↩️ Возврат №{id} — ждёт решения владельца.", "uz": "↩️ Qaytarish №{id} — egasining qarorini kutmoqda."},
    "btn_edit_req": {"ru": "✏️ Изменить", "uz": "✏️ O‘zgartirish"},
    "ask_new_amount": {"ru": "Текущая сумма: {amount}. Напишите новую сумму числом:",
                       "uz": "Hozirgi summa: {amount}. Yangi summani raqam bilan yozing:"},
    "which_line": {"ru": "Какую строку изменить?", "uz": "Qaysi qatorni o‘zgartirasiz?"},
    "ask_new_qty": {"ru": "{name}: сейчас {qty}. Можно не больше {max}. Напишите новое количество:",
                    "uz": "{name}: hozir {qty}. Ko‘pi bilan {max}. Yangi miqdorni yozing:"},
    "req_edited": {"ru": "✏️ Заявка №{id} изменена. Владелец получил новую версию.",
                   "uz": "✏️ Ariza №{id} o‘zgartirildi. Egasi yangi variantni oldi."},
    "btn_cancel_req": {"ru": "Отменить заявку", "uz": "Arizani bekor qilish"},
    "req_cancelled": {"ru": "Заявка отменена.", "uz": "Ariza bekor qilindi."},
    "req_already": {"ru": "Заявка уже обработана.", "uz": "Ariza allaqachon ko‘rib chiqilgan."},
    # отчёт
    "goods_title": {"ru": "📦 <b>Товары у вас на руках</b>", "uz": "📦 <b>Qo‘lingizdagi tovarlar</b>"},
    "balance": {"ru": "💰 Баланс:", "uz": "💰 Balans:"},
    "on_hand": {"ru": "📦 Товары на руках:", "uz": "📦 Qo‘ldagi tovarlar:"},
    "none": {"ru": "  нет", "uz": "  yo‘q"},
    "debt": {"ru": "долг", "uz": "qarz"},
    "prepaid": {"ru": "владелец должен вам", "uz": "egasi sizga qarzdor"},
    "at_price": {"ru": "по", "uz": "narxi"},
    "in_return": {"ru": "в заявке на возврат", "uz": "qaytarish arizasida"},
    "waiting": {"ru": "🕓 Ожидают решения:", "uz": "🕓 Qaror kutilmoqda:"},
    "w_transfer": {"ru": "  • передача №{id} — ждёт подтверждения клиента", "uz": "  • tovar berish №{id} — mijoz tasdig‘ini kutmoqda"},
    "w_payment": {"ru": "  • оплата №{id} на {amount} — ждёт владельца", "uz": "  • to‘lov №{id}, {amount} — egasini kutmoqda"},
    "w_return": {"ru": "  • возврат №{id} — ждёт владельца", "uz": "  • qaytarish №{id} — egasini kutmoqda"},
    "history_empty": {"ru": "История пока пустая.", "uz": "Tarix hozircha bo‘sh."},
    "history_title": {"ru": "📜 <b>История</b> (последние записи):", "uz": "📜 <b>Tarix</b> (oxirgi yozuvlar):"},
    "actor_owner": {"ru": "владелец", "uz": "egasi"},
    "actor_client": {"ru": "клиент", "uz": "mijoz"},
    "st_pending": {"ru": "⏳ ждёт решения", "uz": "⏳ qaror kutilmoqda"},
    "st_confirmed": {"ru": "✅ подтверждена", "uz": "✅ tasdiqlangan"},
    "st_approved": {"ru": "✅ подтверждена", "uz": "✅ tasdiqlangan"},
    "st_rejected": {"ru": "❌ отклонена", "uz": "❌ rad etilgan"},
    "st_cancelled": {"ru": "🚫 отменена", "uz": "🚫 bekor qilingan"},
    # клиент-поставщик: владелец покупает у клиента / отдаёт деньги
    "purchase_new": {
        "ru": "🛒 <b>Владелец покупает у вас товар — покупка №{id}</b>\n\n{items}\n\nСумма: <b>{total}</b>{comment}\n\n"
              "Подтвердите, что отдали товар. Сумма уменьшит ваш долг (или владелец будет должен вам) "
              "только после подтверждения.",
        "uz": "🛒 <b>Egasi sizdan tovar sotib olmoqda — xarid №{id}</b>\n\n{items}\n\nSumma: <b>{total}</b>{comment}\n\n"
              "Tovarni berganingizni tasdiqlang. Summa faqat tasdiqlangandan keyin qarzingizni kamaytiradi "
              "(yoki egasi sizga qarzdor bo‘ladi).",
    },
    "btn_gave": {"ru": "✅ Отдал", "uz": "✅ Berdim"},
    "btn_not_gave": {"ru": "❌ Не отдавал", "uz": "❌ Bermadim"},
    "purchase_ok": {"ru": "✅ Вы подтвердили, что отдали товар", "uz": "✅ Tovarni berganingizni tasdiqladingiz"},
    "purchase_no": {"ru": "❌ Вы отклонили покупку", "uz": "❌ Xaridni rad etdingiz"},
    "purchase_cancelled": {
        "ru": "🚫 Владелец отменил покупку №{id}. Подтверждать её не нужно.",
        "uz": "🚫 Egasi xarid №{id} ni bekor qildi. Uni tasdiqlash shart emas.",
    },
    "w_purchase": {"ru": "  • покупка №{id} у клиента — ждёт подтверждения клиента",
                   "uz": "  • xarid №{id} — mijoz tasdig‘ini kutmoqda"},
    "payout_new": {
        "ru": "💸 <b>Владелец отдал вам {amount}</b> (№{id}){comment}\n\n"
              "Подтвердите, что получили деньги. Баланс изменится только после подтверждения.",
        "uz": "💸 <b>Egasi sizga {amount} berdi</b> (№{id}){comment}\n\n"
              "Pulni olganingizni tasdiqlang. Balans faqat tasdiqlangandan keyin o‘zgaradi.",
    },
    "btn_got_money": {"ru": "✅ Получил", "uz": "✅ Oldim"},
    "btn_not_got": {"ru": "❌ Не получал", "uz": "❌ Olmadim"},
    "payout_ok": {"ru": "✅ Вы подтвердили получение денег", "uz": "✅ Pul olganingizni tasdiqladingiz"},
    "payout_no": {"ru": "❌ Вы не подтвердили получение денег", "uz": "❌ Pul olganingizni tasdiqlamadingiz"},
    "payout_cancelled": {
        "ru": "🚫 Владелец отменил запись о выдаче вам {amount} (№{id}). Подтверждать не нужно.",
        "uz": "🚫 Egasi sizga {amount} berilgani haqidagi yozuvni bekor qildi (№{id}). Tasdiqlash shart emas.",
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
    "edit_sent": {"ru": "✅ Изменения отправлены владельцу. Сделку теперь подтверждает он.",
                  "uz": "✅ O‘zgarishlar egasiga yuborildi. Endi bitimni u tasdiqlaydi."},
    "edit_closed": {"ru": "Сделка уже подтверждена или закрыта — изменить нельзя.",
                    "uz": "Bitim allaqachon tasdiqlangan yoki yopilgan — o‘zgartirib bo‘lmaydi."},
    "owner_edited": {"ru": "✏️ <b>Владелец изменил сделку</b>\n\n{text}", "uz": "✏️ <b>Egasi bitimni o‘zgartirdi</b>\n\n{text}"},
    "owner_confirmed_edit": {"ru": "✅ Владелец подтвердил вашу правку: {name} на {total}",
                             "uz": "✅ Egasi tuzatishingizni tasdiqladi: {name}, {total}"},
    "owner_rejected_edit": {"ru": "❌ Владелец отклонил вашу правку, сделка закрыта: {name}",
                            "uz": "❌ Egasi tuzatishingizni rad etdi, bitim yopildi: {name}"},
    "wait_owner": {"ru": "⏳ Ждёт подтверждения владельца (вы изменили сделку)",
                   "uz": "⏳ Egasi tasdig‘ini kutmoqda (siz bitimni o‘zgartirdingiz)"},
    # клиент не отказывается — только подтверждает или комментирует
    "btn_comment": {"ru": "💬 Комментарий", "uz": "💬 Izoh"},
    "ask_pending_comment": {"ru": "Напишите комментарий одним сообщением — владелец его получит.",
                            "uz": "Izohni bitta xabarda yozing — egasi uni oladi."},
    "pending_comment_sent": {"ru": "💬 Комментарий отправлен владельцу.", "uz": "💬 Izoh egasiga yuborildi."},
    "no_edit": {"ru": "Изменить сделку может только владелец. Если не согласны — оставьте комментарий.",
                "uz": "Bitimni faqat egasi o‘zgartira oladi. Rozi bo‘lmasangiz — izoh qoldiring."},
    "no_refuse": {"ru": "Отказ недоступен. Если не согласны — оставьте комментарий.",
                  "uz": "Rad etib bo‘lmaydi. Rozi bo‘lmasangiz — izoh qoldiring."},
}

LANGS = ("ru", "uz")


def t(lang: str | None, key: str, **kw) -> str:
    lang = lang if lang in LANGS else "ru"
    s = T[key][lang]
    return s.format(**kw) if kw else s


def both(key: str) -> set[str]:
    """Обе версии надписи кнопки — для фильтров обработчиков."""
    return set(T[key].values())
