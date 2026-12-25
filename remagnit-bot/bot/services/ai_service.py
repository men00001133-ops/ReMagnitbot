"""Google Gemini (Vision + Text) bilan ishlash servisi."""

from __future__ import annotations

import base64
import html
import json
import logging
import os
from typing import Any

import aiohttp

from .text_utils import sanitize_html

logger = logging.getLogger(__name__)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SMART_MODEL = "gemini-helium"
FAST_MODEL = "gemini-3.5-flash-lite"

DISCLAIMER_TEXT = (
    "⚠️ <i>Bu tibbiy tashxis emas. Faqat umumiy maslahat. "
    "Jiddiy muammolar bo‘lsa dermatologga murojaat qiling.</i>"
)


class AIService:
    """Mahsulot, yuz/teri tahlili, solishtirish va parvarish rejasi uchun Gemini servisi."""

    def __init__(self, api_key: str | None = None, model: str = "", fast_model: str = FAST_MODEL) -> None:
        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise ValueError("GEMINI_API_KEY muhit o'zgaruvchisi topilmadi.")
        self.api_key = key
        self.model = model or os.getenv("GEMINI_MODEL", "").strip() or SMART_MODEL
        self.fast_model = fast_model
        self._session: aiohttp.ClientSession | None = None

    async def close(self) -> None:
        if self._session:
            await self._session.close()

    async def _request(self, model: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
        if not self._session or self._session.closed:
            self._session = aiohttp.ClientSession()
        async with self._session.post(
            GEMINI_URL.format(model=model),
            headers={"x-goog-api-key": self.api_key},
            json=body,
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as resp:
            if resp.status != 200:
                raise RuntimeError(f"Gemini {model}: HTTP {resp.status}")
            return await resp.json()

    async def _generate(
        self,
        system: str,
        text: str,
        image_bytes: bytes | None = None,
        *,
        grounded: bool = False,
        fast: bool = False,
        json_output: bool = False,
        temperature: float = 0.3,
        thinking: str = "low",
    ) -> tuple[str, list[tuple[str, str]], bool]:
        """
        (javob, manbalar, internetdan qidirildimi). Asosiy model yoki Google qidiruvi
        ishlamasa (limit, bepul tarif), soddaroq variantga o'tadi.
        """
        parts: list[dict[str, Any]] = [{"text": text}]
        if image_bytes:
            parts.append({"inline_data": {"mime_type": self._detect_mime(image_bytes),
                                          "data": self._encode_image(image_bytes)}})
        config: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": 8192,  # "fikrlash" tokenlari ham shu limitga kiradi
            "thinkingConfig": {"thinkingLevel": "minimal" if fast else thinking},
        }
        if json_output:
            config["responseMimeType"] = "application/json"

        attempts = [(self.fast_model, False)] if fast else [(self.model, False), (self.fast_model, False)]
        if grounded:
            attempts.insert(0, (self.model, True))
        attempts.append((self.fast_model, False))  # oxirgi urinish: eng oddiy so'rov

        error: Exception = RuntimeError("Gemini javob bermadi")
        for number, (model, use_search) in enumerate(attempts, 1):
            if number == len(attempts):
                config = {k: v for k, v in config.items() if k != "thinkingConfig"}
            body: dict[str, Any] = {
                "system_instruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": parts}],
                "generationConfig": config,
            }
            if use_search:
                body["tools"] = [{"google_search": {}}]
            try:
                data = await self._request(model, body, 20 if fast else 60)
                candidate = data["candidates"][0]
                answer = "".join(
                    p.get("text", "") for p in candidate["content"]["parts"] if not p.get("thought")
                ).strip()
                if not answer:
                    raise RuntimeError("bo'sh javob")
            except Exception as exc:
                error = exc
                logger.warning("AI urinishi muvaffaqiyatsiz (%s, qidiruv=%s): %s", model, use_search, exc)
                continue
            chunks = candidate.get("groundingMetadata", {}).get("groundingChunks", [])
            sources = [
                (c["web"].get("title") or "manba", c["web"]["uri"])
                for c in chunks
                if c.get("web", {}).get("uri")
            ]
            return answer, list(dict(sources).items()), use_search
        raise error

    @staticmethod
    def _encode_image(image_bytes: bytes) -> str:
        """Rasm baytlarini base64 formatiga o'tkazadi."""
        return base64.b64encode(image_bytes).decode("utf-8")

    @staticmethod
    def _detect_mime(image_bytes: bytes) -> str:
        """Rasm baytlaridan MIME turini aniqlaydi."""
        if image_bytes.startswith(b"\x89PNG"):
            return "image/png"
        if image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP":
            return "image/webp"
        return "image/jpeg"

    async def classify_image(self, image_bytes: bytes) -> dict[str, Any]:
        """
        Yuborilgan rasm kosmetika mahsulotimi yoki inson yuzimi — avtomatik aniqlaydi.

        Returns:
            {"category": "product" | "face" | "other" | "error", "product_name": str, "reason": str}
        """
        system_prompt = (
            "Sen rasmni tasniflovchi aqlli yordamchisan. Foydalanuvchi yuborgan rasmni tahlil qil "
            "va FAQAT JSON formatida javob ber:\n"
            "{\n"
            '  "category": "product" | "face" | "other",\n'
            '  "product_name": "agar product bo\'lsa brend va mahsulot nomi (iloji boricha aniq), aks holda bo\'sh satr",\n'
            '  "reason": "qisqa izoh o\'zbek tilida"\n'
            "}\n"
            "MUHIM QOIDALAR:\n"
            "- Agar rasmda har qanday kosmetika/skincare/parfyum idishi, flakon, tyubik, banka, quti, "
            "pomada, tonal krem, serum, shampun, krem qopqog'i, tarkib (ingredients) yozuvi yoki "
            "do'kon/katalogdagi mahsulot surati bo'lsa (hatto qisman ko'rinsa ham) -> 'product'.\n"
            "- Agar rasmda inson yuzi, terisi, peshona, yonoq, burun, iyak yoki teri muammosi ko'rinsa -> 'face'.\n"
            "- Faqatgina rasm umuman aloqasiz bo'lsa (masalan: mashina, tabiat, hujjat, mem) -> 'other'."
        )

        try:
            raw, _, _ = await self._generate(
                system_prompt, "Ushbu rasmni tasnifla.", image_bytes,
                fast=True, json_output=True, temperature=0.1,
            )
            data = json.loads(raw)
            category = data.get("category", "other")
            if category not in {"product", "face", "other"}:
                category = "other"
            return {
                "category": category,
                "product_name": str(data.get("product_name", "")).strip(),
                "reason": str(data.get("reason", "")).strip(),
            }
        except Exception as exc:
            logger.exception("Rasmni tasniflashda xatolik: %s", exc)
            return {
                "category": "error",
                "product_name": "",
                "reason": f"AI servisida vaqtinchalik xatolik: {type(exc).__name__}",
            }

    async def identify_product(self, text: str, previous: str = "") -> tuple[str, bool]:
        """
        Xabardan qidiruv uchun mahsulot nomini ajratadi.
        (nom yoki "", oldingi mahsulot haqida davomiy savolmi) qaytaradi.
        """
        system_prompt = (
            "Kosmetika botiga kelgan xabarni tahlil qil va FAQAT JSON qaytar: "
            '{"product": "...", "followup": true|false}\n'
            "product — xabarda aytilgan mahsulotning brendi va nomi, do'kondan qidirishga tayyor holda "
            "(savol, narx va salomlashish so'zlarisiz; tarjima qilma, imlo xatosini tuzat). "
            "Aniq mahsulot yoki mahsulot turi aytilmagan umumiy savol bo'lsa — bo'sh satr.\n"
            "followup — xabar yangi mahsulot aytmasdan OLDINGI MAHSULOT haqida so'rasa true; "
            "shunda product oldingi mahsulot nomi bo'ladi."
        )
        message = f"OLDINGI MAHSULOT: {previous or 'yo‘q'}\nXABAR: {text[:500]}"
        try:
            raw, _, _ = await self._generate(
                system_prompt, message, fast=True, json_output=True, temperature=0.0
            )
            data = json.loads(raw)
            followup = bool(previous) and data.get("followup") is True
            return (previous if followup else str(data.get("product", "")).strip()[:100]), followup
        except Exception as exc:
            logger.warning("Mahsulot nomini ajratib bo'lmadi: %s", type(exc).__name__)
            return text.strip()[:100], False

    async def analyze_product(
        self,
        product_name: str | None = None,
        image_bytes: bytes | None = None,
        question: str = "",
        followup: bool = False,
    ) -> str:
        """
        Kosmetika mahsulotini (nomi yoki rasmi orqali) tahlil qiladi yoki savolga javob beradi.
        Narx va sotuvchilar bo'limini AI yozmaydi: u qidiruv natijalaridan alohida yuboriladi.
        """
        system_prompt = (
            "Sen tajribali kosmetolog va kosmetika kimyogari — ReMagnit botisan.\n"
            "FAQAT o'zbek tilida, sodda va aniq yoz: kirish so'zlari va takrorlarsiz, 3500 belgidan oshmasin.\n"
            "Formatlash uchun FAQAT Telegram HTML teglari: <b>, <i>, <code>. Markdown (**, #) ishlatma.\n\n"
            "ANIQLIK QOIDALARI:\n"
            "- Google qidiruvidan foydalanib rasmiy tarkib (INCI) va haqiqiy xaridor fikrlarini tekshir.\n"
            "- Faqat tasdiqlangan ma'lumotni yoz. Topilmasa 'Aniq ma’lumot topilmadi' de. "
            "Fikr, foiz yoki ingredient o'ylab topma.\n"
            "- Narx, sotuvchi va havola yozma — ular alohida ko'rsatiladi.\n"
            "- Mahsulot nomi noaniq bo'lsa, qaysi variantni tahlil qilayotganingni ayt.\n"
            "- Foydalanuvchi savol bergan bo'lsa, ENG AVVAL o'sha savolga to'g'ridan-to'g'ri javob ber.\n\n"
            "QAYSI SHAKLDA JAVOB BERISH:\n"
            "- DAVOMIY SAVOL deb belgilangan yoki aniq mahsulotsiz umumiy savol bo'lsa: shablonsiz, "
            "faqat savolga qisqa va to'liq javob ber.\n"
            "- Aks holda to'liq tahlil:\n"
            "🧴 <b>MAHSULOT TAHLILI: [aniq nomi]</b>\n\n"
            "✅ <b>Xulosa:</b> nima uchun kerak, olishga arziydimi (2–3 gap) va 10 ballik baho sababi bilan\n\n"
            "👤 <b>Kimga mos / kimga mos emas:</b> teri turlari, sezgir teri, homiladorlik va emizish\n\n"
            "🧪 <b>Asosiy faol ingredientlar:</b> har biri bitta qatorda: nomi — nima qiladi\n\n"
            "📋 <b>Qo'llash:</b> qachon, qanday, nima bilan birga ishlatmaslik kerak\n\n"
            "👍 <b>Xaridorlar maqtaydi:</b> ko'pi bilan 3 ta\n"
            "👎 <b>Shikoyat qilishadi:</b> ko'pi bilan 3 ta\n\n"
            "🔄 <b>Muqobillar:</b> 2–3 ta o'xshash mahsulot va farqi\n\n"
            "🔍 <b>Asl mahsulotni ajratish:</b> shu mahsulot uchun 1–2 ta belgi"
        )

        lines = []
        if image_bytes:
            lines.append("Mahsulot rasmi yuborildi. Rasmdagi mahsulotni aniqlab tahlil qil.")
        if product_name:
            lines.append(f"Mahsulot: {product_name}")
        if question:
            lines.append(f"Foydalanuvchi xabari: {question[:500]}")
        if followup:
            lines.append("DAVOMIY SAVOL")
        answer, sources, grounded = await self._generate(
            system_prompt, "\n".join(lines), image_bytes, grounded=True, temperature=0.2, thinking="medium"
        )
        return self._finish(answer, sources, grounded)

    @staticmethod
    def _finish(answer: str, sources: list[tuple[str, str]], grounded: bool) -> str:
        result = sanitize_html(answer)
        if sources:
            links = " · ".join(
                f'<a href="{html.escape(url)}">{html.escape(title[:40])}</a>' for title, url in sources[:5]
            )
            result += f"\n\n🔗 <b>Manbalar:</b> {links}"
        elif not grounded:
            result += "\n\nℹ️ <i>Internetdan tekshirilmadi: javob AI bilimiga asoslangan.</i>"
        return result

    async def analyze_face(self, image_bytes: bytes) -> str:
        """
        Foydalanuvchi yuzining rasmini tahlil qilib, teri turi, muammolari va
        shaxsiy parvarish rejasini Telegram HTML formatida qaytaradi.
        """
        system_prompt = (
            "Sen ayollar uchun skincare bo'yicha samimiy va bilimdon maslahatchi — ReMagnit botisan.\n"
            "Foydalanuvchi yuborgan yuz rasmini diqqat bilan tahlil qil va FAQAT o'zbek tilida, "
            "muloyim, qo'llab-quvvatlovchi va amaliy tilda javob ber.\n"
            "Formatlash uchun FAQAT Telegram qo'llab-quvvatlaydigan HTML teglaridan foydalan: "
            "<b>, <i>, <code>. <br>, <ul>, <li>, <p> teglarini ASLO ishlatma!\n"
            "Agar rasm juda xira yoki yuz yaxshi ko'rinmasa, buni muloyimlik bilan ayt va yorug'roq joyda "
            "qayta rasm yuborishni tavsiya qil.\n\n"
            "Javob tuzilishi:\n\n"
            "✨ <b>YUZ VA TERI TAHLILI</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "🔍 <b>1. Teri turi (taxminiy):</b> (quruq, yog‘li, aralash, sezgir yoki normal + asosiy belgi)\n\n"
            "📌 <b>2. Ko‘zga tashlangan asosiy holatlar:</b>\n"
            "• (akne, yallig‘lanish, pigment dog‘lar, quruqlik, yorilish, kengaygan teshiklar, komedonlar va h.k. — faqat rasmda ko'ringanini yoz)\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "💆‍♀️ <b>3. Shaxsiy parvarish maslahati</b>\n"
            "• <b>Qanday parvarish kerak:</b> ...\n"
            "• <b>Foydali ingredientlar:</b> (masalan: Niacinamide, Hyaluronic Acid, Ceramides, Salicylic Acid — nima uchun foydali ekanini qisqa yoz)\n"
            "• <b>Nimalardan saqlanish kerak:</b> (spirt, og'ir yog'lar, qo'pol skrablar va h.k.)\n\n"
            "🗓 <b>4. Oddiy kundalik rejim tavsiyasi</b>\n"
            "☀️ <i>Ertalab:</i> Tozalash → Namlash → SPF quyoshdan himoya\n"
            "🌙 <i>Kechqurun:</i> Tozalash → Faol serum/vosita → Namlovchi krem\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"{DISCLAIMER_TEXT}"
        )

        answer, _, _ = await self._generate(
            system_prompt,
            "Iltimos, yuzimning rasmini tahlil qilib, teri parvarishi bo'yicha shaxsiy maslahat ber.",
            image_bytes,
        )
        result = sanitize_html(answer)
        if "dermatologga murojaat qiling" not in result.lower():
            result = f"{result}\n\n{DISCLAIMER_TEXT}"
        return result

    async def compare_products(self, query: str) -> str:
        """Ikki kosmetika mahsulotini tarkib va samaradorlik bo'yicha solishtiradi."""
        system_prompt = (
            "Sen professional kosmetolog — ReMagnit botisan. Foydalanuvchi ikkita kosmetika mahsulotini solishtirmoqchi.\n"
            "FAQAT o'zbek tilida va Telegram HTML teglari (<b>, <i>, <code>) bilan javob ber.\n"
            "Agar aniq tarkibni bilmasang, o'ylab topma — 'Aniq ma’lumot topilmadi' deb ochiq yoz.\n\n"
            "Tuzilishi:\n"
            "⚖️ <b>MAHSULOTLARNI SOLISHTIRISH</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "1️⃣ <b>Birinchi mahsulot:</b> asosiy kuchi, tarkibi va kimlarga mos\n"
            "2️⃣ <b>Ikkinchi mahsulot:</b> asosiy kuchi, tarkibi va kimlarga mos\n\n"
            "🔍 <b>Asosiy farqlar:</b> (tekstura, faol moddalar, sezgir teriga ta'siri)\n"
            "🏆 <b>Xulosa va tavsiya:</b> Qaysi holatda qaysi birini tanlash yaxshiroq."
        )

        answer, sources, grounded = await self._generate(
            system_prompt, f"Quyidagi mahsulotlarni solishtirib ber: {query}", grounded=True, temperature=0.2
        )
        return self._finish(answer, sources, grounded)

    async def build_routine(self, skin_type: str) -> str:
        """Tanlangan teri turi uchun ertalabki va kechki kundalik parvarish rejasini tuzadi."""
        system_prompt = (
            "Sen ayollar uchun skincare mutaxassisi — ReMagnit botisan.\n"
            "Tanlangan teri turi uchun sodda, hamyonbop va samarali kundalik parvarish rejasini tuz.\n"
            "FAQAT o'zbek tilida va Telegram HTML teglari (<b>, <i>, <code>) bilan yoz.\n\n"
            "Tuzilishi:\n"
            "🗓 <b>KUNDALIK PARVARISH REJASI</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "☀️ <b>Ertalabki rejim (3–4 qadam):</b> ...\n\n"
            "🌙 <b>Kechki rejim (3–4 qadam):</b> ...\n\n"
            "🧪 <b>Izlanishi kerak bo‘lgan foydali ingredientlar:</b> ...\n"
            "🚫 <b>Saqlanish kerak bo‘lgan tarkiblar:</b> ...\n\n"
            f"{DISCLAIMER_TEXT}"
        )

        answer, _, _ = await self._generate(system_prompt, f"Teri turi: {skin_type}. Menga kundalik parvarish rejasini tuzib ber.")
        return sanitize_html(answer)
