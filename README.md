# Bot Pengingat Tugas

Bot Telegram berbasis Python untuk mencatat tugas kuliah dan mengirim pengingat otomatis sebelum deadline. Proyek ini dirancang ringan, mudah dijalankan di lokal maupun server, dan dilengkapi unit test offline.

## Masalah & Solusi

- **Masalah:** Deadline tugas kuliah sering terlewat karena jadwal dan pengumuman tercecer di grup chat.
- **Solusi:** Bot pribadi di Telegram yang menyimpan daftar tugas ke SQLite, mengirim pengingat bertahap di waktu krusial, dan menyediakan tombol interaktif untuk menandai tugas selesai langsung dari notifikasi.

## Fitur Utama

- `/start` — menampilkan panduan singkat perintah bot.
- `/tambah Nama Tugas | YYYY-MM-DD HH:MM` — menyimpan tugas baru beserta validasi format dan pengecekan deadline.
- `/list` — menampilkan daftar tugas aktif milik chat tersebut, terurut dari deadline terdekat.
- `/hapus <nomor>` — menghapus tugas berdasarkan ID.
- **Pengingat otomatis (tiap 60 detik):** mengirim notifikasi pada batas **H-3**, **H-1**, **3 jam sebelum deadline**, dan **saat deadline tiba**.
- **Tombol inline `✅ Selesai`:** menempel di setiap pesan pengingat agar tugas bisa langsung diselesaikan dari notifikasi tanpa perlu mengetik `/hapus`.

## Teknologi & Keputusan Desain

- **Teknologi:** Python, `python-telegram-bot` (`JobQueue` / `APScheduler`), SQLite (`sqlite3`), `zoneinfo` + `tzdata`, `pytest`, dan Docker.
- **Anti-duplikat dengan kolom `tahap` (`0`–`4`):** setiap tugas menyimpan batas pengingat yang sudah dilewati, sehingga pengingat tidak terkirim dua kali saat pengecekan tiap 60 detik. Batas yang sudah lewat ketika tugas dibuat otomatis dilewati.
- **Migrasi & inisialisasi database otomatis:** `siapkan_db()` mengecek skema lewat `PRAGMA table_info`, menambahkan kolom `tahap` bila memakai database versi lama, dan membuat folder induk `DB_FILE` otomatis (memudahkan mount volume di server seperti `/data/tugas.db`).
- **Keamanan & ketahanan:**
  - `BOT_TOKEN` dibaca dari variabel lingkungan, dibersihkan dari spasi/baris baru di ujung, dan divalidasi sebelum bot menyala.
  - Level log `httpx` dinaikkan ke `WARNING` agar URL API yang memuat token bot tidak tercatat di log.
  - Isolasi `chat_id` pada `/list`, `/hapus`, dan tombol `✅ Selesai` mencegah satu chat melihat atau menghapus tugas milik chat lain.
  - Mengabaikan pesan hasil edit (`filters.UpdateType.MESSAGE` dan guard `if not update.message`) serta menangani `BadRequest` saat tombol `✅ Selesai` terketuk dua kali terlalu cepat (*double-tap*).
- **Pengujian offline (`pytest`):** 40 unit test memverifikasi parser input, perhitungan tahap, migrasi SQLite, seluruh perintah bot, `CallbackQueryHandler`, hingga simulasi gangguan jaringan (`TelegramError`/`Forbidden`) menggunakan `tmp_path` dan `monkeypatch` tanpa menyentuh database asli.

## Struktur Proyek

```text
.
├── bot.py                 # Logika utama bot, SQLite, JobQueue, dan callback tombol
├── tests/
│   └── test_bot.py        # 40 unit test offline dengan pytest
├── requirements.txt       # Dependensi produksi untuk menjalankan bot
├── requirements-dev.txt   # Dependensi pengembangan & testing (pytest)
├── pytest.ini             # Konfigurasi pythonpath untuk pytest
├── Dockerfile             # Image container siap deploy (non-root, volume /data)
├── .dockerignore          # Mengecualikan file lokal, database, dan test dari image
├── Procfile               # Konfigurasi worker untuk platform PaaS
├── .env.example           # Contoh variabel lingkungan (tanpa token)
├── .gitignore             # Mengabaikan tugas.db, .env, .venv/, dan cache
├── PROJECT.md             # Catatan lanjutan dan keputusan desain proyek
└── README.md              # Dokumentasi proyek
```

## Cara Menjalankan di Lokal

1. Buat bot baru lewat `@BotFather` di Telegram dan salin tokennya.
2. Siapkan virtual environment dan pasang dependensi:

   **Mac / Linux:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   export BOT_TOKEN="TEMPEL_TOKEN_ANDA_DI_SINI"
   python bot.py
   ```

   **Windows (PowerShell):**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   $env:BOT_TOKEN="TEMPEL_TOKEN_ANDA_DI_SINI"
   python bot.py
   ```

3. Variabel lingkungan opsional (lihat [.env.example](.env.example)):
   - `ZONA` — zona waktu IANA (bawaan: `Asia/Makassar`, bisa diganti misalnya `Asia/Jakarta` atau `Asia/Jayapura`).
   - `DB_FILE` — lokasi file database SQLite (bawaan: `tugas.db`).

## Menjalankan Unit Test

```bash
pip install -r requirements-dev.txt
pytest -v
```

Seluruh pengujian berjalan offline tanpa membutuhkan `BOT_TOKEN` asli dan memakai database sementara sehingga `tugas.db` lokal tetap aman.

## Deploy Online (24 Jam)

Karena bot memakai `run_polling()` dan `JobQueue` secara terus-menerus, jalankan sebagai **background worker / container** (bukan layanan web gratis yang tidur saat idle):

1. Build dan jalankan menggunakan `Dockerfile` (atau sambungkan repositori ke Railway / VPS / platform container lain yang memakai `Procfile`).
2. Pasang *persistent volume* di `/data` agar `DB_FILE=/data/tugas.db` tidak hilang saat container restart.
3. Isi variabel lingkungan `BOT_TOKEN` (dan opsional `ZONA`) di pengaturan server.

> **Penting:** Pastikan `python bot.py` di laptop/Mac sudah dimatikan (`Ctrl + C`) sebelum menyalakan versi server agar Telegram tidak menampilkan error `Conflict` akibat dua proses memakai token yang sama bersamaan.

## Screenshot

_Tambahkan tangkapan layar dari Telegram HP di sini (disarankan menyimpan gambar di folder `assets/` atau `docs/`):_
- Contoh penggunaan `/tambah` dan `/list`
- Notifikasi pengingat otomatis dengan tombol `✅ Selesai`
- Tampilan pesan setelah tombol `✅ Selesai` diklik
