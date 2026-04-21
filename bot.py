import telebot
import sqlite3
import os
import re
import io
import csv
from datetime import datetime, timedelta
from threading import Thread
from http.server import HTTPServer, BaseHTTPRequestHandler

# ══════════════════════════════════════════════════════
#  MINI WEB SERVER (biar Render ga sleep)
# ══════════════════════════════════════════════════════
class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")
    def log_message(self, format, *args):
        pass

def start_server():
    port = int(os.getenv("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()

Thread(target=start_server, daemon=True).start()

# ══════════════════════════════════════════════════════
#  CONFIG
# ══════════════════════════════════════════════════════
TOKEN = os.getenv("BOT_TOKEN", "")
bot = telebot.TeleBot(TOKEN)

KATEGORI = {
    "makanan": [
        "kopi", "makan", "nasi", "bakso", "mie", "sate",
        "gorengan", "indomie", "warteg", "starbucks",
        "chatime", "boba", "ayam", "soto", "pecel",
        "rendang", "gado", "martabak", "pizza", "burger"
    ],
    "transport": [
        "grab", "gojek", "ojol", "bensin", "parkir",
        "tol", "bus", "kereta", "mrt", "lrt", "angkot",
        "ojek", "taxi", "taksi", "bbm"
    ],
    "tagihan": [
        "listrik", "pln", "wifi", "internet", "pulsa",
        "token", "pdam", "air", "netflix", "spotify",
        "indihome", "telkomsel", "xl", "tri"
    ],
    "belanja": [
        "shopee", "tokped", "tokopedia", "lazada",
        "baju", "sepatu", "elektronik", "toko", "mall"
    ],
    "kesehatan": [
        "obat", "dokter", "apotek", "rumah sakit",
        "rs", "vitamin", "supplement"
    ],
    "hiburan": [
        "bioskop", "nonton", "game", "konser",
        "karaoke", "bar", "wisata", "liburan", "hotel"
    ],
}

EMOJI = {
    "makanan": "🍜", "transport": "🏍️", "tagihan": "🧾",
    "belanja": "🛒", "kesehatan": "💊", "hiburan": "🎬",
    "lainnya": "📦"
}


# ══════════════════════════════════════════════════════
#  DATABASE
# ══════════════════════════════════════════════════════
def db(user_id):
    os.makedirs("data", exist_ok=True)
    conn = sqlite3.connect(f"data/{user_id}.db")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pengeluaran (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            jumlah REAL,
            keterangan TEXT,
            kategori TEXT,
            waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS anggaran (
            jumlah REAL
        )
    """)
    conn.commit()
    return conn


# ══════════════════════════════════════════════════════
#  PARSER
# ══════════════════════════════════════════════════════
def parse(text):
    text = text.strip().lower()

    text_clean = re.sub(
        r'(\d+)[.,]?(\d*)\s*(rb|ribu)',
        lambda m: str(
            int(m.group(1)) * 1000 +
            int(m.group(2) or 0) * (100 if len(m.group(2) or "") == 1 else 10 if len(m.group(2) or "") == 2 else 1)
        ),
        text
    )
    text_clean = re.sub(
        r'(\d+)\s*k\b',
        lambda m: str(int(m.group(1)) * 1000),
        text_clean
    )
    text_clean = re.sub(
        r'(\d+)[.,]?(\d*)\s*(jt|juta)',
        lambda m: str(
            int(m.group(1)) * 1000000 +
            int(m.group(2) or 0) * (100000 if len(m.group(2) or "") == 1 else 10000)
        ),
        text_clean
    )

    patterns = [
        r'^(.+?)\s+([\d]+)\s*$',
        r'^([\d]+)\s+(.+)$',
    ]

    for i, p in enumerate(patterns):
        m = re.match(p, text_clean.strip())
        if m:
            if i == 0:
                ket = m.group(1).strip()
                jumlah = float(m.group(2))
            else:
                jumlah = float(m.group(1))
                ket = m.group(2).strip()

            if jumlah <= 0:
                return None

            kategori = "lainnya"
            for kat, keywords in KATEGORI.items():
                if any(k in ket for k in keywords):
                    kategori = kat
                    break

            return {
                "jumlah": jumlah,
                "keterangan": ket.title(),
                "kategori": kategori,
            }
    return None


def format_rp(n):
    return f"Rp{n:,.0f}".replace(",", ".")


# ══════════════════════════════════════════════════════
#  COMMAND HANDLERS
# ══════════════════════════════════════════════════════

@bot.message_handler(commands=["start", "help"])
def cmd_start(msg):
    db(msg.from_user.id)
    bot.reply_to(msg,
        f"👋 Halo {msg.from_user.first_name}!\n"
        f"Aku *Bot Pencatat Pengeluaran* kamu.\n\n"
        f"💸 *Catat pengeluaran — ketik langsung:*\n"
        f"   → `Kopi 15rb`\n"
        f"   → `25000 makan siang`\n"
        f"   → `Grab 12k`\n"
        f"   → `Bensin 50000`\n"
        f"   → `Sewa 1.5jt`\n\n"
        f"📊 *Perintah lainnya:*\n"
        f"/ringkasan — Ringkasan bulanan\n"
        f"/hari — Pengeluaran hari ini\n"
        f"/minggu — Ringkasan mingguan\n"
        f"/anggaran `<jumlah>` — Atur anggaran\n"
        f"/ekspor — Download CSV\n"
        f"/hapus\\_terakhir — Hapus data terakhir\n"
        f"/kategori — Lihat kategori\n",
        parse_mode="Markdown"
    )


@bot.message_handler(commands=["kategori"])
def cmd_kategori(msg):
    text = "📂 *Daftar Kategori Otomatis:*\n\n"
    for kat, keys in KATEGORI.items():
        e = EMOJI.get(kat, "📦")
        text += f"{e} *{kat.title()}*\n   _{', '.join(keys[:6])}_\n\n"
    text += "📦 *Lainnya* — Yang tidak terdeteksi otomatis"
    bot.reply_to(msg, text, parse_mode="Markdown")


@bot.message_handler(commands=["ringkasan"])
def cmd_ringkasan(msg):
    kirim_ringkasan(msg, "month", "📊 Ringkasan Bulan Ini")


@bot.message_handler(commands=["hari"])
def cmd_hari(msg):
    kirim_ringkasan(msg, "day", "📊 Pengeluaran Hari Ini")


@bot.message_handler(commands=["minggu"])
def cmd_minggu(msg):
    kirim_ringkasan(msg, "week", "📊 Ringkasan Minggu Ini")


def kirim_ringkasan(msg, period, judul):
    conn = db(msg.from_user.id)
    now = datetime.now()

    if period == "day":
        start = now.strftime("%Y-%m-%d 00:00:00")
    elif period == "week":
        start = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d 00:00:00")
    else:
        start = now.strftime("%Y-%m-01 00:00:00")

    rows = conn.execute(
        """SELECT kategori, SUM(jumlah) as total
           FROM pengeluaran
           WHERE waktu >= ?
           GROUP BY kategori
           ORDER BY total DESC""",
        (start,)
    ).fetchall()

    if not rows:
        conn.close()
        bot.reply_to(msg, f"{judul}\n\n🎉 Belum ada pengeluaran!")
        return

    grand = sum(r[1] for r in rows)
    text = f"*{judul}*\n{'─' * 24}\n\n"

    for kat, total in rows:
        e = EMOJI.get(kat, "📦")
        pct = total / grand * 100
        bar = "█" * max(1, int(pct / 10))
        text += f"{e} {kat.title():12s} {format_rp(total):>12s} ({pct:.0f}%)\n   {bar}\n"

    text += f"\n{'─' * 24}\n💰 *Total: {format_rp(grand)}*"

    if period == "month":
        row = conn.execute("SELECT jumlah FROM anggaran LIMIT 1").fetchone()
        if row:
            sisa = row[0] - grand
            pct = grand / row[0] * 100
            text += f"\n\n📋 *Anggaran: {format_rp(row[0])}*\n"
            if sisa > 0:
                text += f"✅ Sisa: {format_rp(sisa)} ({pct:.0f}% terpakai)"
            else:
                text += f"🚨 *OVER {format_rp(abs(sisa))}!* ({pct:.0f}% terpakai)"

    conn.close()
    bot.reply_to(msg, text, parse_mode="Markdown")


@bot.message_handler(commands=["anggaran"])
def cmd_anggaran(msg):
    args = msg.text.split()
    conn = db(msg.from_user.id)

    if len(args) < 2:
        row = conn.execute("SELECT jumlah FROM anggaran LIMIT 1").fetchone()
        conn.close()
        if row:
            bot.reply_to(msg,
                f"📋 Anggaran saat ini: *{format_rp(row[0])}*\n\n"
                f"Ubah dengan: `/anggaran 1000000`\n"
                f"Atau: `/anggaran 1jt`",
                parse_mode="Markdown"
            )
        else:
            bot.reply_to(msg,
                "📋 Belum ada anggaran.\n\n"
                "Contoh:\n"
                "→ `/anggaran 1000000`\n"
                "→ `/anggaran 1jt`\n"
                "→ `/anggaran 500rb`",
                parse_mode="Markdown"
            )
        return

    try:
        raw = args[1].lower().replace(".", "").replace(",", "")
        raw = re.sub(r'(\d+)(rb|ribu)', lambda m: str(int(m.group(1)) * 1000), raw)
        raw = re.sub(r'(\d+)(jt|juta)', lambda m: str(int(m.group(1)) * 1000000), raw)
        raw = re.sub(r'(\d+)k', lambda m: str(int(m.group(1)) * 1000), raw)
        jumlah = float(raw)

        if jumlah <= 0:
            raise ValueError

        conn.execute("DELETE FROM anggaran")
        conn.execute("INSERT INTO anggaran (jumlah) VALUES (?)", (jumlah,))
        conn.commit()
        conn.close()

        bot.reply_to(msg,
            f"✅ Anggaran bulanan ditetapkan:\n"
            f"💰 *{format_rp(jumlah)}*",
            parse_mode="Markdown"
        )
    except (ValueError, IndexError):
        conn.close()
        bot.reply_to(msg,
            "❌ Format salah!\n\n"
            "Contoh:\n"
            "→ `/anggaran 1000000`\n"
            "→ `/anggaran 1jt`\n"
            "→ `/anggaran 500rb`",
            parse_mode="Markdown"
        )


@bot.message_handler(commands=["ekspor"])
def cmd_ekspor(msg):
    conn = db(msg.from_user.id)
    now = datetime.now()
    start = now.strftime("%Y-%m-01 00:00:00")

    rows = conn.execute(
        """SELECT waktu, keterangan, kategori, jumlah
           FROM pengeluaran
           WHERE waktu >= ?
           ORDER BY waktu DESC""",
        (start,)
    ).fetchall()
    conn.close()

    if not rows:
        bot.reply_to(msg, "📭 Tidak ada data pengeluaran bulan ini.")
        return

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Tanggal", "Keterangan", "Kategori", "Jumlah"])
    total = 0
    for r in rows:
        writer.writerow([r[0], r[1], r[2], r[3]])
        total += r[3]
    writer.writerow([])
    writer.writerow(["", "", "TOTAL", total])

    f = io.BytesIO(output.getvalue().encode("utf-8"))
    f.name = f"pengeluaran_{now.strftime('%B_%Y')}.csv"

    bot.send_document(
        msg.chat.id, f,
        caption=f"📎 Pengeluaran {now.strftime('%B %Y')}\n💰 Total: {format_rp(total)}"
    )


@bot.message_handler(commands=["hapus_terakhir"])
def cmd_hapus(msg):
    conn = db(msg.from_user.id)
    row = conn.execute(
        "SELECT id, keterangan, jumlah, kategori FROM pengeluaran ORDER BY id DESC LIMIT 1"
    ).fetchone()

    if not row:
        conn.close()
        bot.reply_to(msg, "📭 Tidak ada data untuk dihapus.")
        return

    conn.execute("DELETE FROM pengeluaran WHERE id = ?", (row[0],))
    conn.commit()
    conn.close()

    e = EMOJI.get(row[3], "📦")
    bot.reply_to(msg,
        f"🗑️ *Berhasil dihapus:*\n\n"
        f"💸 {row[1]} — {format_rp(row[2])}\n"
        f"📂 {e} {row[3].title()}",
        parse_mode="Markdown"
    )


# ══════════════════════════════════════════════════════
#  TEXT HANDLER
# ══════════════════════════════════════════════════════
@bot.message_handler(func=lambda m: True)
def handle_text(msg):
    uid = msg.from_user.id
    result = parse(msg.text)

    if not result:
        bot.reply_to(msg,
            "🤔 Hmm, aku ga ngerti.\n\n"
            "Coba format seperti ini:\n"
            "→ `Kopi 15rb`\n"
            "→ `25000 makan siang`\n"
            "→ `Grab 12k`\n"
            "→ `1.5jt sewa kos`\n\n"
            "Ketik /help untuk bantuan.",
            parse_mode="Markdown"
        )
        return

    conn = db(uid)
    conn.execute(
        "INSERT INTO pengeluaran (jumlah, keterangan, kategori) VALUES (?, ?, ?)",
        (result["jumlah"], result["keterangan"], result["kategori"])
    )
    conn.commit()

    e = EMOJI.get(result["kategori"], "📦")

    warn = ""
    row = conn.execute("SELECT jumlah FROM anggaran LIMIT 1").fetchone()
    if row:
        now = datetime.now()
        start = now.strftime("%Y-%m-01 00:00:00")
        total = conn.execute(
            "SELECT SUM(jumlah) FROM pengeluaran WHERE waktu >= ?",
            (start,)
        ).fetchone()[0] or 0
        pct = total / row[0] * 100
        if pct >= 100:
            sisa = total - row[0]
            warn = (
                f"\n\n🚨 *ANGGARAN HABIS!*\n"
                f"Lebih {format_rp(sisa)} dari {format_rp(row[0])} ({pct:.0f}%)"
            )
        elif pct >= 80:
            warn = (
                f"\n\n⚠️ *Peringatan Anggaran!*\n"
                f"{format_rp(total)} / {format_rp(row[0])} ({pct:.0f}% terpakai)"
            )

    conn.close()

    bot.reply_to(msg,
        f"✅ *Tercatat!*\n\n"
        f"💸 {result['keterangan']} — *{format_rp(result['jumlah'])}*\n"
        f"📂 {e} {result['kategori'].title()}"
        f"{warn}",
        parse_mode="Markdown"
    )


# ══════════════════════════════════════════════════════
#  JALANKAN BOT
# ══════════════════════════════════════════════════════
if __name__ == "__main__":
    print("🤖 Bot Pencatat Pengeluaran berjalan...")
    print("   Tekan Ctrl+C untuk berhenti.")
    bot.infinity_polling()