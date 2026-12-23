"""OpenAI GPT-4o (Vision + Text) bilan ishlash servisi."""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)

DISCLAIMER_TEXT = (
    "⚠️ <i>Bu tibbiy tashxis emas. Faqat umumiy maslahat. "
    "Jiddiy muammolar bo‘lsa dermatologga murojaat qiling.</i>"
)


GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


class AIService:
    """Mahsulot va yuz/teri tahlili uchun Google Gemini (Vision + Text) servisi."""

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

    async def classify_image(self, image_bytes: bytes) -> dict[str, Any]:
        """
        Yuborilgan rasm kosmetika mahsulotimi yoki inson yuzimi — avtomatik aniqlaydi.

        Returns:
            {"category": "product" | "face" | "other", "product_name": str, "reason": str}
        """
        b64_image = self._encode_image(image_bytes)
        system_prompt = (
            "Sen rasmni tasniflovchi yordamchisan. Foydalanuvchi yuborgan rasmni tahlil qil "
            "va faqat JSON formatida javob ber:\n"
            "{\n"
            '  "category": "product" | "face" | "other",\n'
            '  "product_name": "agar product bo\'lsa brend va mahsulot nomi, aks holda bo\'sh satr",\n'
            '  "reason": "qisqa izoh o\'zbek tilida"\n'
            "}\n"
            "Qoidalar:\n"
            "- Agar rasmda krem, serum, tonik, shampun, lab bo'yog'i, tonal krem, quti, flakon "
            "yoki kosmetika tarkibi (ingredients) yozuvi ko'rinsa -> 'product'.\n"
            "- Agar rasmda inson yuzi yoki terisi (yonoq, peshona, akne, teri holati) ko'rinsa -> 'face'.\n"
            "- Agar rasm juda xira, qorong'i yoki umuman boshqa narsa bo'lsa -> 'other'."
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
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{b64_image}",
                                    "detail": "low",
                                },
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
            return {"category": "other", "product_name": "", "reason": "Tasniflashda xatolik yuz berdi."}

    async def analyze_product(
        self,
        product_name: str | None = None,
        image_bytes: bytes | None = None,
        market_context: str = "",
    ) -> str:
        """
        Kosmetika mahsulotini (nomi yoki rasmi orqali) 3 ta bo'limda tahlil qiladi.
        Natija Telegram HTML formatida qaytariladi.
        """
        system_prompt = (
            "Sen ayollar uchun mo'ljallangan professional kosmetika va skincare mutaxassisi — ReMagnit botisan.\n"
            "Barcha javoblaring FAQAT o'zbek tilida, samimiy, sodda, tushunarli va ayollar uchun qulay uslubda bo'lsin.\n"
            "Formatlash uchun FAQAT Telegram qo'llab-quvvatlaydigan HTML teglaridan foydalan: "
            "<b>, <i>, <code>, <a href=\"...\">. "
            "<br>, <ul>, <li>, <p>, <h1> kabi teglarni ASLO ishlatma! Matn ichidagi oddiy &, <, > belgilarini ehtiyotkorlik bilan yoz.\n\n"
            "MUHIM HALOLLIK QOIDASI:\n"
            "- Hech qachon ma'lumot, ingredient, narx, havola yoki xaridor fikrini o'ylab topma!\n"
            "- Agar mahsulot tarkibi bo'yicha aniq ma'lumot topilmasa: 'Aniq ma’lumot topilmadi' deb yoz.\n"
            "- Narx va sotib olish bo'limida FAQAT berilgan QIDIRUV NATIJALARIga tayan. "
            "Agar biror platforma bo'yicha aniq taklif/havola bo'lmasa, o'sha platforma qarshisiga 'Topilmadi' deb yoz.\n\n"
            "Javob tuzilishi QAT'IY quyidagi 3 bo'limdan iborat bo'lsin:\n\n"
            "🧴 <b>MAHSULOT TAHLILI: [Mahsulot nomi]</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "<b>A. Tarkib va tahlil</b>\n"
            "• Asosiy ingredientlarni sanab o't.\n"
            "• Har bir muhim ingredient uchun alohida:\n"
            "  - <i>Nima qiladi:</i> ...\n"
            "  - <i>Foydalari:</i> ...\n"
            "  - <i>Ehtimoliy salbiy ta’sirlari:</i> ...\n"
            "• <b>Manbalar:</b> (masalan: rasmiy brend ma'lumotlari, INCI Decoder, CosDNA yoki qidiruv natijalari; "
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
            "💡 <b>Umumiy xulosa:</b> Bu mahsulot kimlarga mos kelishi va kimlar ehtiyot bo'lishi kerakligi haqida.\n\n"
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
            user_text_parts.append("Mahsulot rasmi yuborildi. Rasmdan mahsulotni aniqlab tahlil qil.")

        if market_context:
            user_text_parts.append(f"\n--- QIDIRUV NATIJALARI (Narx, havola va fikrlar uchun) ---\n{market_context}")
        else:
            user_text_parts.append("\n--- QIDIRUV NATIJALARI ---\nOnlayn do'konlardan natija topilmadi.")

        user_content: list[dict[str, Any]] = [{"type": "text", "text": "\n".join(user_text_parts)}]
        if image_bytes:
            b64_image = self._encode_image(image_bytes)
            user_content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{b64_image}",
                        "detail": "high",
                    },
                }
            )

        response = await self.client.chat.completions.create(
            model=self.model,
            temperature=0.3,
            max_tokens=2200,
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
        system_prompt = (
            "Sen ayollar uchun skincare bo'yicha maslahatchi — ReMagnit botisan.\n"
            "Foydalanuvchi yuborgan yuz rasmini diqqat bilan tahlil qil va FAQAT o'zbek tilida, "
            "muloyim, qo'llab-quvvatlovchi va tushunarli tilda javob ber.\n"
            "Formatlash uchun FAQAT Telegram qo'llab-quvvatlaydigan HTML teglaridan foydalan: "
            "<b>, <i>, <code>. <br>, <ul>, <li>, <p> teglarini ASLO ishlatma!\n"
            "Agar rasm juda xira yoki yuz yaxshi ko'rinmasa, buni muloyimlik bilan ayt va yorug'roq joyda "
            "qayta rasm yuborishni tavsiya qil.\n\n"
            "Javob tuzilishi:\n\n"
            "✨ <b>YUZ VA TERI TAHLILI</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "🔍 <b>1. Teri turi (taxminiy):</b> (quruq, yog‘li, aralash, sezgir yoki normal + qisqa izoh)\n\n"
            "📌 <b>2. Ko‘zga tashlangan asosiy holatlar:</b>\n"
            "• (akne, yallig‘lanish, pigment dog‘lar, quruqlik, yorilish, kengaygan teshiklar va h.k. — faqat rasmda ko'ringanini yoz)\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "💆‍♀️ <b>3. Shaxsiy parvarish maslahati</b>\n"
            "• <b>Qanday parvarish kerak:</b> ...\n"
            "• <b>Foydali ingredientlar:</b> ...\n"
            "• <b>Nimalardan saqlanish kerak:</b> ...\n\n"
            "🗓 <b>4. Oddiy kundalik rejim tavsiyasi</b>\n"
            "☀️ <i>Ertalab:</i> ...\n"
            "🌙 <i>Kechqurun:</i> ...\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"{DISCLAIMER_TEXT}"
        )

        response = await self.client.chat.completions.create(
            model=self.model,
            temperature=0.35,
            max_tokens=1600,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Iltimos, yuzimning rasmini tahlil qilib, teri parvarishi bo'yicha maslahat ber.",
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{b64_image}",
                                "detail": "high",
                            },
                        },
                    ],
                },
            ],
        )
        result = response.choices[0].message.content or "Rasmni tahlil qilib bo'lmadi."
        if "dermatologga murojaat qiling" not in result.lower():
            result = f"{result}\n\n{DISCLAIMER_TEXT}"
        return result
