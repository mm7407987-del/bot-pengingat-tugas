"""Bot pengingat tugas: /start, /tambah, /list, /hapus, pengingat otomatis, dan tombol Selesai."""
import logging
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    filters,
)

DB_FILE = os.environ.get("DB_FILE", "").strip() or "tugas.db"
# WIB: Asia/Jakarta, WITA: Asia/Makassar, WIT: Asia/Jayapura
ZONA = ZoneInfo(os.environ.get("ZONA", "").strip() or "Asia/Makassar")
# Pengingat dikirim saat sisa waktu mencapai: 3 hari, 1 hari, 3 jam, dan saat deadline
BATAS = [timedelta(days=3), timedelta(days=1), timedelta(hours=3), timedelta(0)]
FORMAT_WAKTU = "%Y-%m-%d %H:%M"
CONTOH = "/tambah Laporan Fisika | 2027-01-10 23:59"


# ---------- Database ----------
def jalankan(sql, data=()):
    """Jalankan satu perintah SQL, kembalikan (hasil, jumlah baris berubah)."""
    with closing(sqlite3.connect(DB_FILE)) as db, db:
        cur = db.execute(sql, data)
        return cur.fetchall(), cur.rowcount


def siapkan_db():
    folder = os.path.dirname(DB_FILE)
    if folder:
        os.makedirs(folder, exist_ok=True)
    jalankan(
        """CREATE TABLE IF NOT EXISTS tugas (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               chat_id INTEGER NOT NULL,
               nama TEXT NOT NULL,
               deadline TEXT NOT NULL,
               tahap INTEGER NOT NULL DEFAULT 0
           )"""
    )
    # Database dari versi sebelumnya belum punya kolom "tahap"
    kolom, _ = jalankan("PRAGMA table_info(tugas)")
    if "tahap" not in [k[1] for k in kolom]:
        jalankan("ALTER TABLE tugas ADD COLUMN tahap INTEGER NOT NULL DEFAULT 0")


# ---------- Waktu ----------
def sekarang():
    return datetime.now(ZONA)


def sisa_waktu(deadline):
    return datetime.strptime(deadline, FORMAT_WAKTU).replace(tzinfo=ZONA) - sekarang()


def hitung_tahap(sisa):
    """Berapa batas pengingat yang sudah terlewati (0-4)."""
    return sum(sisa <= batas for batas in BATAS)


def tulis_sisa(sisa):
    menit = int(sisa.total_seconds() // 60)
    hari, menit = divmod(menit, 1440)
    jam, menit = divmod(menit, 60)
    bagian = [f"{n} {s}" for n, s in ((hari, "hari"), (jam, "jam"), (menit, "menit")) if n]
    return " ".join(bagian) or "kurang dari 1 menit"


# ---------- Membaca input ----------
def baca_tugas(teks):
    """'Nama | 2027-01-10 23:59' -> (nama, deadline). ValueError jika salah."""
    nama, pemisah, waktu = teks.rpartition("|")
    nama, waktu = nama.strip(), waktu.strip()
    if not pemisah or not nama:
        raise ValueError("format")
    deadline = datetime.strptime(waktu, FORMAT_WAKTU)
    return nama, deadline.strftime(FORMAT_WAKTU)


# ---------- Perintah bot ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    await update.message.reply_text(
        "Halo! Aku bot pengingat tugas.\n\n"
        f"Tambah: {CONTOH}\n"
        "Lihat: /list\n"
        "Hapus: /hapus <nomor>"
    )


async def tambah(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    bagian = (update.message.text or "").split(maxsplit=1)
    try:
        nama, deadline = baca_tugas(bagian[1] if len(bagian) > 1 else "")
    except ValueError:
        await update.message.reply_text(f"Formatnya belum pas. Contoh:\n{CONTOH}")
        return
    sisa = sisa_waktu(deadline)
    if sisa <= timedelta(0):
        await update.message.reply_text("Deadline itu sudah lewat. Cek lagi tanggalnya.")
        return
    jalankan(
        "INSERT INTO tugas (chat_id, nama, deadline, tahap) VALUES (?, ?, ?, ?)",
        (update.effective_chat.id, nama, deadline, hitung_tahap(sisa)),
    )
    await update.message.reply_text(f"Tersimpan ✅ {nama} ({deadline})")


async def daftar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    baris, _ = jalankan(
        "SELECT id, nama, deadline FROM tugas WHERE chat_id = ? ORDER BY deadline",
        (update.effective_chat.id,),
    )
    if not baris:
        await update.message.reply_text("Belum ada tugas.")
        return
    isi = "\n".join(f"{i}. {nama} - {deadline}" for i, nama, deadline in baris)
    await update.message.reply_text(f"Daftar tugas:\n{isi}")


async def hapus(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    try:
        nomor = int(context.args[0])
        # chat_id ikut dicek agar orang lain tidak bisa menghapus tugasmu
        _, terhapus = jalankan(
            "DELETE FROM tugas WHERE id = ? AND chat_id = ?",
            (nomor, update.effective_chat.id),
        )
    except (IndexError, ValueError, OverflowError):
        await update.message.reply_text("Contoh: /hapus 1")
        return
    pesan = "Tugas dihapus 🗑️" if terhapus else "Nomor tugas tidak ditemukan."
    await update.message.reply_text(pesan)


# ---------- Pengingat otomatis ----------
def tombol_selesai(nomor):
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("✅ Selesai", callback_data=f"selesai:{nomor}")]]
    )


async def cek_pengingat(context: ContextTypes.DEFAULT_TYPE):
    baris, _ = jalankan("SELECT id, chat_id, nama, deadline, tahap FROM tugas")
    for nomor, chat_id, nama, deadline, tahap in baris:
        sisa = sisa_waktu(deadline)
        tahap_baru = hitung_tahap(sisa)
        if tahap_baru <= tahap:
            continue
        if sisa > timedelta(0):
            pesan = f"⏰ {tulis_sisa(sisa)} lagi: {nama} ({deadline})"
        else:
            pesan = f"🚨 Waktunya habis: {nama} ({deadline})"
        try:
            await context.bot.send_message(
                chat_id=chat_id,
                text=pesan,
                reply_markup=tombol_selesai(nomor),
            )
        except Forbidden:
            logging.warning("Bot diblokir oleh chat %s", chat_id)
        except TelegramError:
            logging.exception("Gagal mengirim, dicoba lagi nanti")
            continue
        jalankan("UPDATE tugas SET tahap = ? WHERE id = ?", (tahap_baru, nomor))


async def selesai_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()
    if not update.effective_chat:
        return
    try:
        _, nomor_teks = query.data.split(":", 1)
        nomor = int(nomor_teks)
        # chat_id ikut dicek agar chat lain tidak bisa menandai selesai tugas milikmu
        _, terhapus = jalankan(
            "DELETE FROM tugas WHERE id = ? AND chat_id = ?",
            (nomor, update.effective_chat.id),
        )
    except (ValueError, OverflowError):
        return

    teks_lama = query.message.text if query.message and query.message.text else ""
    if terhapus:
        status = "✅ Ditandai selesai."
    else:
        status = "ℹ️ Tugas ini sudah selesai atau dihapus sebelumnya."
    teks_baru = f"{teks_lama}\n\n{status}" if teks_lama else status

    try:
        await query.edit_message_text(text=teks_baru)
    except BadRequest:
        logging.debug("Pesan pengingat sudah diubah sebelumnya untuk tugas %s", nomor)


def ambil_token(nilai=None):
    """Ambil dan bersihkan BOT_TOKEN dari env (atau nilai yang diberikan)."""
    mentah = os.environ.get("BOT_TOKEN", "") if nilai is None else nilai
    token = mentah.strip()
    if not token:
        raise SystemExit("BOT_TOKEN belum diisi.")
    if any(c.isspace() for c in token):
        raise SystemExit(
            "BOT_TOKEN tidak valid karena mengandung spasi atau baris baru. "
            "Pastikan menyalin satu baris token saja."
        )
    return token


def main():
    token = ambil_token()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # httpx mencatat URL yang berisi token, jadi hanya tampilkan peringatan
    logging.getLogger("httpx").setLevel(logging.WARNING)
    siapkan_db()
    app = Application.builder().token(token).build()
    hanya_pesan_baru = filters.UpdateType.MESSAGE
    app.add_handler(CommandHandler("start", start, filters=hanya_pesan_baru))
    app.add_handler(CommandHandler("tambah", tambah, filters=hanya_pesan_baru))
    app.add_handler(CommandHandler("list", daftar, filters=hanya_pesan_baru))
    app.add_handler(CommandHandler("hapus", hapus, filters=hanya_pesan_baru))
    app.add_handler(CallbackQueryHandler(selesai_callback, pattern=r"^selesai:\d+$"))
    app.job_queue.run_repeating(cek_pengingat, interval=60, first=5)
    print("Bot berjalan. Tekan Ctrl+C untuk berhenti.")
    app.run_polling()


if __name__ == "__main__":
    main()
