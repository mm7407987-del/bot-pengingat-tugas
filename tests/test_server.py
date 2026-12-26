"""Unit test offline untuk endpoint FastAPI serverless (Webhook & Cron)."""
from fastapi.testclient import TestClient

import api.index as server
import bot

client = TestClient(server.app)


def test_health_endpoints():
    for path in ("/", "/api/health"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok", "service": "bot-pengingat-tugas"}


def test_webhook_secret_belum_diisi(monkeypatch):
    monkeypatch.delenv("WEBHOOK_SECRET", raising=False)
    resp = client.post("/api/webhook", json={"update_id": 1})
    assert resp.status_code == 500
    assert "WEBHOOK_SECRET" in resp.json()["detail"]


def test_webhook_secret_salah_atau_kosong(monkeypatch):
    monkeypatch.setenv("WEBHOOK_SECRET", "rahasia-webhook")

    resp_kosong = client.post("/api/webhook", json={"update_id": 1})
    assert resp_kosong.status_code == 403

    resp_salah = client.post(
        "/api/webhook",
        json={"update_id": 1},
        headers={"X-Telegram-Bot-Api-Secret-Token": "salah"},
    )
    assert resp_salah.status_code == 403
    assert server._cocok_secret("salah-ü", "rahasia-webhook") is False


def test_webhook_json_tidak_valid(monkeypatch):
    monkeypatch.setenv("WEBHOOK_SECRET", "rahasia-webhook")
    headers = {"X-Telegram-Bot-Api-Secret-Token": "rahasia-webhook"}

    resp_rusak = client.post("/api/webhook", content="bukan json", headers=headers)
    assert resp_rusak.status_code == 400

    resp_list = client.post("/api/webhook", json=[1, 2, 3], headers=headers)
    assert resp_list.status_code == 400


def test_webhook_sukses(monkeypatch):
    monkeypatch.setenv("WEBHOOK_SECRET", "rahasia-webhook")
    monkeypatch.setenv("BOT_TOKEN", " 123:ABC\n")
    terpanggil = []

    async def palsu_proses(payload, token):
        terpanggil.append((payload, token))

    monkeypatch.setattr(bot, "proses_update_webhook", palsu_proses)

    payload = {"update_id": 42, "message": {"message_id": 1, "text": "/list"}}
    resp = client.post(
        "/api/webhook",
        json=payload,
        headers={"X-Telegram-Bot-Api-Secret-Token": "rahasia-webhook"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    assert terpanggil == [(payload, "123:ABC")]


def test_cron_secret_belum_diisi(monkeypatch):
    monkeypatch.delenv("CRON_SECRET", raising=False)
    resp = client.get("/api/cron")
    assert resp.status_code == 500
    assert "CRON_SECRET" in resp.json()["detail"]


def test_cron_secret_salah_atau_kosong(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "rahasia-cron")

    assert client.get("/api/cron").status_code == 401
    assert (
        client.get("/api/cron", headers={"X-Cron-Secret": "salah"}).status_code == 401
    )
    assert (
        client.post(
            "/api/cron", headers={"Authorization": "Bearer salah"}
        ).status_code
        == 401
    )


def test_cron_sukses_header_cron_dan_bearer(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "rahasia-cron")
    monkeypatch.setenv("BOT_TOKEN", "123:ABC")
    terpanggil = []

    async def palsu_cron(token):
        terpanggil.append(token)

    monkeypatch.setattr(bot, "jalankan_pengingat_sekali", palsu_cron)

    resp_get = client.get("/api/cron", headers={"X-Cron-Secret": "rahasia-cron"})
    assert resp_get.status_code == 200
    assert resp_get.json() == {"ok": True}

    resp_post = client.post(
        "/api/cron", headers={"Authorization": "Bearer rahasia-cron"}
    )
    assert resp_post.status_code == 200
    assert resp_post.json() == {"ok": True}
    assert terpanggil == ["123:ABC", "123:ABC"]
