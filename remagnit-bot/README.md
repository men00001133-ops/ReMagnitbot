# 🌸 ReMagnit — Skincare & Makeup Telegram Bot

**ReMagnit** — ayollar uchun mo‘ljallangan professional skincare va makeup kosmetika yordamchisi. Bot **Google Gemini (`gemini-helium`, zaxira: `gemini-3.5-flash-lite`; Google qidiruvi bilan)** yordamida kosmetika mahsulotlarini hamda yuz/teri holatini tahlil qilib, o‘zbek tilida tushunarli va amaliy tavsiyalar beradi.

---

## ✨ Asosiy imkoniyatlar

1. **Avtomatik rasm aniqlash:** Foydalanuvchi rasm (yoki siqilmagan rasm-fayl) yuborganda bot uning kosmetika mahsuloti yoki yuz rasmi ekanligini avtomatik ajratadi.
2. **🧴 Mahsulot tahlili (rasm yoki nom orqali):**
   - **A. Tarkib va tahlil:** Asosiy ingredientlar, ularning vazifasi, foydalari, ehtimoliy salbiy ta’sirlari va manbalar.
   - **B. Xaridorlar fikrlari:** Ijobiy va salbiy fikrlar hamda umumiy xulosa.
   - **C. Narx va sotib olish:** yagona qidiruv (Telegram kanallari, marketlar, Instagram, do‘konlar).
   - Nom bilan birga savol berish va keyin davomiy savollar berish mumkin.
3. **✨ Yuz / Teri tahlili:**
   - Teri turi, asosiy muammolar, foydali ingredientlar, saqlanish kerak bo‘lgan tarkiblar va kundalik parvarish rejasi (ertalab/kechqurun).
4. **📢 Narx qidiruvi (mahsulot tahlili ichida):**
   - Uzum Market, Olcha, Asaxiy, Yandex Market, OLX, Instagram va boshqa do‘konlar (kalit kerak: botda `/serper`).
   - Berilgan Telegram kanallari: userbot sizning akkauntingiz bilan qo‘shiladi va qidiradi
     (lotin/kirill farqisiz, kichik imlo xatolari bilan).
   - Sozlash botning o‘zida (faqat `ADMIN_ID` egasi): `/connect` (api_id va api_hash
     my.telegram.org'dan), so‘ng kanallarning `@username`larini yuboring.
     Ro‘yxat: `/channels`, o‘chirish: `/remove @kanal`, akkauntni uzish: `/disconnect`.
   - Sessiya `data/userbot.json` faylida saqlanadi. Railway'da `/app/data` ga volume ulang,
     aks holda har deployda qayta ulash kerak bo‘ladi.

5. **🛡 Himoya, tarix va sifat:**
   - Foydalanuvchilar va so‘rovlar tarixi SQLite bazasida saqlanadi (`/history`).
   - Spamga qarshi rate-limit himoyasi va 10 MB rasm hajmi nazorati mavjud.
   - Asosiy modullar uchun `pytest` unit testlari (`tests/test_bot.py`).

---

## 🏗 Loyiha arxitekturasi

```text
remagnit-bot/
├── bot/
│   ├── __init__.py
│   ├── main.py              # Bot entrypoint & RateLimitMiddleware
│   ├── database.py          # Async SQLite (aiosqlite)
│   ├── handlers/            # Telegram routerlar (start, product, face)
│   ├── keyboards/           # Inline tugmalar
│   └── services/            # Gemini Vision/Text & Market search
├── tests/
│   └── test_bot.py          # Unit testlar
├── Dockerfile               # Railway / Docker uchun tayyor konteyner
├── Procfile
├── runtime.txt
├── requirements.txt
└── .env.example
```

---

## 💻 Lokal kompyuterda ishga tushirish

1. **Papkaga kiring va virtual muhit yarating:**
   ```bash
   cd remagnit-bot
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # Linux / macOS:
   source venv/bin/activate
   ```

2. **Kutubxonalarni o‘rnating:**
   ```bash
   pip install -r requirements.txt
   ```

3. **`.env` faylini yarating:**
   `.env.example` faylidan nusxa oling va `BOT_TOKEN` hamda `GEMINI_API_KEY` qiymatlarini kiriting.

4. **Botni ishga tushiring:**
   ```bash
   python -m bot.main
   ```

5. **Testlarni ishga tushirish:**
   ```bash
   pytest
   ```

---

## 🚀 Railway’da ishga tushirish (Deploy)

1. `railway up` buyrug‘i orqali yoki GitHub repozitoriyasini ulab deploy qiling (`Dockerfile` avtomatik ishlatiladi).
2. Railway’da **Variables** bo‘limiga quyidagilarni kiriting:
   - `BOT_TOKEN` — Telegram bot tokeni
   - `GEMINI_API_KEY` — Google Gemini API kaliti
   - `GEMINI_MODEL` — `gemini-helium` (ixtiyoriy; Google qidiruvi pullik tarifda ishlaydi)
   - `DB_PATH` — `data/remagnit.db` (ixtiyoriy)
   - `RATE_LIMIT_SECONDS` — `4` (ixtiyoriy)
