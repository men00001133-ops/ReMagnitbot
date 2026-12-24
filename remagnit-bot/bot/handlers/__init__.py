"""Telegram bot handlerlari."""

from aiogram import Router

from .account import router as account_router
from .face import router as face_router
from .product import router as product_router
from .search import router as search_router
from .start import router as start_router


def get_main_router() -> Router:
    """Barcha handler routerlarini yagona asosiy routerga birlashtiradi."""
    main_router = Router()
    # search_router start_router'dan oldin: "menu:search" tugmasini o'zi ushlaydi
    main_router.include_router(account_router)
    main_router.include_router(search_router)
    main_router.include_router(start_router)
    main_router.include_router(product_router)
    main_router.include_router(face_router)
    return main_router
