import asyncio
import hashlib
import hmac
import json
import logging
import os
import sqlite3
import time
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import BaseFilter, Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

# ---------------------------------------------------------------- SOZLAMALAR
BOT_TOKEN = "9001928393:AAEtj7Cv6TdX2U4-Za2iOjFlBXyx2CqkZM8"
ADMINS = {123456789, 987654321}  # siz va sherigingizning TG ID si
WEBAPP_URL = "https://edward-selected-rocky-ids.trycloudflare.com" # mini app manzili (https bo'lishi shart)
# https://sizning-domen.uz
PORT = int(os.getenv("PORT", "8080"))
PAY_CARD = os.getenv("PAY_CARD", "8600 0000 0000 0000")   # to'lov kartasi
BASE_DIR = Path(__file__).parent

logging.basicConfig(level=logging.INFO)

# ---------------------------------------------------------------- BAZA
db = sqlite3.connect(BASE_DIR / "shop.db", check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript(
    """
CREATE TABLE IF NOT EXISTS users(
    tg_id INTEGER PRIMARY KEY, name TEXT, username TEXT,
    balance INTEGER DEFAULT 0, ref_by INTEGER, joined INTEGER);
CREATE TABLE IF NOT EXISTS products(
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, price INTEGER,
    category TEXT DEFAULT 'Boshqa', stock INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS orders(
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, product_id INTEGER,
    name TEXT, price INTEGER, created INTEGER);
CREATE TABLE IF NOT EXISTS topups(
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER,
    admin_id INTEGER, created INTEGER);
"""
)
db.commit()


def get_user(tg_id):
    return db.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()


def ensure_user(u, ref_by=None):
    if get_user(u.id):
        return False
    if ref_by == u.id or not get_user(ref_by or 0):
        ref_by = None
    db.execute(
        "INSERT INTO users(tg_id,name,username,ref_by,joined) VALUES(?,?,?,?,?)",
        (u.id, u.full_name, u.username, ref_by, int(time.time())),
    )
    db.commit()
    return True


# ---------------------------------------------------------------- TUGMALAR
B_BUY = "🛒 Xarid qilish"
B_TOPUP = "💳 Balans to'ldirish"
B_ID = "🆔 TG ID"
B_RULES = "📜 Xarid qoidasi"
B_ADMIN = "👨‍💻 Adminga murojaat"
B_REF = "👥 Referal"


def main_kb():
    rows = [
        [KeyboardButton(text=B_BUY, web_app=WebAppInfo(url=WEBAPP_URL))],
        [KeyboardButton(text=B_TOPUP), KeyboardButton(text=B_ID)],
        [KeyboardButton(text=B_RULES), KeyboardButton(text=B_ADMIN)],
        [KeyboardButton(text=B_REF)],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, input_field_placeholder="Xabar")


# ---------------------------------------------------------------- FILTR
class IsAdmin(BaseFilter):
    async def __call__(self, event) -> bool:
        return event.from_user is not None and event.from_user.id in ADMINS


# ---------------------------------------------------------------- HOLATLAR
class Contact(StatesGroup):
    text = State()


class TopUp(StatesGroup):
    tg_id = State()
    amount = State()


class AddProduct(StatesGroup):
    data = State()


# ================================================================ ADMIN ROUTER
admin = Router()
admin.message.filter(IsAdmin())
admin.callback_query.filter(IsAdmin())


def admin_kb():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💳 Balans to'ldirish", callback_data="a:topup")],
            [InlineKeyboardButton(text="📦 Mahsulot qo'shish", callback_data="a:addp")],
            [InlineKeyboardButton(text="📊 Statistika", callback_data="a:stats")],
        ]
    )


@admin.message(Command("admin"))
async def admin_panel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🔐 Admin panel", reply_markup=admin_kb())


@admin.callback_query(F.data == "a:topup")
async def a_topup(c: CallbackQuery, state: FSMContext):
    await state.set_state(TopUp.tg_id)
    await c.message.answer("Foydalanuvchi TG ID sini yuboring:")
    await c.answer()


@admin.message(TopUp.tg_id)
async def a_topup_id(m: Message, state: FSMContext):
    if not (m.text or "").strip().isdigit():
        return await m.answer("Faqat raqam yuboring.")
    uid = int(m.text.strip())
    u = get_user(uid)
    if not u:
        return await m.answer("Bunday foydalanuvchi bazada yo'q. Qayta yuboring:")
    await state.update_data(uid=uid)
    await state.set_state(TopUp.amount)
    await m.answer(f"👤 {u['name']} | Balans: {u['balance']:,} so'm\nQancha qo'shamiz? (so'm)")


@admin.message(TopUp.amount)
async def a_topup_amount(m: Message, state: FSMContext, bot: Bot):
    try:
        amount = int((m.text or "").replace(" ", ""))
    except ValueError:
        return await m.answer("Faqat raqam yuboring.")
    uid = (await state.get_data())["uid"]
    db.execute("UPDATE users SET balance=balance+? WHERE tg_id=?", (amount, uid))
    db.execute(
        "INSERT INTO topups(user_id,amount,admin_id,created) VALUES(?,?,?,?)",
        (uid, amount, m.from_user.id, int(time.time())),
    )
    db.commit()
    await state.clear()
    bal = get_user(uid)["balance"]
    await m.answer(f"✅ {uid} balansiga {amount:,} so'm qo'shildi. Yangi balans: {bal:,} so'm")
    try:
        await bot.send_message(uid, f"✅ Balansingiz {amount:,} so'mga to'ldirildi.\nJami: {bal:,} so'm")
    except Exception:
        pass


@admin.callback_query(F.data == "a:addp")
async def a_addp(c: CallbackQuery, state: FSMContext):
    await state.set_state(AddProduct.data)
    await c.message.answer(
        "Mahsulotni shu formatda yuboring:\n<code>nomi | narxi | kategoriya | soni</code>\n"
        "Masalan: <code>Sut 1L | 12000 | Sut mahsulotlari | 50</code>",
        parse_mode="HTML",
    )
    await c.answer()


@admin.message(AddProduct.data)
async def a_addp_data(m: Message, state: FSMContext):
    try:
        name, price, cat, stock = [x.strip() for x in m.text.split("|")]
        db.execute(
            "INSERT INTO products(name,price,category,stock) VALUES(?,?,?,?)",
            (name, int(price), cat, int(stock)),
        )
        db.commit()
    except Exception:
        return await m.answer("Format xato. Qayta yuboring.")
    await state.clear()
    await m.answer(f"✅ Qo'shildi: {name}")


@admin.callback_query(F.data == "a:stats")
async def a_stats(c: CallbackQuery):
    users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    orders = db.execute("SELECT COUNT(*), COALESCE(SUM(price),0) FROM orders").fetchone()
    tops = db.execute("SELECT COALESCE(SUM(amount),0) FROM topups").fetchone()[0]
    await c.message.answer(
        f"📊 Foydalanuvchilar: {users}\n🧾 Buyurtmalar: {orders[0]} ta ({orders[1]:,} so'm)\n"
        f"💳 Jami to'ldirilgan: {tops:,} so'm"
    )
    await c.answer()


@admin.message(Command("reply"))
async def a_reply(m: Message, bot: Bot):
    parts = (m.text or "").split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        return await m.answer("Format: /reply <tg_id> <xabar>")
    await bot.send_message(int(parts[1]), f"👨‍💻 Admin javobi:\n{parts[2]}")
    await m.answer("Yuborildi ✅")


# ================================================================ USER ROUTER
user = Router()


@user.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    arg = (m.text or "").split(maxsplit=1)
    ref = int(arg[1][4:]) if len(arg) > 1 and arg[1].startswith("ref_") and arg[1][4:].isdigit() else None
    ensure_user(m.from_user, ref)
    await m.answer(
        f"Assalomu alaykum, {m.from_user.full_name}! 👋\nSuper Market botiga xush kelibsiz.\n"
        "Quyidagi tugmalardan birini tanlang 👇",
        reply_markup=main_kb(),
    )


@user.message(F.text == B_TOPUP)
async def topup(m: Message, state: FSMContext):
    await state.clear()
    ensure_user(m.from_user)
    await m.answer(
        f"💳 Balansni to'ldirish\n\nKarta: <code>{PAY_CARD}</code>\n"
        f"To'lovdan keyin chekni va TG ID ingizni (<code>{m.from_user.id}</code>) "
        "«Adminga murojaat» orqali yuboring. Admin balansni to'ldiradi.",
        parse_mode="HTML",
    )


@user.message(F.text == B_ID)
async def tgid(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(f"🆔 Sizning TG ID: <code>{m.from_user.id}</code>", parse_mode="HTML")


@user.message(F.text == B_RULES)
async def rules(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(
        "📜 Xarid qoidasi\n\n1. Xarid uchun balansingiz yetarli bo'lishi kerak.\n"
        "2. Balans «Balans to'ldirish» orqali to'ldiriladi.\n"
        "3. Xarid qilingan mahsulot uchun pul qaytarilmaydi.\n"
        "4. Muammo bo'lsa «Adminga murojaat» tugmasini bosing."
    )


@user.message(F.text == B_ADMIN)
async def contact(m: Message, state: FSMContext):
    await state.set_state(Contact.text)
    await m.answer("✍️ Xabaringizni yozing, admin ko'rib chiqadi:")


@user.message(Contact.text)
async def contact_send(m: Message, state: FSMContext, bot: Bot):
    await state.clear()
    uname = f"@{m.from_user.username}" if m.from_user.username else "-"
    for a in ADMINS:
        try:
            await bot.send_message(
                a,
                f"📩 Murojaat\nID: <code>{m.from_user.id}</code> | {uname}\n"
                f"Ism: {m.from_user.full_name}\n\n{m.text or '[matn emas]'}\n\n"
                f"Javob: /reply {m.from_user.id} matn",
                parse_mode="HTML",
            )
        except Exception:
            pass
    await m.answer("✅ Xabaringiz adminga yuborildi.")


@user.message(F.text == B_REF)
async def referral(m: Message, state: FSMContext, bot: Bot):
    await state.clear()
    ensure_user(m.from_user)
    me = await bot.get_me()
    cnt = db.execute("SELECT COUNT(*) FROM users WHERE ref_by=?", (m.from_user.id,)).fetchone()[0]
    await m.answer(
        f"👥 Referal havolangiz:\nhttps://t.me/{me.username}?start=ref_{m.from_user.id}\n\n"
        f"Taklif qilganlar: {cnt} ta"
    )


# ================================================================ MINI APP API
def check_init(init_data: str):
    try:
        data = dict(parse_qsl(init_data, keep_blank_values=True))
        got = data.pop("hash", None)
        if not got:
            return None
        s = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, s.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, got):
            return None
        if time.time() - int(data.get("auth_date", 0)) > 86400:
            return None
        return json.loads(data["user"])
    except Exception:
        return None


def api(handler):
    async def wrapper(request: web.Request):
        body = await request.json()
        u = check_init(body.get("initData", ""))
        if not u:
            return web.json_response({"error": "Avtorizatsiya xatosi. Botdan qayta kiring."}, status=401)
        row = get_user(u["id"])
        if not row:
            db.execute(
                "INSERT INTO users(tg_id,name,username,joined) VALUES(?,?,?,?)",
                (u["id"], u.get("first_name", ""), u.get("username"), int(time.time())),
            )
            db.commit()
        return await handler(u, body)

    return wrapper


@api
async def api_me(u, body):
    return web.json_response({"balance": get_user(u["id"])["balance"], "name": u.get("first_name", "")})


@api
async def api_products(u, body):
    tab = body.get("tab", "all")
    q = """SELECT p.*, (SELECT COUNT(*) FROM orders o WHERE o.product_id=p.id) AS sold
           FROM products p WHERE stock>0 """
    if tab == "free":
        q += "AND price=0 "
    q += "ORDER BY sold DESC, id DESC" if tab == "top" else "ORDER BY id DESC"
    return web.json_response({"items": [dict(r) for r in db.execute(q).fetchall()]})


@api
async def api_history(u, body):
    rows = db.execute(
        "SELECT name, price, created FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 50", (u["id"],)
    ).fetchall()
    return web.json_response({"items": [dict(r) for r in rows]})


@api
async def api_buy(u, body):
    p = db.execute("SELECT * FROM products WHERE id=?", (body.get("product_id"),)).fetchone()
    if not p or p["stock"] <= 0:
        return web.json_response({"error": "Mahsulot topilmadi yoki tugagan."}, status=400)
    bal = get_user(u["id"])["balance"]
    if bal < p["price"]:
        return web.json_response({"error": "Balans yetarli emas. Avval balansni to'ldiring."}, status=400)
    db.execute("UPDATE users SET balance=balance-? WHERE tg_id=?", (p["price"], u["id"]))
    db.execute("UPDATE products SET stock=stock-1 WHERE id=?", (p["id"],))
    db.execute(
        "INSERT INTO orders(user_id,product_id,name,price,created) VALUES(?,?,?,?,?)",
        (u["id"], p["id"], p["name"], p["price"], int(time.time())),
    )
    db.commit()
    return web.json_response({"ok": True, "balance": bal - p["price"]})


async def index(request):
    return web.FileResponse(BASE_DIR / "webapp" / "index.html")


# ================================================================ MAIN
async def main():
    if not BOT_TOKEN or not ADMINS or not WEBAPP_URL:
        raise SystemExit("BOT_TOKEN, ADMIN_IDS va WEBAPP_URL ni .env ga yozing!")

    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_post("/api/me", api_me)
    app.router.add_post("/api/products", api_products)
    app.router.add_post("/api/history", api_history)
    app.router.add_post("/api/buy", api_buy)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()

    bot = Bot(BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(admin)   # admin router birinchi
    dp.include_router(user)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
