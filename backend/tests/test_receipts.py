"""Фото чека к оплате и выдаче денег: сжимается, видно только владельцу, клиенту уходит в бот."""
import io

from PIL import Image


def _photo(w=4000, h=3000) -> bytes:
    im = Image.effect_noise((w, h), 60).convert("RGB")
    b = io.BytesIO()
    im.save(b, "JPEG", quality=95)
    return b.getvalue()


def test_receipt_upload_compress_and_private(api, db, setup, notifier):
    a = setup["a"]
    p = api.post(f"/api/clients/{a}/payments", json={"amount": "100", "currency": "USD"}).json()
    raw = _photo()
    r = api.post(f"/api/payments/{p['id']}/receipt", files={"file": ("chek.jpg", raw, "image/jpeg")})
    assert r.status_code == 200, r.text
    assert r.json()["has_receipt"] is True
    assert ("receipt_added", f"payment:{p['id']}") in notifier.events
    img = api.get(f"/api/payments/{p['id']}/receipt")
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert len(img.content) < len(raw) / 3
    assert max(Image.open(io.BytesIO(img.content)).size) == 1280
    # без входа чек не отдаётся
    anon = api.get(f"/api/payments/{p['id']}/receipt", headers={"Authorization": ""})
    assert anon.status_code == 401
    from hissobot.models import PaymentRequest
    name = db.get(PaymentRequest, p["id"]).receipt
    assert api.get(f"/media/receipts/{name}").status_code == 404
    # в карточке клиента видно, что чек есть
    ev = [e for e in api.get(f"/api/clients/{a}").json()["history"] if e["ref_type"] == "payment"][0]
    assert ev["has_receipt"] is True


def test_payout_receipt_and_bad_file(api, setup):
    a = setup["a"]
    p = api.post(f"/api/clients/{a}/payouts", json={"amount": "50", "currency": "USD"}).json()
    assert api.post(f"/api/payouts/{p['id']}/receipt", files={"file": ("x.jpg", _photo(800, 600), "image/jpeg")}).status_code == 200
    bad = api.post(f"/api/payouts/{p['id']}/receipt", files={"file": ("x.jpg", b"not an image", "image/jpeg")})
    assert bad.status_code == 400 and "чека" in bad.json()["detail"]
    assert api.post("/api/transfers/1/receipt", files={"file": ("x.jpg", b"x", "image/jpeg")}).status_code == 404
