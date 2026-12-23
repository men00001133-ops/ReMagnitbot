"""Google Gemini (Vision + Text) bilan ishlash servisi."""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"

DISCLAIMER_TEXT = (
    "⚠️ <i>Bu tibbiy tashxis emas. Faqat umumiy maslahat. "
    "Jiddiy muammolar bo‘lsa dermatologga murojaat qiling.</i>"
)


class AIService:
    """Mahsulot, yuz/teri tahlili, solishtirish va parvarish rejasi uchun Gemini servisi."""

    def __init__(self, api_key: str | None = None, model: str = "gemini-3.5-flash-lite") -> None:
        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise ValueError("GEMINI_API_KEY muhit o'zgaruvchisi topilmadi.")
        self.client = AsyncOpenAI(api_key=key, base_url=GEMINI_BASE_URL)
        self.model = model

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
        b64_image = self._encode_image(image_bytes)
        mime = self._detect_mime(image_bytes)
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
            response = await self.client.chat.completions.create(
                model=self.model,
                response_format={"type": "json_object"},
                temperature=0.1,
                max_tokens=250,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Ushbu rasmni tasnifla."},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{mime};base64,{b64_image}"},
                            },
                        ],
                    },
                ],
            )
            raw = response.choices[0].message.content or "{}"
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

    async def analyze_product(
        self,
        product_name: str | None = None,
        image_bytes: bytes | None = None,
        market_context: str = "",
    ) -> str:
        """
        Kosmetika mahsulotini (nomi yoki rasmi orqali) 3 ta bo'limda chuqur tahlil qiladi.
        Natija Telegram HTML formatida qaytariladi.
        """
        system_prompt = (
            "Sen ayollar uchun mo'ljallangan tajribali kosmetolog va skincare mutaxassisi — ReMagnit botisan.\n"
            "Barcha javoblaring FAQAT o'zbek tilida, samimiy, professional, sodda va ayollar uchun tushunarli tilda bo'lsin.\n"
            "Formatlash uchun FAQAT Telegram qo'llab-quvvatlaydigan HTML teglaridan foydalan: "
            "<b>, <i>, <code>, <a href=\"...\">. "
            "<br>, <ul>, <li>, <p>, <h1> kabi teglarni ASLO ishlatma! Matn ichidagi oddiy &, <, > belgilarini ehtiyotkorlik bilan yoz.\n\n"
            "MUHIM HALOLLIK VA SIFAT QOIDALARI:\n"
            "- Agar mahsulot nomi rasmdan aniq o'qilmasa yoki qisman ko'rinsa, ko'ringan belgilarga qarab taxminni ochiq ayt "
            "yoki qaysi brend/turi ekanini tushuntir.\n"
            "- Hech qachon yolg'on narx, o'ylab topilgan URL havola yoki soxta xaridor fikrini yozma!\n"
            "- Agar tarkib bo'yicha aniq ma'lumot topilmasa: 'Aniq ma’lumot topilmadi' deb yoz.\n"
            "- Narx va sotib olish bo'limida FAQAT berilgan QIDIRUV NATIJALARIga tayan. "
            "Agar biror platforma bo'yicha natija bo'lmasa, o'sha platforma qarshisiga 'Topilmadi' deb yoz.\n\n"
            "Javob tuzilishi QAT'IY quyidagi 3 bo'limdan iborat bo'lsin:\n\n"
            "🧴 <b>MAHSULOT TAHLILI: [Mahsulot nomi]</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "<b>A. Tarkib va tahlil</b>\n"
            "• <b>Qisqacha:</b> Mahsulot nima uchun mo'ljallangan va qaysi teri turiga mos.\n"
            "• <b>Asosiy faol ingredientlar:</b> (har bir muhim ingredient uchun alohida)\n"
            "  🔹 <b>[Ingredient nomi]</b>\n"
            "     - <i>Nima qiladi:</i> ...\n"
            "     - <i>Foydalari:</i> ...\n"
            "     - <i>Ehtimoliy salbiy ta’sirlari / kimlarga ehtiyot bo'lish kerak:</i> ...\n"
            "• <b>Manbalar:</b> (masalan: rasmiy brend ma'lumotlari, INCI Decoder, CosDNA, qidiruv natijalari; "
            "topilmasa 'Aniq ma’lumot topilmadi')\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "<b>B. Xaridorlar fikrlari</b>\n"
            "👍 <b>Ijobiy fikrlar (3 ta):</b>\n"
            "1. ... (Manba: ...)\n"
            "2. ... (Manba: ...)\n"
            "3. ... (Manba: ...)\n"
            "👎 <b>Salbiy fikrlar (3 ta):</b>\n"
            "1. ... (Manba: ...)\n"
            "2. ... (Manba: ...)\n"
            "3. ... (Manba: ...)\n"
            "(Agar yetarli fikr topilmasa, borini yoz yoki 'Xaridorlar fikrlari bo‘yicha yetarli aniq ma’lumot topilmadi' deb ochiq ayt.)\n"
            "💡 <b>Umumiy xulosa:</b> Kimlarga a'lo darajada mos keladi va kimlar ehtiyot bo'lishi kerak.\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "<b>C. Narx va qayerdan sotib olish mumkin</b>\n"
            "• <b>Uzum Market:</b> narx + sotuvchi + havola (yoki Topilmadi)\n"
            "• <b>Telegram kanallar/do‘konlar:</b> narx + sotuvchi + havola (yoki Topilmadi)\n"
            "• <b>Instagram:</b> narx + sotuvchi + havola (yoki Topilmadi)\n"
            "• <b>Boshqa internet do‘konlar:</b> narx + sotuvchi + havola (yoki Topilmadi)"
        )

        user_text_parts = []
        if product_name:
            user_text_parts.append(f"Mahsulot nomi/so'rovi: {product_name}")
        else:
            user_text_parts.append("Mahsulot rasmi yuborildi. Rasmdan mahsulotni aniqlab, batafsil tahlil qil.")

        if market_context:
            user_text_parts.append(f"\n--- QIDIRUV NATIJALARI (Narx, havola va fikrlar uchun) ---\n{market_context}")
        else:
            user_text_parts.append("\n--- QIDIRUV NATIJALARI ---\nOnlayn do'konlardan natija topilmadi.")

        user_content: list[dict[str, Any]] = [{"type": "text", "text": "\n".join(user_text_parts)}]
        if image_bytes:
            b64_image = self._encode_image(image_bytes)
            mime = self._detect_mime(image_bytes)
            user_content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{b64_image}"},
                }
            )

        response = await self.client.chat.completions.create(
            model=self.model,
            temperature=0.3,
            max_tokens=2400,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        )
        return response.choices[0].message.content or "Aniq ma’lumot topilmadi."

    async def analyze_face(self, image_bytes: bytes) -> str:
        """
        Foydalanuvchi yuzining rasmini tahlil qilib, teri turi, muammolari va
        shaxsiy parvarish rejasini Telegram HTML formatida qaytaradi.
        """
        b64_image = self._encode_image(image_bytes)
        mime = self._detect_mime(image_bytes)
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

        response = await self.client.chat.completions.create(
            model=self.model,
            temperature=0.35,
            max_tokens=1700,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Iltimos, yuzimning rasmini tahlil qilib, teri parvarishi bo'yicha shaxsiy maslahat ber.",
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{b64_image}"},
                        },
                    ],
                },
            ],
        )
        result = response.choices[0].message.content or "Rasmni tahlil qilib bo'lmadi."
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

        response = await self.client.chat.completions.create(
            model=self.model,
            temperature=0.3,
            max_tokens=1600,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Quyidagi mahsulotlarni solishtirib ber: {query}"},
            ],
        )
        return response.choices[0].message.content or "Solishtirish uchun ma’lumot topilmadi."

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

        response = await self.client.chat.completions.create(
            model=self.model,
            temperature=0.35,
            max_tokens=1400,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Teri turi: {skin_type}. Menga kundalik parvarish rejasini tuzib ber."},
            ],
        )
        return response.choices[0].message.content or "Reja tuzib bo'lmadi."
