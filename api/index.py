"""Endpoint FastAPI serverless untuk Vercel (Webhook Telegram & Cron pengingat)."""
import hmac
import logging
import os
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request

ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import bot  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
# httpx mencatat URL yang berisi token, jadi hanya tampilkan peringatan
logging.getLogger("httpx").setLevel(logging.WARNING)

app = FastAPI(title="Bot Pengingat Tugas")


def _cocok_secret(masuk: str, harapan: str) -> bool:
    if not masuk or not harapan:
        return False
    return hmac.compare_digest(masuk.encode("utf-8"), harapan.encode("utf-8"))


def _ambil_bot_token() -> str:
    try:
        return bot.ambil_token()
    except SystemExit as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def _ekstrak_cron_secret(request: Request) -> str:
    header_khusus = request.headers.get("X-Cron-Secret", "").strip()
    if header_khusus:
        return header_khusus
    auth = request.headers.get("Authorization", "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


@app.get("/")
@app.get("/api/health")
def health():
    return {"status": "ok", "service": "bot-pengingat-tugas"}


@app.post("/api/webhook")
async def webhook(request: Request):
    secret_harapan = os.environ.get("WEBHOOK_SECRET", "").strip()
    if not secret_harapan:
        raise HTTPException(status_code=500, detail="WEBHOOK_SECRET belum diisi.")

    secret_masuk = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "").strip()
    if not _cocok_secret(secret_masuk, secret_harapan):
        raise HTTPException(status_code=403, detail="Secret webhook tidak valid.")

    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Payload JSON tidak valid.") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Payload JSON tidak valid.")

    token = _ambil_bot_token()
    await bot.proses_update_webhook(payload, token)
    return {"ok": True}


@app.api_route("/api/cron", methods=["GET", "POST"])
async def cron(request: Request):
    secret_harapan = os.environ.get("CRON_SECRET", "").strip()
    if not secret_harapan:
        raise HTTPException(status_code=500, detail="CRON_SECRET belum diisi.")

    secret_masuk = _ekstrak_cron_secret(request)
    if not _cocok_secret(secret_masuk, secret_harapan):
        raise HTTPException(status_code=401, detail="Secret cron tidak valid.")

    token = _ambil_bot_token()
    await bot.jalankan_pengingat_sekali(token)
    return {"ok": True}
