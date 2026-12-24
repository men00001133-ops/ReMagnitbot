"""Bir marta O'Z KOMPYUTERINGIZDA ishga tushiring: TELEGRAM_SESSION qiymatini yaratadi.

    pip install telethon
    python scripts/telegram_login.py

Chiqqan satr akkauntingizga to'liq kirish beradi: uni hech kimga yubormang,
faqat Railway'dagi TELEGRAM_SESSION o'zgaruvchisiga qo'ying.
"""

from telethon.sessions import StringSession
from telethon.sync import TelegramClient

api_id = int(input("API ID: ").strip())
api_hash = input("API hash: ").strip()

with TelegramClient(StringSession(), api_id, api_hash) as client:
    print("\nTELEGRAM_SESSION:\n")
    print(client.session.save())
