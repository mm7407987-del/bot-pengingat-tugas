# Bot Pengingat Tugas: Dokumen Lanjutan Proyek

> Untuk asisten AI yang melanjutkan: baca seluruh dokumen ini sebelum mengubah kode. Balas dalam bahasa Indonesia.

## Tujuan
Proyek untuk portofolio, magang, dan kerja. Bot Telegram yang mencatat tugas kuliah dan mengingatkan sebelum deadline.

## Teknologi
Python, python-telegram-bot (dengan JobQueue), SQLite, zoneinfo. Token dari variabel lingkungan `BOT_TOKEN`.

## Status
- [x] `/start`
- [x] `/tambah Nama | YYYY-MM-DD HH:MM`, `/list`, `/hapus <nomor>`
- [x] Pengingat otomatis: H-3, H-1, 3 jam sebelum, dan saat deadline (dicek tiap 60 detik)
- [x] Uji di Telegram asli (termasuk perbaikan pembersihan BOT_TOKEN/env dan pengabaian pesan edit)
- [x] Unit test dengan pytest (`tests/test_bot.py`)
- [x] Tombol "✅ Selesai" pada pesan pengingat (`InlineKeyboard` & `CallbackQueryHandler`)
- [x] File kesiapan deploy (`Dockerfile`, `.dockerignore`, `Procfile`, `.env.example`) dan pelengkapan `README.md`
- [ ] Hosting agar hidup terus
- [ ] Screenshot di README dan uji coba oleh teman sekelas

## Keputusan desain
- Zona waktu bawaan `Asia/Makassar` (WITA), bisa diganti lewat variabel `ZONA`.
- Kolom `tahap` (0-4) mencatat batas pengingat yang sudah terlewati, supaya tidak terkirim dua kali. Batas yang sudah lewat saat tugas dibuat dilewati.
- `/hapus` mengecek `chat_id`, jadi satu chat tidak bisa menghapus tugas chat lain.
- Log `httpx` diredam agar token tidak tercatat.
- Lokasi database bisa diganti lewat variabel `DB_FILE`, dan `siapkan_db()` otomatis membuat folder induknya jika belum ada (mendukung mount volume seperti `/data/tugas.db`).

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
Ada di folder yang sama dengan dokumen ini: `bot.py`, `requirements.txt`, `requirements-dev.txt`, `pytest.ini`, `tests/test_bot.py`, `Dockerfile`, `.dockerignore`, `Procfile`, `.env.example`, `.gitignore`, `README.md`.
