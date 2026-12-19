import os
import sqlite3
import hashlib
import hmac
import json
import time
import random
import asyncio
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, InlineKeyboardMarkup, InlineKeyboardButton,
    WebAppInfo, LabeledPrice, PreCheckoutQuery
)

TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://YOUR-DOMAIN/webapp")
DB_PATH = os.getenv("DB_PATH", "edge_gift_v2.db")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

COINS_PER_STAR = int(os.getenv("COINS_PER_STAR", "10"))
DEPOSIT_FEE = int(os.getenv("DEPOSIT_FEE", "10"))
SELL_FEE = int(os.getenv("SELL_FEE", "10"))
PACKS = [25, 50, 100, 250, 500]

START_COINS = 500
START_CRYSTALS = 20
XP_PER_LEVEL = 100

os.makedirs("webapp", exist_ok=True)

bot = Bot(TOKEN) if TOKEN else None
dp = Dispatcher()


@asynccontextmanager
async def lifespan(app):
    task = None
    if bot:
        task = asyncio.create_task(dp.start_polling(bot))
    yield
    if task:
        task.cancel()


app = FastAPI(title="EDGE GIFT", lifespan=lifespan)
app.mount("/webapp", StaticFiles(directory="webapp", html=True),
          name="webapp")

CASES = {
    "daily": {
        "title": "QISHKI BEPUL KEYS", "tab": "gifts",
        "cost": 0, "emoji": "☃️",
        "rewards": [
            {"name": "Snow Spark", "e": "❄️", "rarity": "Oddiy",
             "weight": 65, "value": 10},
            {"name": "Ice Crystal", "e": "🧊", "rarity": "Noyob",
             "weight": 25, "value": 40},
            {"name": "Winter Badge", "e": "⛄", "rarity": "Afsonaviy",
             "weight": 10, "value": 150},
        ],
    },
    "starter": {
        "title": "MUZ KEYS", "tab": "gifts",
        "cost": 100, "emoji": "🎁",
        "rewards": [
            {"name": "Snowflake", "e": "❄️", "rarity": "Oddiy",
             "weight": 65, "value": 30},
            {"name": "Aurora Gem", "e": "💠", "rarity": "Noyob",
             "weight": 28, "value": 120},
            {"name": "Frost Crown", "e": "👑", "rarity": "Afsonaviy",
             "weight": 7, "value": 400},
        ],
    },
    "cs_weapon": {
        "title": "FROST WEAPON CASE", "tab": "cs",
        "cost": 150, "emoji": "📦",
        "rewards": [
            {"name": "P250 | Sand Dune", "e": "🔫", "rarity": "Oddiy",
             "weight": 50, "value": 25},
            {"name": "MP9 | Hot Rod", "e": "🔫", "rarity": "Oddiy",
             "weight": 28, "value": 40},
            {"name": "AK-47 | Redline", "e": "🔫", "rarity": "Noyob",
             "weight": 14, "value": 180},
            {"name": "AWP | Asiimov", "e": "🎯", "rarity": "Epik",
             "weight": 6, "value": 500},
            {"name": "Karambit | Fade", "e": "🔪",
             "rarity": "Afsonaviy", "weight": 2, "value": 2500},
        ],
    },
}


def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with connect() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT NOT NULL DEFAULT 'Player',
            coins INTEGER NOT NULL DEFAULT 500,
            crystals INTEGER NOT NULL DEFAULT 20,
            xp INTEGER NOT NULL DEFAULT 0,
            last_daily INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL
        )""")
        con.execute("""
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            emoji TEXT NOT NULL,
            rarity TEXT NOT NULL,
            value INTEGER NOT NULL,
            created_at INTEGER NOT NULL
        )""")
        con.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            case_id TEXT NOT NULL,
            item_name TEXT NOT NULL,
            emoji TEXT NOT NULL,
            rarity TEXT NOT NULL,
            value INTEGER NOT NULL,
            created_at INTEGER NOT NULL
        )""")
        con.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            charge_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            stars INTEGER NOT NULL,
            coins INTEGER NOT NULL,
            created_at INTEGER NOT NULL
        )""")
        con.execute("""
        CREATE TABLE IF NOT EXISTS house (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            coins INTEGER NOT NULL,
            created_at INTEGER NOT NULL
        )""")


init_db()


def verify_init_data(init_data):
    if not TOKEN:
        raise HTTPException(503, "Bot token sozlanmagan.")

    data = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = data.pop("hash", None)

    if not received_hash:
        raise HTTPException(401, "Telegram ma'lumotlari topilmadi.")

    check_string = "\n".join(
        f"{k}={v}" for k, v in sorted(data.items())
    )
    secret_key = hmac.new(
        b"WebAppData", TOKEN.encode(), hashlib.sha256
    ).digest()
    calculated = hmac.new(
        secret_key, check_string.encode(), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(calculated, received_hash):
        raise HTTPException(401, "Telegram tasdig'i noto'g'ri.")

    if int(time.time()) - int(data.get("auth_date", "0")) > 86400:
        raise HTTPException(401, "Sessiya muddati tugagan.")

    user = json.loads(data.get("user", "{}"))
    if not user.get("id"):
        raise HTTPException(401, "Foydalanuvchi aniqlanmadi.")
    return user


def get_user(init_data):
    tg = verify_init_data(init_data)
    uid = int(tg["id"])
    username = tg.get("username") or tg.get("first_name") or "Player"

    with connect() as con:
        con.execute(
            """INSERT OR IGNORE INTO users
            (user_id, username, coins, crystals, created_at)
            VALUES (?, ?, ?, ?, ?)""",
            (uid, username, START_COINS, START_CRYSTALS,
             int(time.time()))
        )
        con.execute("UPDATE users SET username=? WHERE user_id=?",
                    (username, uid))
        user = con.execute("SELECT * FROM users WHERE user_id=?",
                           (uid,)).fetchone()
    return tg, user


class InitRequest(BaseModel):
    init_data: str


class OpenRequest(BaseModel):
    init_data: str
    case_id: str


class SellRequest(BaseModel):
    init_data: str
    item_id: int


class InvoiceRequest(BaseModel):
    init_data: str
    stars: int


def payout_of(value):
    return value * (100 - SELL_FEE) // 100


def coins_for(stars):
    return stars * COINS_PER_STAR * (100 - DEPOSIT_FEE) // 100


def case_info(key, c):
    total = sum(r["weight"] for r in c["rewards"])
    return {
        "id": key,
        "title": c["title"],
        "tab": c["tab"],
        "cost": c["cost"],
        "emoji": c["emoji"],
        "items": [
            {"name": r["name"], "e": r["e"], "rarity": r["rarity"],
             "chance": round(r["weight"] * 100 / total, 1)}
            for r in c["rewards"]
        ],
    }


def level_info(xp):
    return {"level": xp // XP_PER_LEVEL + 1,
            "xp_in_level": xp % XP_PER_LEVEL,
            "xp_need": XP_PER_LEVEL}


@app.get("/")
def home():
    return FileResponse("webapp/index.html")


@app.get("/api/feed")
def feed():
    with connect() as con:
        rows = con.execute(
            """SELECT u.username, h.item_name, h.emoji,
            h.rarity, h.created_at
            FROM history h JOIN users u ON u.user_id=h.user_id
            WHERE h.value>=120
            ORDER BY h.id DESC LIMIT 15"""
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/me")
def me(payload: InitRequest):
    tg, user = get_user(payload.init_data)
    now = int(time.time())

    with connect() as con:
        rows = con.execute(
            """SELECT id, item_name, emoji, rarity, value
            FROM inventory WHERE user_id=?
            ORDER BY id DESC LIMIT 60""",
            (int(tg["id"]),)
        ).fetchall()

    inv = []
    for r in rows:
        d = dict(r)
        d["payout"] = payout_of(d["value"])
        inv.append(d)

    return {
        "username": user["username"],
        "coins": user["coins"],
        "crystals": user["crystals"],
        **level_info(user["xp"]),
        "daily_left": max(0, user["last_daily"] + 86400 - now),
        "sell_fee": SELL_FEE,
        "packs": [{"stars": s, "coins": coins_for(s)} for s in PACKS],
        "inventory": inv,
        "cases": [case_info(k, v) for k, v in CASES.items()],
    }


@app.post("/api/open")
def open_case(payload: OpenRequest):
    tg, user = get_user(payload.init_data)
    case = CASES.get(payload.case_id)
    if not case:
        raise HTTPException(404, "Keys topilmadi.")

    uid = int(tg["id"])
    now = int(time.time())
    rewards = case["rewards"]
    reward = random.choices(
        rewards, weights=[r["weight"] for r in rewards], k=1
    )[0]

    with connect() as con:
        if case["cost"] == 0:
            cur = con.execute(
                """UPDATE users SET last_daily=?
                WHERE user_id=? AND last_daily<=?""",
                (now, uid, now - 86400)
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    400, "Bepul keys 24 soatda bir marta ochiladi.")
            xp_gain = 5
        else:
            cur = con.execute(
                """UPDATE users SET coins=coins-?
                WHERE user_id=? AND coins>=?""",
                (case["cost"], uid, case["cost"])
            )
            if cur.rowcount == 0:
                raise HTTPException(400, "Tanga yetarli emas.")
            xp_gain = 10

        con.execute("UPDATE users SET xp=xp+? WHERE user_id=?",
                    (xp_gain, uid))
        con.execute(
            """INSERT INTO inventory
            (user_id, item_name, emoji, rarity, value, created_at)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (uid, reward["name"], reward["e"], reward["rarity"],
             reward["value"], now)
        )
        con.execute(
            """INSERT INTO history
            (user_id, case_id, item_name, emoji, rarity, value,
            created_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (uid, payload.case_id, reward["name"], reward["e"],
             reward["rarity"], reward["value"], now)
        )

    return {"reward": {"name": reward["name"], "e": reward["e"],
                       "rarity": reward["rarity"],
                       "value": reward["value"]}}


@app.post("/api/sell")
def sell(payload: SellRequest):
    tg, user = get_user(payload.init_data)
    uid = int(tg["id"])

    with connect() as con:
        row = con.execute(
            "SELECT value FROM inventory WHERE id=? AND user_id=?",
            (payload.item_id, uid)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Buyum topilmadi.")

        cur = con.execute(
            "DELETE FROM inventory WHERE id=? AND user_id=?",
            (payload.item_id, uid)
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Buyum allaqachon sotilgan.")

        pay = payout_of(row["value"])
        con.execute("UPDATE users SET coins=coins+? WHERE user_id=?",
                    (pay, uid))
        con.execute(
            "INSERT INTO house (kind, coins, created_at) "
            "VALUES ('sell_fee', ?, ?)",
            (row["value"] - pay, int(time.time()))
        )

    return {"sold": pay}


@app.post("/api/invoice")
async def invoice(payload: InvoiceRequest):
    tg = verify_init_data(payload.init_data)
    if not bot:
        raise HTTPException(503, "Bot sozlanmagan.")
    if payload.stars not in PACKS:
        raise HTTPException(400, "Noto'g'ri paket.")

    coins = coins_for(payload.stars)
    link = await bot.create_invoice_link(
        title="EDGE GIFT tangalari",
        description=f"{coins} tanga",
        payload=f"dep:{tg['id']}:{payload.stars}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{coins} tanga",
                             amount=payload.stars)],
    )
    return {"link": link}


def credit_deposit(uid, stars, charge_id):
    coins = coins_for(stars)
    fee = stars * COINS_PER_STAR - coins
    now = int(time.time())

    with connect() as con:
        try:
            con.execute(
                """INSERT INTO payments
                (charge_id, user_id, stars, coins, created_at)
                VALUES (?, ?, ?, ?, ?)""",
                (charge_id, uid, stars, coins, now)
            )
        except sqlite3.IntegrityError:
            return 0

        con.execute(
            """INSERT OR IGNORE INTO users
            (user_id, username, coins, crystals, created_at)
            VALUES (?, 'Player', ?, ?, ?)""",
            (uid, START_COINS, START_CRYSTALS, now)
        )
        con.execute("UPDATE users SET coins=coins+? WHERE user_id=?",
                    (coins, uid))
        con.execute(
            "INSERT INTO house (kind, coins, created_at) "
            "VALUES ('deposit_fee', ?, ?)",
            (fee, now)
        )
    return coins


@dp.message(CommandStart())
async def start(message: Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="❄️ Ilovani ochish",
            web_app=WebAppInfo(url=WEBAPP_URL)
        )
    ]])
    await message.answer(
        "❄️ EDGE GIFT ga xush kelibsiz!\n\n"
        "Qishki keyslarni oching, skinlarni yig'ing.",
        reply_markup=keyboard
    )


@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    ok = q.currency == "XTR" and q.invoice_payload.startswith("dep:")
    await q.answer(ok=ok, error_message=None if ok
                   else "To'lovda xatolik.")


@dp.message(F.successful_payment)
async def paid(message: Message):
    sp = message.successful_payment
    if sp.currency != "XTR":
        return
    coins = credit_deposit(
        message.from_user.id,
        sp.total_amount,
        sp.telegram_payment_charge_id
    )
    if coins:
        await message.answer(f"✅ To'lov qabul qilindi: +{coins} 🪙")


@dp.message(Command("paysupport"))
async def paysupport(message: Message):
    await message.answer(
        "To'lov bo'yicha savol bo'lsa, shu yerga yozing: "
        "@SIZNING_USERNAME"
    )


@dp.message(Command("stats"))
async def stats(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    with connect() as con:
        pay = con.execute(
            """SELECT COUNT(*) n, COALESCE(SUM(stars),0) s
            FROM payments"""
        ).fetchone()
        dep = con.execute(
            """SELECT COALESCE(SUM(coins),0) c FROM house
            WHERE kind='deposit_fee'"""
        ).fetchone()
        sel = con.execute(
            """SELECT COALESCE(SUM(coins),0) c FROM house
            WHERE kind='sell_fee'"""
        ).fetchone()
        users = con.execute(
            "SELECT COUNT(*) n FROM users"
        ).fetchone()

    await message.answer(
        f"👥 Foydalanuvchilar: {users['n']}\n"
        f"⭐ Depozitlar: {pay['n']} ta, {pay['s']} Stars\n"
        f"🪙 Depozit ulushi: {dep['c']} tanga\n"
        f"🪙 Sotish komissiyasi: {sel['c']} tanga"
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0",
                port=int(os.getenv("PORT", "8000")))
