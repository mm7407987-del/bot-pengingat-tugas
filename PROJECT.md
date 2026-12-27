# Bot Pengingat Tugas: Dokumen Lanjutan Proyek

> Untuk asisten AI yang melanjutkan: baca seluruh dokumen ini sebelum mengubah kode. Balas dalam bahasa Indonesia.

## Tujuan
Proyek untuk portofolio, magang, dan kerja. Bot Telegram yang mencatat tugas kuliah dan mengingatkan sebelum deadline.

## Teknologi
Python, python-telegram-bot (`JobQueue`), FastAPI, SQLite, PostgreSQL (`psycopg`), `zoneinfo` + `tzdata`, `pytest`, Docker, Vercel, Neon, `cron-job.org`. Token & rahasia dari variabel lingkungan (`BOT_TOKEN`, `DATABASE_URL`, `WEBHOOK_SECRET`, `CRON_SECRET`).

## Status
- [x] `/start`
- [x] `/tambah Nama | YYYY-MM-DD HH:MM`, `/list`, `/hapus <nomor>`
- [x] Pengingat otomatis: H-3, H-1, 3 jam sebelum, dan saat deadline (dicek tiap 60 detik di mode lokal atau lewat Cron di mode cloud)
- [x] Uji di Telegram asli (termasuk perbaikan pembersihan BOT_TOKEN/env dan pengabaian pesan edit)
- [x] Unit test dengan pytest (52 unit test di `tests/test_bot.py` & `tests/test_server.py`)
- [x] Tombol "✅ Selesai" pada pesan pengingat (`InlineKeyboard` & `CallbackQueryHandler`)
- [x] File kesiapan deploy (`Dockerfile`, `.dockerignore`, `Procfile`, `.env.example`, `api/index.py`, `vercel.json`)
- [x] Hosting 24 jam gratis (Vercel FastAPI Webhook + Neon PostgreSQL + cron-job.org)
- [x] Screenshot asli Telegram HP di `README.md`
- [ ] Uji coba oleh teman sekelas

## Keputusan desain
- Zona waktu bawaan `Asia/Makassar` (WITA), bisa diganti lewat variabel `ZONA`.
- Kolom `tahap` (0-4) mencatat batas pengingat yang sudah terlewati, supaya tidak terkirim dua kali. Batas yang sudah lewat saat tugas dibuat dilewati.
- `/hapus` dan tombol `✅ Selesai` mengecek `chat_id`, jadi satu chat tidak bisa menghapus tugas chat lain.
- Log `httpx` diredam agar token tidak tercatat.
- Mode dual database: memakai SQLite (`DB_FILE`, folder induknya dibuat otomatis) bila `DATABASE_URL` kosong, dan PostgreSQL (`psycopg`, `chat_id BIGINT`, `prepare_threshold=None`) bila `DATABASE_URL` diisi.
- Endpoint serverless di `api/index.py` (memakai preset `"framework": "fastapi"` di `vercel.json` tanpa rewrite path): `/api/webhook` diverifikasi dengan header `X-Telegram-Bot-Api-Secret-Token` (`WEBHOOK_SECRET`) dan `/api/cron` dengan `X-Cron-Secret`/`Authorization: Bearer` (`CRON_SECRET`) menggunakan `hmac.compare_digest`.

## Ide pengembangan (belum dikerjakan)
1. Pengingat untuk grup kelas (perlu diputuskan siapa yang boleh menghapus)
2. Jadwal kuliah mingguan
3. Input bahasa biasa, misalnya "kumpul laporan Jumat jam 10"
4. Zona waktu per pengguna

## Aturan
- Jangan menulis token di kode atau mengunggahnya ke GitHub. `tugas.db` dan `.env` masuk `.gitignore`.
- Jelaskan setiap perubahan, karena pemilik proyek perlu bisa menerangkannya saat wawancara.

## Menjalankan
```
pip install -r requirements.txt
# PowerShell: $env:BOT_TOKEN="token_kamu"
# Mac/Linux:  export BOT_TOKEN="token_kamu"
python bot.py
```

## File kode
Ada di folder yang sama dengan dokumen ini: `api/index.py`, `assets/`, `bot.py`, `vercel.json`, `requirements.txt`, `requirements-dev.txt`, `pytest.ini`, `tests/test_bot.py`, `tests/test_server.py`, `Dockerfile`, `.dockerignore`, `Procfile`, `.env.example`, `.gitignore`, `README.md`.
