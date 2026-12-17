ISHGA TUSHIRISH
===============
1) pip install aiogram aiohttp

2) Muhit o'zgaruvchilari (Windows PowerShell misol):
   $env:BOT_TOKEN="123456:ABC..."          # @BotFather dan
   $env:ADMIN_IDS="111111111,222222222"    # siz va sherigingizning TG ID si
   $env:WEBAPP_URL="https://xxxx.trycloudflare.com"   # HTTPS shart!
   $env:PAY_CARD="8600 1234 5678 9012"

   Linux/Mac: export BOT_TOKEN=... (va hokazo)

3) Mini app uchun HTTPS manzil kerak. Lokal sinash uchun:
   cloudflared tunnel --url http://localhost:8080
   chiqqan https://...trycloudflare.com ni WEBAPP_URL ga yozing.

4) python bot.py

MUHIM
- Mini appni faqat botdagi "Xarid qilish" tugmasi orqali oching
  (havola orqali ochilsa "empty_initdata" xatosi chiqadi).
- /admin faqat ADMIN_IDS dagilarga javob beradi, boshqalarga jim.
- Mahsulot qo'shish: /admin -> Mahsulot qo'shish
- Baza: shop.db (SQLite) avtomatik yaratiladi.
