# Bot Pengingat Tugas

Bot Telegram berbasis Python untuk mencatat tugas kuliah dan mengirim pengingat otomatis sebelum deadline. Proyek ini mendukung **arsitektur dual-mode**: dapat dijalankan secara lokal maupun **online 24 jam gratis** secara *serverless*, dan dilengkapi **52 unit test offline**.

## Masalah & Solusi

- **Masalah:** Deadline tugas kuliah sering terlewat karena jadwal dan pengumuman tercecer di grup chat.
- **Solusi:** Bot pribadi di Telegram yang menyimpan daftar tugas ke database, mengirim pengingat bertahap di waktu krusial, dan menyediakan tombol interaktif untuk menandai tugas selesai langsung dari pesan notifikasi.

## Screenshot (Live di Telegram HP)

<table>
  <tr>
    <td align="center">
      <img src="assets/demo-tambah-list.jpg" alt="Tambah dan lihat daftar tugas di Telegram" width="280">
      <br><sub>Perintah <code>/tambah</code> dan <code>/list</code></sub>
    </td>
    <td align="center">
      <img src="assets/demo-pengingat-selesai.jpg" alt="Pengingat otomatis dan tombol Selesai di Telegram" width="280">
      <br><sub>Notifikasi otomatis dan tombol <code>✅ Selesai</code></sub>
    </td>
  </tr>
</table>

## Fitur Utama

- `/start` — menampilkan panduan singkat perintah bot.
- `/tambah Nama Tugas | YYYY-MM-DD HH:MM` — menyimpan tugas baru beserta validasi format dan pengecekan deadline.
- `/list` — menampilkan daftar tugas aktif milik chat tersebut, terurut dari deadline terdekat.
- `/hapus <nomor>` — menghapus tugas berdasarkan ID.
- **Pengingat otomatis:** mengirim notifikasi pada batas **H-3**, **H-1**, **3 jam sebelum deadline**, dan **saat deadline tiba**.
- **Tombol inline `✅ Selesai`:** menempel di setiap pesan pengingat agar tugas bisa langsung diselesaikan dari notifikasi (tahan *double-tap* dan memberi info jelas bila tugas sudah dihapus sebelumnya).

## Arsitektur Dual-Mode

```mermaid
flowchart TD
    User["Pengguna Telegram (HP)"]

    subgraph Cloud["Mode Serverless 24 Jam Gratis (v2)"]
        V["Vercel (FastAPI: api/index.py)"]
        N[("Neon PostgreSQL")]
        C["cron-job.org (tiap 5 menit)"]
        User <-->|"HTTPS Webhook (/api/webhook)"| V
        C -->|"GET /api/cron + X-Cron-Secret"| V
        V <-->|"psycopg (DATABASE_URL)"| N
    end

    subgraph Lokal["Mode Lokal / VPS (v1)"]
        B["bot.py (Polling + JobQueue 60 detik)"]
        S[("SQLite (DB_FILE)")]
        User <-->|"Long Polling"| B
        B <-->|"sqlite3"| S
    end
```

## Teknologi & Keputusan Desain

- **Teknologi:** Python, `python-telegram-bot` (`JobQueue` / `APScheduler`), FastAPI, SQLite (`sqlite3`), PostgreSQL (`psycopg`), `zoneinfo` + `tzdata`, `pytest`, Vercel, Neon, `cron-job.org`, dan Docker.
- **Dual database (`SQLite` + `PostgreSQL`):** Jika `DATABASE_URL` kosong, bot otomatis memakai SQLite lokal (`DB_FILE`); jika diisi, otomatis memakai PostgreSQL cloud.
  - Kolom `chat_id` di PostgreSQL memakai tipe **`BIGINT`** karena ID grup/supergroup Telegram dapat melebihi batas integer 32-bit.
  - Koneksi memakai `prepare_threshold=None` agar kompatibel dengan *connection pooler* seperti Neon Pooler dan Supabase Transaction Pooler.
  - Fungsi `jalankan()` menerjemahkan placeholder `?` menjadi `%s` dan mengecek `cur.description is not None` sebelum memanggil `fetchall()`.
- **Anti-duplikat dengan kolom `tahap` (`0`–`4`):** Setiap tugas mencatat batas pengingat yang sudah dilewati supaya pengingat tidak terkirim dua kali, dan batas yang sudah terlewati saat tugas dibuat otomatis dilewati.
- **Keamanan & ketahanan:**
  - `BOT_TOKEN` dibaca dari variabel lingkungan, dibersihkan dari spasi/baris baru di ujung (`strip()`), dan divalidasi sebelum bot berjalan.
  - Level log `httpx` diredam ke `WARNING` agar URL API yang memuat token tidak tercatat di log.
  - Isolasi `chat_id` pada `/list`, `/hapus`, dan tombol `✅ Selesai`, serta penjaga rentang ID agar angka di luar batas 32-bit tidak memicu error database.
  - Mengabaikan pesan hasil edit (`filters.UpdateType.MESSAGE` dan guard `if not update.message`), serta menangani `BadRequest` ketika tombol `✅ Selesai` diketuk dua kali terlalu cepat.
  - Endpoint serverless `/api/webhook` (`X-Telegram-Bot-Api-Secret-Token`) dan `/api/cron` (`X-Cron-Secret` atau `Authorization: Bearer`) diverifikasi menggunakan perbandingan waktu konstan `hmac.compare_digest`.
- **52 unit test offline (`pytest`):** Menguji parser input, perhitungan tahap, migrasi SQLite, adapter PostgreSQL, perintah bot, `CallbackQueryHandler`, simulasi gangguan `TelegramError`/`Forbidden`, dan seluruh endpoint FastAPI secara offline menggunakan `tmp_path`, `monkeypatch`, dan `TestClient` tanpa menyentuh database asli.

## Struktur Proyek

```text
.
├── api/
│   └── index.py           # Endpoint FastAPI serverless (/api/health, /api/webhook, /api/cron)
├── assets/
│   ├── demo-tambah-list.jpg
│   └── demo-pengingat-selesai.jpg
├── tests/
│   ├── test_bot.py        # 44 unit test logika bot, SQLite, dan adapter PostgreSQL
│   └── test_server.py     # 8 unit test endpoint FastAPI (Webhook & Cron)
├── bot.py                 # Logika utama bot, dual database, JobQueue, dan callback tombol
├── vercel.json            # Preset FastAPI native untuk deployment Vercel
├── requirements.txt       # Dependensi produksi (PTB, FastAPI, psycopg, tzdata)
├── requirements-dev.txt   # Dependensi pengembangan & testing (pytest)
├── pytest.ini             # Konfigurasi pythonpath untuk pytest
├── Dockerfile             # Image container siap deploy untuk mode worker/VPS
├── .dockerignore          # Mengecualikan file lokal, database, aset, dan test dari image
├── Procfile               # Konfigurasi worker untuk platform PaaS
├── .env.example           # Contoh daftar variabel lingkungan (tanpa rahasia)
├── .gitignore             # Mengabaikan tugas.db, .env, .venv/, cache, dan .DS_Store
├── PROJECT.md             # Catatan lanjutan, status, dan keputusan desain proyek
└── README.md              # Dokumentasi proyek
```

## Cara Menjalankan di Lokal (Mode Polling + SQLite)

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
   - `DB_FILE` — lokasi file SQLite saat mode lokal/VPS (bawaan: `tugas.db`; folder induknya dibuat otomatis).

## Menjalankan Unit Test

```bash
pip install -r requirements-dev.txt
pytest -v
```

Seluruh **52 unit test** berjalan offline tanpa membutuhkan `BOT_TOKEN` asli maupun koneksi database cloud.

## Deploy Online 24 Jam Gratis (Vercel + Neon + cron-job.org)

1. **Siapkan 2 secret acak** untuk mengamankan endpoint:
   ```bash
   python3 -c "import secrets; print('WEBHOOK_SECRET:', secrets.token_urlsafe(24)); print('CRON_SECRET:', secrets.token_urlsafe(24))"
   ```
2. **Deploy ke Vercel (Hobby / Free):**
   - Import repositori GitHub ini di [vercel.com](https://vercel.com) (otomatis terbaca sebagai FastAPI lewat `vercel.json`).
   - Isi environment variables: `BOT_TOKEN`, `ZONA` (`Asia/Makassar`), `WEBHOOK_SECRET`, dan `CRON_SECRET`.
3. **Tambahkan Neon Serverless Postgres:**
   - Dari tab **Storage** di proyek Vercel, buat database **Neon** gratis lalu sambungkan ke proyek (otomatis menambahkan `DATABASE_URL`), kemudian **Redeploy** sekali.
   - Uji `https://URL-VERCEL-ANDA/api/health` hingga mengembalikan `{"status":"ok","service":"bot-pengingat-tugas"}`.
4. **Daftarkan Webhook ke Telegram** *(pastikan bot lokal `python bot.py` sudah dimatikan)*:
   ```bash
   curl -X POST "https://api.telegram.org/bot${BOT_TOKEN}/setWebhook" \
     -H "Content-Type: application/json" \
     -d "{\"url\":\"https://URL-VERCEL-ANDA/api/webhook\",\"secret_token\":\"${WEBHOOK_SECRET}\"}"
   ```
5. **Pasang penjadwal Cron gratis di `cron-job.org`:**
   - Arahkan ke `https://URL-VERCEL-ANDA/api/cron` tiap 5 menit dengan header `X-Cron-Secret` berisi `CRON_SECRET` Anda.

> **Alternatif Docker / VPS:** Jika ingin menjalankan mode `polling` + SQLite di VPS pribadi, tersedia `Dockerfile` (user non-root, volume `/data` dengan `DB_FILE=/data/tugas.db`) dan `Procfile`. Matikan Webhook (`deleteWebhook`) terlebih dahulu bila kembali memakai mode polling.
