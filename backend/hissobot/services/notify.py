"""Уведомления в Telegram. Сервисы ничего не отправляют сами: API и бот вызывают
Notifier после успешной записи. В тестах используется RecordingNotifier."""


class Notifier:
    async def transfer_created(self, transfer_id: int) -> None: ...
    async def transfer_decided(self, transfer_id: int) -> None: ...
    async def transfer_cancelled(self, transfer_id: int) -> None: ...
    async def payment_created(self, payment_id: int) -> None: ...
    async def payment_decided(self, payment_id: int) -> None: ...
    async def return_created(self, return_id: int) -> None: ...
    async def return_decided(self, return_id: int) -> None: ...
    async def login_requested(self, request_id: str) -> None: ...
    async def payout_created(self, payout_id: int) -> None: ...
    async def payout_decided(self, payout_id: int) -> None: ...
    async def payout_cancelled(self, payout_id: int) -> None: ...
    async def transfer_edited(self, transfer_id: int) -> None: ...  # кто-то изменил сделку до подтверждения
    async def transfer_owner_decided(self, transfer_id: int) -> None: ...  # владелец решил по правке клиента
    async def payment_edited(self, payment_id: int) -> None: ...  # клиент изменил свою заявку на оплату
    async def return_edited(self, return_id: int) -> None: ...  # клиент изменил свою заявку на возврат
    async def payout_edited(self, payout_id: int) -> None: ...  # владелец изменил до подтверждения
    async def client_gave_goods(self, transfer_id: int) -> None: ...  # клиент отдал товар — подтверждает владелец
    async def client_took_money(self, payout_id: int) -> None: ...  # клиент записал «получил деньги»
    async def payout_owner_decided(self, payout_id: int) -> None: ...
    async def corrected(self, ref: str) -> None: ...  # владелец исправил подтверждённое, ref = 'payout:1'
    async def comment_added(self, ref: str) -> None: ...  # ref = 'payment:5'
    async def backup_now(self, _: object = None) -> None: ...  # «Копия сейчас» из приложения
    async def receipt_added(self, ref: str) -> None: ...  # владелец приложил фото чека, ref = 'payment:5'
    async def client_receipt_added(self, ref: str) -> None: ...  # клиент приложил чек в мини-приложении


class RecordingNotifier(Notifier):
    def __init__(self):
        self.events: list[tuple[str, object]] = []

    def __getattribute__(self, name):
        if name in Notifier.__dict__ and not name.startswith("_"):
            events = object.__getattribute__(self, "events")

            async def rec(arg):
                events.append((name, arg))

            return rec
        return object.__getattribute__(self, name)
