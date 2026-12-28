"""Unit test offline untuk Bot Pengingat Tugas."""
import asyncio
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from telegram import (
    CallbackQuery,
    Chat,
    InlineKeyboardMarkup,
    Message,
    MessageEntity,
    Update,
    User,
)
from telegram.error import BadRequest, Forbidden, TelegramError, TimedOut
from telegram.ext import CallbackQueryHandler, CommandHandler, filters

import bot


# ---------- Helper & Fixture ----------
class PesanPalsu:
    """Tiruan objek Message Telegram untuk menangkap balasan teks."""

    def __init__(self, text=""):
        self.text = text
        self.balasan = []

    async def reply_text(self, text, **kwargs):
        self.balasan.append(text)


class BotPalsu:
    """Tiruan objek context.bot untuk mencatat pesan keluar atau mensimulasikan error."""

    def __init__(self, error_kirim=None):
        self.terkirim = []
        self.markup = []
        self.error_kirim = error_kirim

    async def send_message(self, chat_id, text, reply_markup=None, **kwargs):
        if self.error_kirim is not None:
            raise self.error_kirim
        self.terkirim.append((chat_id, text))
        self.markup.append(reply_markup)


class CallbackQueryPalsu:
    """Tiruan objek CallbackQuery untuk menguji klik tombol inline."""

    def __init__(self, data="", teks_pesan="", error_edit=None, error_answer=None):
        self.data = data
        self.message = SimpleNamespace(text=teks_pesan) if teks_pesan is not None else None
        self.dijawab = False
        self.teks_edit = []
        self.error_edit = error_edit
        self.error_answer = error_answer

    async def answer(self, **kwargs):
        if self.error_answer is not None:
            raise self.error_answer
        self.dijawab = True

    async def edit_message_text(self, text, **kwargs):
        if self.error_edit is not None:
            raise self.error_edit
        self.teks_edit.append(text)


def buat_update(chat_id=100, text="", ada_pesan=True):
    pesan = PesanPalsu(text) if ada_pesan else None
    return SimpleNamespace(
        message=pesan,
        effective_chat=SimpleNamespace(id=chat_id),
    )


def buat_update_callback(
    chat_id=100,
    data="selesai:1",
    teks_pesan="",
    error_edit=None,
    error_answer=None,
    ada_query=True,
):
    query = (
        CallbackQueryPalsu(
            data=data,
            teks_pesan=teks_pesan,
            error_edit=error_edit,
            error_answer=error_answer,
        )
        if ada_query
        else None
    )
    return SimpleNamespace(
        callback_query=query,
        effective_chat=SimpleNamespace(id=chat_id),
    )


def buat_context(args=None, error_kirim=None):
    return SimpleNamespace(
        args=[] if args is None else args,
        bot=BotPalsu(error_kirim=error_kirim),
    )


@pytest.fixture
def db_uji(tmp_path, monkeypatch):
    """Gunakan SQLite sementara agar tugas.db asli tidak tersentuh."""
    path_db = tmp_path / "test_tugas.db"
    monkeypatch.setattr(bot, "DATABASE_URL", "")
    monkeypatch.setattr(bot, "DB_FILE", str(path_db))
    bot.siapkan_db()
    return path_db


def atur_waktu(monkeypatch, tahun, bulan, hari, jam, menit):
    """Bekukan waktu bot.sekarang() sesuai zona waktu bot."""
    waktu_tetap = datetime(tahun, bulan, hari, jam, menit, tzinfo=bot.ZONA)
    monkeypatch.setattr(bot, "sekarang", lambda: waktu_tetap)
    return waktu_tetap


def isi_tabel_tugas():
    baris, _ = bot.jalankan(
        "SELECT id, chat_id, nama, deadline, tahap FROM tugas ORDER BY id"
    )
    return baris


# ---------- Kelompok 1: Fungsi dasar ----------
@pytest.mark.parametrize(
    ("teks", "hasil"),
    [
        ("Laporan Fisika | 2027-01-10 23:59", ("Laporan Fisika", "2027-01-10 23:59")),
        ("Tugas | 2027-1-5 9:5", ("Tugas", "2027-01-05 09:05")),
        ("Laporan | Bab 1 | 2027-03-01 08:00", ("Laporan | Bab 1", "2027-03-01 08:00")),
    ],
)
def test_baca_tugas_valid(teks, hasil):
    assert bot.baca_tugas(teks) == hasil


@pytest.mark.parametrize(
    "teks",
    [
        "",
        "Laporan tanpa pemisah",
        "   | 2027-01-10 23:59",
        "Tugas | 2027-02-30 10:00",
        "Tugas | bukan tanggal",
    ],
)
def test_baca_tugas_tidak_valid(teks):
    with pytest.raises(ValueError):
        bot.baca_tugas(teks)


@pytest.mark.parametrize(
    ("sisa", "tahap_harapan"),
    [
        (timedelta(days=3, minutes=1), 0),
        (timedelta(days=3), 1),
        (timedelta(days=2), 1),
        (timedelta(days=1), 2),
        (timedelta(hours=5), 2),
        (timedelta(hours=3), 3),
        (timedelta(minutes=30), 3),
        (timedelta(0), 4),
        (timedelta(minutes=-5), 4),
    ],
)
def test_hitung_tahap(sisa, tahap_harapan):
    assert bot.hitung_tahap(sisa) == tahap_harapan


@pytest.mark.parametrize(
    ("sisa", "teks_harapan"),
    [
        (timedelta(days=2, hours=3, minutes=15), "2 hari 3 jam 15 menit"),
        (timedelta(hours=3), "3 jam"),
        (timedelta(seconds=45), "kurang dari 1 menit"),
    ],
)
def test_tulis_sisa(sisa, teks_harapan):
    assert bot.tulis_sisa(sisa) == teks_harapan


def test_ambil_token_valid_dan_bersih(monkeypatch):
    assert bot.ambil_token("123:ABC") == "123:ABC"
    assert bot.ambil_token("  123:ABC \r\n") == "123:ABC"

    monkeypatch.setenv("BOT_TOKEN", " 999:XYZ\n")
    assert bot.ambil_token() == "999:XYZ"


def test_ambil_token_tidak_valid(monkeypatch):
    for kosong in ("", "   \n"):
        with pytest.raises(SystemExit, match="BOT_TOKEN belum diisi."):
            bot.ambil_token(kosong)

    monkeypatch.delenv("BOT_TOKEN", raising=False)
    with pytest.raises(SystemExit, match="BOT_TOKEN belum diisi."):
        bot.ambil_token()

    for bercelah in ("123:ABC\nDEF", "123:ABC DEF"):
        with pytest.raises(SystemExit, match="tidak valid"):
            bot.ambil_token(bercelah)


# ---------- Kelompok 2: Database & migrasi ----------
def test_siapkan_db_buat_tabel_baru(db_uji):
    kolom, _ = bot.jalankan("PRAGMA table_info(tugas)")
    nama_kolom = [k[1] for k in kolom]
    assert nama_kolom == ["id", "chat_id", "nama", "deadline", "tahap"]


def test_siapkan_db_migrasi_tabel_lama(tmp_path, monkeypatch):
    path_db = tmp_path / "lama.db"
    monkeypatch.setattr(bot, "DATABASE_URL", "")
    monkeypatch.setattr(bot, "DB_FILE", str(path_db))
    with sqlite3.connect(path_db) as db:
        db.execute(
            """CREATE TABLE tugas (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   chat_id INTEGER NOT NULL,
                   nama TEXT NOT NULL,
                   deadline TEXT NOT NULL
               )"""
        )
        db.execute(
            "INSERT INTO tugas (chat_id, nama, deadline) VALUES (?, ?, ?)",
            (100, "Tugas Lama", "2027-01-10 23:59"),
        )

    bot.siapkan_db()

    kolom, _ = bot.jalankan("PRAGMA table_info(tugas)")
    assert "tahap" in [k[1] for k in kolom]
    assert isi_tabel_tugas() == [(1, 100, "Tugas Lama", "2027-01-10 23:59", 0)]


def test_siapkan_db_buat_folder_induk_otomatis(tmp_path, monkeypatch):
    path_db = tmp_path / "data" / "sub" / "tugas.db"
    monkeypatch.setattr(bot, "DATABASE_URL", "")
    monkeypatch.setattr(bot, "DB_FILE", str(path_db))

    bot.siapkan_db()

    assert path_db.exists()
    kolom, _ = bot.jalankan("PRAGMA table_info(tugas)")
    assert "tahap" in [k[1] for k in kolom]


# ---------- Kelompok 3: Perintah bot ----------
def test_start_balas_panduan():
    update = buat_update(text="/start")
    asyncio.run(bot.start(update, buat_context()))
    assert len(update.message.balasan) == 1
    balasan = update.message.balasan[0]
    assert "/tambah" in balasan
    assert "/list" in balasan
    assert "/hapus" in balasan


def test_tambah_tolak_format_salah(db_uji):
    update = buat_update(text="/tambah Laporan tanpa deadline")
    asyncio.run(bot.tambah(update, buat_context()))
    assert "Formatnya belum pas" in update.message.balasan[0]
    assert isi_tabel_tugas() == []


def test_tambah_tolak_deadline_lewat(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 26, 21, 0)
    update = buat_update(text="/tambah Tugas Lewat | 2026-12-26 20:59")
    asyncio.run(bot.tambah(update, buat_context()))
    assert "Deadline itu sudah lewat" in update.message.balasan[0]
    assert isi_tabel_tugas() == []


def test_tambah_simpan_dan_hitung_tahap_awal(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 26, 10, 0)

    # Sisa 5 hari -> tahap awal 0
    u1 = buat_update(chat_id=100, text="/tambah Makalah | 2026-12-31 10:00")
    asyncio.run(bot.tambah(u1, buat_context()))
    assert u1.message.balasan == ["Tersimpan ✅ Makalah (2026-12-31 10:00)"]

    # Sisa 5 jam -> tahap awal 2 (H-3 dan H-1 dilewati)
    u2 = buat_update(chat_id=100, text="/tambah Kuis | 2026-12-26 15:00")
    asyncio.run(bot.tambah(u2, buat_context()))
    assert u2.message.balasan == ["Tersimpan ✅ Kuis (2026-12-26 15:00)"]

    assert isi_tabel_tugas() == [
        (1, 100, "Makalah", "2026-12-31 10:00", 0),
        (2, 100, "Kuis", "2026-12-26 15:00", 2),
    ]


def test_daftar_kosong_dan_terurut_per_chat(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 26, 10, 0)

    u_kosong = buat_update(chat_id=100, text="/list")
    asyncio.run(bot.daftar(u_kosong, buat_context()))
    assert u_kosong.message.balasan == ["Belum ada tugas."]

    asyncio.run(
        bot.tambah(buat_update(chat_id=100, text="/tambah Kedua | 2026-12-30 12:00"), buat_context())
    )
    asyncio.run(
        bot.tambah(buat_update(chat_id=100, text="/tambah Pertama | 2026-12-28 08:00"), buat_context())
    )
    asyncio.run(
        bot.tambah(buat_update(chat_id=200, text="/tambah Milik Lain | 2026-12-27 09:00"), buat_context())
    )

    u_100 = buat_update(chat_id=100, text="/list")
    asyncio.run(bot.daftar(u_100, buat_context()))
    assert u_100.message.balasan == [
        "Daftar tugas:\n2. Pertama - 2026-12-28 08:00\n1. Kedua - 2026-12-30 12:00"
    ]

    u_200 = buat_update(chat_id=200, text="/list")
    asyncio.run(bot.daftar(u_200, buat_context()))
    assert u_200.message.balasan == ["Daftar tugas:\n3. Milik Lain - 2026-12-27 09:00"]


def test_hapus_validasi_isolasi_chat_dan_berhasil(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 26, 10, 0)
    asyncio.run(
        bot.tambah(buat_update(chat_id=100, text="/tambah Tugas A | 2026-12-28 10:00"), buat_context())
    )

    # Argumen kosong atau bukan angka
    for args in ([], ["abc"]):
        u = buat_update(chat_id=100, text="/hapus")
        asyncio.run(bot.hapus(u, buat_context(args=args)))
        assert u.message.balasan == ["Contoh: /hapus 1"]

    # Nomor tidak ada
    u_kosong = buat_update(chat_id=100, text="/hapus 999")
    asyncio.run(bot.hapus(u_kosong, buat_context(args=["999"])))
    assert u_kosong.message.balasan == ["Nomor tugas tidak ditemukan."]

    # Chat lain tidak bisa menghapus tugas milik chat 100
    u_lain = buat_update(chat_id=200, text="/hapus 1")
    asyncio.run(bot.hapus(u_lain, buat_context(args=["1"])))
    assert u_lain.message.balasan == ["Nomor tugas tidak ditemukan."]
    assert len(isi_tabel_tugas()) == 1

    # Pemilik berhasil menghapus tugasnya sendiri
    u_hapus = buat_update(chat_id=100, text="/hapus 1")
    asyncio.run(bot.hapus(u_hapus, buat_context(args=["1"])))
    assert u_hapus.message.balasan == ["Tugas dihapus 🗑️"]
    assert isi_tabel_tugas() == []


def test_abaikan_pesan_edit(db_uji):
    update_tanpa_pesan = buat_update(ada_pesan=False)
    for handler_fn in (bot.start, bot.tambah, bot.daftar, bot.hapus):
        asyncio.run(handler_fn(update_tanpa_pesan, buat_context()))
    assert isi_tabel_tugas() == []

    handler = CommandHandler("list", bot.daftar, filters=filters.UpdateType.MESSAGE)
    bot_dummy = SimpleNamespace(username="test_bot")

    def buat_pesan_tele(msg_id):
        msg = Message(
            message_id=msg_id,
            date=datetime.now(timezone.utc),
            chat=Chat(id=100, type="private"),
            text="/list",
            entities=(MessageEntity(type="bot_command", offset=0, length=5),),
        )
        msg.set_bot(bot_dummy)
        return msg

    assert handler.check_update(Update(update_id=1, message=buat_pesan_tele(1))) == ([], True)
    assert handler.check_update(Update(update_id=2, edited_message=buat_pesan_tele(2))) is False


# ---------- Kelompok 4: Pengingat otomatis ----------
def test_cek_pengingat_bertahap_tanpa_duplikat(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 20, 10, 0)
    asyncio.run(
        bot.tambah(buat_update(chat_id=100, text="/tambah Laporan | 2026-12-25 10:00"), buat_context())
    )

    # Sisa 4 hari -> belum masuk batas H-3
    atur_waktu(monkeypatch, 2026, 12, 21, 10, 0)
    ctx1 = buat_context()
    asyncio.run(bot.cek_pengingat(ctx1))
    assert ctx1.bot.terkirim == []
    assert isi_tabel_tugas()[0][4] == 0

    # Tepat 3 hari lagi -> kirim pengingat H-3 dan naik ke tahap 1
    atur_waktu(monkeypatch, 2026, 12, 22, 10, 0)
    ctx2 = buat_context()
    asyncio.run(bot.cek_pengingat(ctx2))
    assert ctx2.bot.terkirim == [(100, "⏰ 3 hari lagi: Laporan (2026-12-25 10:00)")]
    assert isi_tabel_tugas()[0][4] == 1

    # Dicek lagi di tahap yang sama -> tidak kirim ulang
    atur_waktu(monkeypatch, 2026, 12, 22, 10, 1)
    ctx3 = buat_context()
    asyncio.run(bot.cek_pengingat(ctx3))
    assert ctx3.bot.terkirim == []

    # Tepat saat deadline -> kirim pesan waktunya habis dan naik ke tahap 4
    atur_waktu(monkeypatch, 2026, 12, 25, 10, 0)
    ctx4 = buat_context()
    asyncio.run(bot.cek_pengingat(ctx4))
    assert ctx4.bot.terkirim == [(100, "🚨 Waktunya habis: Laporan (2026-12-25 10:00)")]
    assert isi_tabel_tugas()[0][4] == 4

    # Dicek lagi setelah deadline lewat -> tetap tidak kirim ulang
    atur_waktu(monkeypatch, 2026, 12, 25, 10, 5)
    ctx5 = buat_context()
    asyncio.run(bot.cek_pengingat(ctx5))
    assert ctx5.bot.terkirim == []


def test_cek_pengingat_telegram_error_tidak_naikkan_tahap(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 20, 10, 0)
    asyncio.run(
        bot.tambah(buat_update(chat_id=100, text="/tambah Laporan | 2026-12-25 10:00"), buat_context())
    )

    atur_waktu(monkeypatch, 2026, 12, 22, 10, 0)
    ctx = buat_context(error_kirim=TelegramError("jaringan putus"))
    asyncio.run(bot.cek_pengingat(ctx))
    assert isi_tabel_tugas()[0][4] == 0


def test_cek_pengingat_forbidden_tidak_crash_dan_naikkan_tahap(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 20, 10, 0)
    asyncio.run(
        bot.tambah(buat_update(chat_id=100, text="/tambah Laporan | 2026-12-25 10:00"), buat_context())
    )

    atur_waktu(monkeypatch, 2026, 12, 22, 10, 0)
    ctx = buat_context(error_kirim=Forbidden("Bot was blocked by the user"))
    asyncio.run(bot.cek_pengingat(ctx))
    assert isi_tabel_tugas()[0][4] == 1


# ---------- Kelompok 5: Tombol Selesai ----------
def test_cek_pengingat_sertakan_tombol_selesai(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 20, 10, 0)
    asyncio.run(
        bot.tambah(buat_update(chat_id=100, text="/tambah Laporan | 2026-12-25 10:00"), buat_context())
    )

    atur_waktu(monkeypatch, 2026, 12, 22, 10, 0)
    ctx = buat_context()
    asyncio.run(bot.cek_pengingat(ctx))

    assert len(ctx.bot.markup) == 1
    markup = ctx.bot.markup[0]
    assert isinstance(markup, InlineKeyboardMarkup)
    tombol = markup.inline_keyboard[0][0]
    assert tombol.text == "✅ Selesai"
    assert tombol.callback_data == "selesai:1"


def test_selesai_callback_hapus_tugas_dan_hentikan_pengingat(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 20, 10, 0)
    asyncio.run(
        bot.tambah(buat_update(chat_id=100, text="/tambah Laporan | 2026-12-25 10:00"), buat_context())
    )

    teks_pengingat = "⏰ 3 hari lagi: Laporan (2026-12-25 10:00)"
    u_cb = buat_update_callback(chat_id=100, data="selesai:1", teks_pesan=teks_pengingat)
    asyncio.run(bot.selesai_callback(u_cb, buat_context()))

    assert u_cb.callback_query.dijawab is True
    assert isi_tabel_tugas() == []
    assert u_cb.callback_query.teks_edit == [
        f"{teks_pengingat}\n\n✅ Ditandai selesai."
    ]

    # Saat deadline tiba, tugas sudah tidak ada sehingga tidak ada pengingat lagi
    atur_waktu(monkeypatch, 2026, 12, 25, 10, 0)
    ctx = buat_context()
    asyncio.run(bot.cek_pengingat(ctx))
    assert ctx.bot.terkirim == []


def test_selesai_callback_isolasi_chat_dan_sudah_dihapus(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 20, 10, 0)
    asyncio.run(
        bot.tambah(buat_update(chat_id=100, text="/tambah Laporan | 2026-12-25 10:00"), buat_context())
    )

    teks_pengingat = "⏰ 3 hari lagi: Laporan (2026-12-25 10:00)"

    # Chat lain tidak boleh menghapus tugas milik chat 100
    u_lain = buat_update_callback(chat_id=200, data="selesai:1", teks_pesan=teks_pengingat)
    asyncio.run(bot.selesai_callback(u_lain, buat_context()))
    assert u_lain.callback_query.dijawab is True
    assert len(isi_tabel_tugas()) == 1
    assert "sudah selesai atau dihapus sebelumnya" in u_lain.callback_query.teks_edit[0]

    # Tugas yang memang sudah dihapus / ID tidak ada
    u_tidak_ada = buat_update_callback(chat_id=100, data="selesai:999", teks_pesan=teks_pengingat)
    asyncio.run(bot.selesai_callback(u_tidak_ada, buat_context()))
    assert u_tidak_ada.callback_query.dijawab is True
    assert "sudah selesai atau dihapus sebelumnya" in u_tidak_ada.callback_query.teks_edit[0]


def test_selesai_callback_bad_request_dan_tanpa_query(db_uji, monkeypatch):
    u_kosong = buat_update_callback(ada_query=False)
    asyncio.run(bot.selesai_callback(u_kosong, buat_context()))

    atur_waktu(monkeypatch, 2026, 12, 20, 10, 0)
    asyncio.run(
        bot.tambah(buat_update(chat_id=100, text="/tambah Laporan | 2026-12-25 10:00"), buat_context())
    )

    u_bad = buat_update_callback(
        chat_id=100,
        data="selesai:1",
        teks_pesan="⏰ 3 hari lagi: Laporan",
        error_edit=BadRequest("Message is not modified"),
    )
    asyncio.run(bot.selesai_callback(u_bad, buat_context()))
    assert u_bad.callback_query.dijawab is True
    assert isi_tabel_tugas() == []


def test_callback_handler_pattern_selesai():
    handler = CallbackQueryHandler(bot.selesai_callback, pattern=r"^selesai:\d+$")
    pengguna = User(id=100, first_name="Mirza", is_bot=False)

    cb_cocok = CallbackQuery(id="1", from_user=pengguna, chat_instance="c1", data="selesai:12")
    cb_huruf = CallbackQuery(id="2", from_user=pengguna, chat_instance="c1", data="selesai:abc")
    cb_lain = CallbackQuery(id="3", from_user=pengguna, chat_instance="c1", data="hapus:1")

    assert handler.check_update(Update(update_id=1, callback_query=cb_cocok))
    assert handler.check_update(Update(update_id=2, callback_query=cb_huruf)) is False
    assert handler.check_update(Update(update_id=3, callback_query=cb_lain)) is False


# ---------- Kelompok 6: Dual Database & Mode Serverless ----------
def test_jalankan_postgres_konversi_placeholder_dan_cek_description(monkeypatch):
    tercatat = []

    class FakeCursor:
        def __init__(self):
            self.description = None
            self.rowcount = 0
            self._rows = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, data=()):
            tercatat.append((sql, data))
            if sql.strip().upper().startswith("SELECT"):
                self.description = [("id",), ("nama",)]
                self._rows = [(1, "Laporan")]
                self.rowcount = 1
            else:
                self.description = None
                self._rows = []
                self.rowcount = 1

        def fetchall(self):
            if self.description is None:
                raise AssertionError("fetchall dipanggil saat description None")
            return self._rows

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return FakeCursor()

    monkeypatch.setattr(bot, "DATABASE_URL", "postgresql://user:pass@host/db")
    monkeypatch.setattr(bot, "_hubungkan_postgres", lambda: FakeConn())

    hasil_insert, ubah = bot.jalankan(
        "INSERT INTO tugas (chat_id, nama) VALUES (?, ?)", (100, "Laporan")
    )
    assert hasil_insert == []
    assert ubah == 1
    assert tercatat[0] == (
        "INSERT INTO tugas (chat_id, nama) VALUES (%s, %s)",
        (100, "Laporan"),
    )

    hasil_select, jumlah = bot.jalankan(
        "SELECT id, nama FROM tugas WHERE chat_id = ?", (100,)
    )
    assert hasil_select == [(1, "Laporan")]
    assert jumlah == 1
    assert tercatat[1] == (
        "SELECT id, nama FROM tugas WHERE chat_id = %s",
        (100,),
    )


def test_siapkan_db_postgres_skema_bigint_dan_serial(monkeypatch):
    perintah_sql = []

    class FakeCursor:
        def __init__(self):
            self.description = None
            self.rowcount = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, data=()):
            perintah_sql.append(sql)

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return FakeCursor()

    monkeypatch.setattr(bot, "DATABASE_URL", "postgres://user:pass@host/db")
    monkeypatch.setattr(bot, "_hubungkan_postgres", lambda: FakeConn())

    bot.siapkan_db()

    assert len(perintah_sql) == 2
    assert "CREATE TABLE IF NOT EXISTS tugas" in perintah_sql[0]
    assert "id SERIAL PRIMARY KEY" in perintah_sql[0]
    assert "chat_id BIGINT NOT NULL" in perintah_sql[0]
    assert "ALTER TABLE tugas ADD COLUMN IF NOT EXISTS tahap" in perintah_sql[1]


def test_hapus_dan_selesai_id_di_luar_batas(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 26, 10, 0)
    asyncio.run(
        bot.tambah(
            buat_update(chat_id=100, text="/tambah Tugas A | 2026-12-28 10:00"),
            buat_context(),
        )
    )

    for arg in ("0", "-5", "99999999999999999999"):
        u = buat_update(chat_id=100, text=f"/hapus {arg}")
        asyncio.run(bot.hapus(u, buat_context(args=[arg])))
        assert u.message.balasan == ["Nomor tugas tidak ditemukan."]

    for data in ("selesai:0", "selesai:99999999999999999999"):
        u_cb = buat_update_callback(chat_id=100, data=data, teks_pesan="Pengingat")
        asyncio.run(bot.selesai_callback(u_cb, buat_context()))
        assert u_cb.callback_query.dijawab is True
        assert "sudah selesai atau dihapus sebelumnya" in u_cb.callback_query.teks_edit[0]

    assert len(isi_tabel_tugas()) == 1


def test_buat_aplikasi_mode_serverless_tanpa_job_queue():
    app = bot.buat_aplikasi("123:ABC", dengan_job_queue=False)
    assert app.job_queue is None
    assert len(app.handlers[0]) == 5


def test_jalankan_pengingat_sekali_tanpa_kandidat_tidak_hubungi_telegram(
    db_uji, monkeypatch
):
    atur_waktu(monkeypatch, 2026, 12, 20, 10, 0)
    asyncio.run(
        bot.tambah(
            buat_update(chat_id=100, text="/tambah Laporan | 2026-12-25 10:00"),
            buat_context(),
        )
    )

    def bot_dilarang(*args, **kwargs):
        raise AssertionError("Bot Telegram tidak seharusnya dihubungi saat tidak ada kandidat")

    monkeypatch.setattr(bot, "Bot", bot_dilarang)
    asyncio.run(bot.jalankan_pengingat_sekali("123:ABC"))


def test_jalankan_pengingat_sekali_tahan_telegram_error_saat_inisialisasi(
    db_uji, monkeypatch
):
    atur_waktu(monkeypatch, 2026, 12, 20, 10, 0)
    asyncio.run(
        bot.tambah(
            buat_update(chat_id=100, text="/tambah Laporan | 2026-12-25 10:00"),
            buat_context(),
        )
    )

    class BotTimeout:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            raise TimedOut("Timed out")

        async def __aexit__(self, *args):
            return False

    atur_waktu(monkeypatch, 2026, 12, 22, 10, 0)
    monkeypatch.setattr(bot, "Bot", BotTimeout)
    asyncio.run(bot.jalankan_pengingat_sekali("123:ABC"))
    assert isi_tabel_tugas()[0][4] == 0


def test_selesai_callback_tahan_bad_request_saat_answer(db_uji, monkeypatch):
    atur_waktu(monkeypatch, 2026, 12, 20, 10, 0)
    asyncio.run(
        bot.tambah(
            buat_update(chat_id=100, text="/tambah Laporan | 2026-12-25 10:00"),
            buat_context(),
        )
    )

    u_cb = buat_update_callback(
        chat_id=100,
        data="selesai:1",
        teks_pesan="⏰ 3 hari lagi: Laporan",
        error_answer=BadRequest("Query is too old and response timeout expired or query id is invalid"),
    )
    asyncio.run(bot.selesai_callback(u_cb, buat_context()))
    assert isi_tabel_tugas() == []
    assert u_cb.callback_query.teks_edit == [
        "⏰ 3 hari lagi: Laporan\n\n✅ Ditandai selesai."
    ]
