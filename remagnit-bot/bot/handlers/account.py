"""Bot egasi uchun: /connect, /disconnect, /channels.

Login kodi XABAR sifatida yuborilmaydi: Telegram chatda yuborilgan kodni bekor qiladi.
Shuning uchun kod tugmalar orqali teriladi.
"""

from __future__ import annotations

import html
import logging
import re

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from telethon import errors

from bot.services.account_service import AccountManager
from bot.services.channel_service import parse_channels
from bot.services.market_service import MarketService
from bot.services.product_service import ProductService

logger = logging.getLogger(__name__)
router = Router()


class ConnectStates(StatesGroup):
    api_id = State()
    api_hash = State()
    phone = State()
    code = State()
    password = State()
    serper_key = State()


TEXT = F.text & ~F.text.startswith("/")


def code_keyboard() -> InlineKeyboardMarkup:
    def button(text: str, key: str) -> InlineKeyboardButton:
        return InlineKeyboardButton(text=text, callback_data=f"code:{key}")

    rows = [[button(d, d) for d in row] for row in ("123", "456", "789")]
    rows.append([button("⌫", "del"), button("0", "0"), button("✖️", "cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def code_text(typed: str, length: int) -> str:
    return (
        "📩 Telegram sizga kirish kodini yubordi.\n"
        "<b>Kodni xabar qilib yozmang</b>, pastdagi tugmalar bilan tering:\n\n"
        f"<code>{'● ' * len(typed)}{'○ ' * (length - len(typed))}</code>"
    )


async def is_owner(message: Message, user_id: int, admin_id: int | None) -> bool:
    """Akkaunt faqat ADMIN_ID egasiga va faqat shaxsiy chatda boshqariladi."""
    if admin_id is None:
        await message.answer(
            f"Sizning Telegram ID: <code>{user_id}</code>\n"
            "Bot egasi shu raqamni Railway'da <code>ADMIN_ID</code> o‘zgaruvchisiga qo‘yishi kerak."
        )
        return False
    if user_id != admin_id or message.chat.type != "private":
        await message.answer("Bu buyruq faqat bot egasi uchun.")
        return False
    return True


async def _delete_secret(message: Message) -> None:
    try:
        await message.delete()
    except Exception:
        await message.answer("⚠️ Yuqoridagi xabarni o‘zingiz o‘chirib tashlang.")


def error_text(exc: Exception) -> str:
    if isinstance(exc, errors.FloodWaitError):
        return f"Telegram {exc.seconds} soniya kutishni so‘rayapti."
    known = {
        errors.ApiIdInvalidError: "API ID yoki API hash noto‘g‘ri.",
        errors.PhoneNumberInvalidError: "Telefon raqami noto‘g‘ri.",
        errors.PhoneCodeInvalidError: "Kod noto‘g‘ri.",
        errors.PhoneCodeExpiredError: "Kod eskirgan.",
        errors.PasswordHashInvalidError: "Parol noto‘g‘ri.",
    }
    for kind, text in known.items():
        if isinstance(exc, kind):
            return text
    logger.warning("Ulashda xatolik: %s", type(exc).__name__)
    return "Ulab bo‘lmadi."


CONNECTED_TEXT = (
    "✅ Akkaunt ulandi.\n\n"
    "Endi kanallarning <code>@username</code>larini yuboring."
)


@router.message(Command("connect"))
async def cmd_connect(message: Message, state: FSMContext, account: AccountManager, admin_id: int | None) -> None:
    await state.clear()
    if not message.from_user or not await is_owner(message, message.from_user.id, admin_id):
        return
    if account.service:
        await message.answer("Akkaunt allaqachon ulangan. Uzish: /disconnect")
        return
    if account.get("api_id") and account.get("api_hash"):
        await state.set_state(ConnectStates.phone)
        await message.answer("📱 Telefon raqamingizni yozing (masalan: +998901234567).\nBekor qilish: /cancel")
        return
    await state.set_state(ConnectStates.api_id)
    await message.answer(
        "1) my.telegram.org saytiga kiring → <b>API development tools</b>.\n"
        "2) <b>api_id</b> raqamini shu yerga yozing.\nBekor qilish: /cancel"
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext, account: AccountManager, admin_id: int | None) -> None:
    await state.clear()
    if message.from_user and message.from_user.id == admin_id:
        await account.cancel()
    await message.answer("Bekor qilindi.")


@router.message(Command("disconnect"))
async def cmd_disconnect(message: Message, state: FSMContext, account: AccountManager, admin_id: int | None) -> None:
    await state.clear()
    if not message.from_user or not await is_owner(message, message.from_user.id, admin_id):
        return
    try:
        done = await account.disconnect_account()
    except Exception as exc:
        logger.warning("Akkauntdan chiqishda xatolik: %s", type(exc).__name__)
        await message.answer("Telegram → Sozlamalar → Qurilmalar bo‘limidan sessiyani o‘chiring.")
        return
    await message.answer("Akkaunt uzildi." if done else "Akkaunt ulanmagan.")


# Faqat @username yoki t.me havolalaridan iborat xabar
CHANNEL_ITEM = r"(?:@[A-Za-z]\w{3,31}|(?:https?://)?t\.me/(?:\+|joinchat/)?[\w-]+/?)"
CHANNEL_LIST = re.compile(rf"\s*{CHANNEL_ITEM}(?:[\s,;]+{CHANNEL_ITEM})*[\s,;]*")


async def _add_channels(message: Message, account: AccountManager, raw: str) -> None:
    total = account.add_channels(raw)
    note = "Qo‘shilib bormoqda, biroz vaqt oladi." if account.service else "Akkauntni /connect bilan ulang."
    await message.answer(f"✅ Saqlandi. Ro‘yxatda {total} ta kanal. {note}\nRo‘yxat: /channels")


def _is_channel_list(message: Message, admin_id: int | None) -> bool:
    return bool(
        message.from_user
        and message.from_user.id == admin_id
        and message.chat.type == "private"
        and CHANNEL_LIST.fullmatch(message.text or "")
    )


@router.message(StateFilter(None), _is_channel_list)
async def sent_channels(message: Message, account: AccountManager) -> None:
    await _add_channels(message, account, message.text or "")


@router.message(Command("channels"))
async def cmd_channels(
    message: Message, command: CommandObject, state: FSMContext, account: AccountManager, admin_id: int | None
) -> None:
    await state.clear()
    if not message.from_user or not await is_owner(message, message.from_user.id, admin_id):
        return
    if command.args:
        if not CHANNEL_LIST.fullmatch(command.args):
            await message.answer("Kanalni @username ko‘rinishida yuboring.")
            return
        await _add_channels(message, account, command.args)
        return
    current = html.escape("\n".join(account.channels())) or "bo‘sh"
    await message.answer(
        f"📢 Kanallar:\n{current}\n\n"
        "Qo‘shish: shunchaki <code>@username</code> yuboring.\n"
        "O‘chirish: <code>/remove @username</code>"
    )


@router.message(Command("remove"))
async def cmd_remove(
    message: Message, command: CommandObject, state: FSMContext, account: AccountManager, admin_id: int | None
) -> None:
    await state.clear()
    if not message.from_user or not await is_owner(message, message.from_user.id, admin_id):
        return
    count = account.remove_channels(command.args or "")
    await message.answer(f"O‘chirildi: {count} ta." if count else "Bunday kanal ro‘yxatda yo‘q.")


async def _save_serper_key(
    message: Message,
    key: str,
    state: FSMContext,
    account: AccountManager,
    market_service: MarketService,
    product_service: ProductService,
) -> None:
    await _delete_secret(message)
    if not await market_service.check_key(key):
        await message.answer("Kalit ishlamadi. Tekshirib qayta yuboring yoki /cancel.")
        await state.set_state(ConnectStates.serper_key)
        return
    await state.clear()
    account.set_serper_key(key)
    market_service.api_key = product_service.serper_api_key = key
    await message.answer("✅ Kalit saqlandi. Market qidiruvi yoqildi: /search")


@router.message(Command("serper"))
async def cmd_serper(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    account: AccountManager,
    admin_id: int | None,
    market_service: MarketService,
    product_service: ProductService,
) -> None:
    await state.clear()
    if not message.from_user or not await is_owner(message, message.from_user.id, admin_id):
        return
    if command.args:
        await _save_serper_key(message, command.args.strip(), state, account, market_service, product_service)
        return
    await state.set_state(ConnectStates.serper_key)
    await message.answer(
        "serper.dev saytida ro‘yxatdan o‘ting → <b>API Keys</b> → kalitni nusxalab shu yerga yuboring.\n"
        "Bekor qilish: /cancel"
    )


@router.message(ConnectStates.serper_key, TEXT)
async def got_serper_key(
    message: Message,
    state: FSMContext,
    account: AccountManager,
    market_service: MarketService,
    product_service: ProductService,
) -> None:
    await _save_serper_key(message, (message.text or "").strip(), state, account, market_service, product_service)


@router.message(ConnectStates.api_id, TEXT)
async def got_api_id(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    await _delete_secret(message)
    if not value.isdigit():
        await message.answer("api_id faqat raqamlardan iborat. Qayta yozing.")
        return
    await state.update_data(api_id=value)
    await state.set_state(ConnectStates.api_hash)
    await message.answer("Endi <b>api_hash</b> ni yozing.")


@router.message(ConnectStates.api_hash, TEXT)
async def got_api_hash(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    await _delete_secret(message)
    if not re.fullmatch(r"[0-9a-fA-F]{32}", value):
        await message.answer("api_hash 32 ta belgidan iborat bo‘ladi. Qayta yozing.")
        return
    await state.update_data(api_hash=value)
    await state.set_state(ConnectStates.phone)
    await message.answer("📱 Telefon raqamingizni yozing (masalan: +998901234567).")


@router.message(ConnectStates.phone, TEXT)
async def got_phone(message: Message, state: FSMContext, account: AccountManager) -> None:
    phone = re.sub(r"[^\d+]", "", message.text or "")
    await _delete_secret(message)
    data = await state.get_data()
    try:
        length = await account.send_code(
            int(data.get("api_id") or account.get("api_id")),
            data.get("api_hash") or account.get("api_hash"),
            phone,
        )
    except Exception as exc:
        await state.clear()
        await message.answer(f"{error_text(exc)} Qaytadan: /connect")
        return
    await state.set_state(ConnectStates.code)
    await state.update_data(code="", length=length)
    await message.answer(code_text("", length), reply_markup=code_keyboard())


@router.message(ConnectStates.code, TEXT)
async def typed_code(message: Message, state: FSMContext, account: AccountManager) -> None:
    await _delete_secret(message)
    await state.clear()
    await account.cancel()
    await message.answer("Yozib yuborilgan kodni Telegram bekor qiladi. /connect bilan qayta boshlang.")


@router.callback_query(ConnectStates.code, F.data.startswith("code:"))
async def pressed_code(
    callback: CallbackQuery, state: FSMContext, account: AccountManager, admin_id: int | None
) -> None:
    await callback.answer()
    message = callback.message
    if not message or callback.from_user.id != admin_id:
        return
    key = (callback.data or "").split(":", 1)[1]
    if key == "cancel":
        await state.clear()
        await account.cancel()
        await message.edit_text("Bekor qilindi.")
        return
    data = await state.get_data()
    code, length = data.get("code", ""), data.get("length", 5)
    new_code = code[:-1] if key == "del" else code + key
    if new_code == code:
        return
    if len(new_code) < length:
        await state.update_data(code=new_code)
        await message.edit_text(code_text(new_code, length), reply_markup=code_keyboard())
        return

    await state.update_data(code="")
    try:
        connected = await account.sign_in(new_code)
    except errors.PhoneCodeInvalidError:
        await message.edit_text("Kod noto‘g‘ri.\n\n" + code_text("", length), reply_markup=code_keyboard())
        return
    except Exception as exc:
        await state.clear()
        await account.cancel()
        await message.edit_text(f"{error_text(exc)} Qaytadan: /connect")
        return
    if connected:
        await state.clear()
        await message.edit_text(CONNECTED_TEXT)
    else:
        await state.set_state(ConnectStates.password)
        await message.edit_text("🔐 Ikki bosqichli tasdiqlash parolini yozing. Xabar darhol o‘chiriladi.")


@router.message(ConnectStates.password, TEXT)
async def got_password(message: Message, state: FSMContext, account: AccountManager) -> None:
    password = message.text or ""
    await _delete_secret(message)
    try:
        await account.sign_in_password(password)
    except errors.PasswordHashInvalidError:
        await message.answer("Parol noto‘g‘ri. Qayta yozing yoki /cancel.")
        return
    except Exception as exc:
        await state.clear()
        await account.cancel()
        await message.answer(f"{error_text(exc)} Qaytadan: /connect")
        return
    await state.clear()
    await message.answer(CONNECTED_TEXT)
