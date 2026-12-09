"""Служебные команды: python -m hissobot.cli <команда>

  set-owner <telegram_id> <пароль>   — создать владельца или сменить ему пароль
  invite <client_id>                 — выдать ссылку-приглашение клиенту
"""

import sys

from sqlalchemy import select

from hissobot.db import SessionLocal
from hissobot.models import Owner
from hissobot.services import auth, clients


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[0] == "set-owner":
        with SessionLocal() as db:
            tg = int(argv[1])
            o = db.scalars(select(Owner).where(Owner.telegram_id == tg)).first() or Owner(telegram_id=tg)
            o.password_hash = auth.hash_password(argv[2])
            db.add(o)
            db.commit()
            print(f"Владелец {tg} сохранён")
        return 0
    if len(argv) == 2 and argv[0] == "invite":
        with SessionLocal() as db:
            inv = clients.create_invite(db, int(argv[1]))
            print(clients.invite_link(inv) or f"start=inv_{inv.token}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
