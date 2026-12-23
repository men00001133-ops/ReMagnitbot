# 🌸 ReMagnit — Skincare & Makeup Telegram Bot

**ReMagnit** — ayollar uchun mo‘ljallangan professional skincare va makeup kosmetika yordamchisi. Bot OpenAI **GPT-4o (Vision + Text)** yordamida kosmetika mahsulotlarini hamda yuz/teri holatini tahlil qilib, o‘zbek tilida tushunarli va amaliy tavsiyalar beradi.

---

## ✨ Asosiy imkoniyatlar

1. **Avtomatik rasm aniqlash:** Foydalanuvchi rasm yuborganda bot uning kosmetika mahsuloti yoki yuz rasmi ekanligini avtomatik ajratadi.
2. **🧴 Mahsulot tahlili (rasm yoki nom orqali):**
   - **A. Tarkib va tahlil:** Asosiy ingredientlar, ularning vazifasi, foydalari, ehtimoliy salbiy ta’sirlari va manbalar.
   - **B. Xaridorlar fikrlari:** Ijobiy va salbiy fikrlar hamda umumiy xulosa.
   - **C. Narx va sotib olish:** Uzum Market, Telegram, Instagram va boshqa internet do‘konlardan ochiq qidiruv natijalari.
3. **✨ Yuz / Teri tahlili:**
   - Teri turi, asosiy muammolar, foydali ingredientlar, saqlanish kerak bo‘lgan tarkiblar va kundalik parvarish rejasi (ertalab/kechqurun).
4. **🛡 Himoya va tarix:**
   - Foydalanuvchilar va so‘rovlar tarixi SQLite bazasida saqlanadi (`/history`).
   - Spamga qarshi rate-limit himoyasi mavjud.

---

## 💻 Lokal kompyuterda ishga tushirish

1. **Repozitoriyani yuklab oling va papkaga kiring:**
   ```bash
   cd remagnit-bot
   ```

2. **Virtual muhit (venv) yarating va faollashtiring:**
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # Linux / macOS:
   source venv/bin/activate
   ```

3. **Kutubxonalarni o‘rnating:**
   ```bash
   pip install -r requirements.txt
   ```

4. **`.env` faylini yarating:**
   `.env.example` faylidan nusxa oling va kalitlarni kiriting:
   ```bash
   cp .env.example .env
   ```
   `.env` ichida `BOT_TOKEN` (BotFather’dan olingan) va `OPENAI_API_KEY` (OpenAI platformasidan olingan) qiymatlarini to‘ldiring.

5. **Botni ishga tushiring:**
   ```bash
   python -m bot.main
   ```

---

## 🚀 Railway’da ishga tushirish (Deploy)

1. Loyihani GitHub repozitoriyasiga yuklang.
2. [Railway](https://railway.app/) saytiga kiring va **New Project → Deploy from GitHub repo** ni tanlang.
3. **Variables** bo‘limiga quyidagi muhit o‘zgaruvchilarini qo‘shing:
   - `BOT_TOKEN` — Telegram bot tokeni
   - `OPENAI_API_KEY` — OpenAI API kaliti
   - `DB_PATH` — `data/remagnit.db` (ixtiyoriy)
   - `RATE_LIMIT_SECONDS` — `4` (ixtiyoriy)
4. Railway `Procfile` (`worker: python -m bot.main`) va `runtime.txt` (`python-3.11.9`) fayllarini avtomatik aniqlab, botni ishga tushiradi.
5. *(Ixtiyoriy)* Ma’lumotlar bazasi deploylar orasida o‘chib ketmasligi uchun Railway’da `/app/data` papkasiga **Volume** ulashingiz mumkin.
