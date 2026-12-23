"""Сповіщення менеджеру в Telegram.

Як налаштувати:
1. У Telegram напишіть @BotFather → /newbot → отримаєте токен (TELEGRAM_BOT_TOKEN).
2. Створіть групу для замовлень, додайте туди бота.
3. chat_id групи (TELEGRAM_CHAT_ID) можна дізнатися через @RawDataBot або getUpdates.
Поки токен порожній, сповіщення вимкнені.
"""

import logging

import httpx2

from app.config import settings

log = logging.getLogger(__name__)

API = "https://api.telegram.org"
# Підміняється в тестах (MockTransport).
transport: httpx2.AsyncBaseTransport | None = None


async def notify(text: str) -> bool:
    """Надіслати повідомлення (HTML). Ніколи не кидає помилку: збій Telegram
    не повинен заважати замовленню чи оплаті. Повертає, чи вдалося."""
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return False
    try:
        async with httpx2.AsyncClient(transport=transport, timeout=10) as http:
            r = await http.post(
                f"{API}/bot{settings.telegram_bot_token}/sendMessage",
                json={
                    "chat_id": settings.telegram_chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            r.raise_for_status()
        return True
    except httpx2.HTTPError as e:
        log.warning("Telegram: не вдалося надіслати повідомлення: %s", e)
        return False


async def send_file(name: str, content: bytes, caption: str) -> bool:
    """Надіслати файл без звуку. Як і notify, помилок не кидає."""
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return False
    try:
        async with httpx2.AsyncClient(transport=transport, timeout=120) as http:
            r = await http.post(
                f"{API}/bot{settings.telegram_bot_token}/sendDocument",
                data={"chat_id": settings.telegram_chat_id, "caption": caption, "disable_notification": "true"},
                files={"document": (name, content)},
            )
            r.raise_for_status()
        return True
    except httpx2.HTTPError as e:
        log.warning("Telegram: не вдалося надіслати файл: %s", type(e).__name__)
        return False
