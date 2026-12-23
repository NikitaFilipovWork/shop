"""Копії бази: сервер щодня складає їх у папку (deploy/backup.sh), а ми відправляємо зашифровану в Telegram.

Якщо сервер зникне разом із копіями на ньому, остання лишиться в чаті. Незашифровані копії (телефони й адреси
покупців) із сервера не виходять ніколи. Як відновити — deploy/restore.sh і docs/DEPLOY.md.
"""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path

from app import telegram
from app.config import settings

HOUR = 3600
MAX_BYTES = 49 * 1024 * 1024  # Telegram приймає від бота файли до 50 МБ
STALE = 26 * HOUR  # копія щодня; із запасом
GRACE = 2 * HOUR  # після запуску сервера перша копія ще робиться


def _newest(pattern: str) -> Path | None:
    files = Path(settings.backups_dir).glob(pattern)
    return max(files, key=lambda p: p.stat().st_mtime, default=None)


def leaves_server() -> bool:
    return bool(settings.telegram_bot_token and settings.telegram_chat_id and _newest("db_*.dump.enc"))


class Watch:
    """Пам'ятає, що вже надіслано. Після перезапуску сервера остання копія прийде ще раз — це не шкодить."""

    def __init__(self, clock: Callable[[], float] = time.time):
        self.clock = clock
        self.started = clock()
        self.sent: str | None = None
        self.alarmed_at: float | None = None

    async def run(self) -> int:
        if not settings.backups_dir:
            return 0
        await self._alarm_if_stale()
        copy = _newest("db_*.dump.enc")
        if copy is None or copy.name == self.sent:
            return 0
        if copy.stat().st_size > MAX_BYTES:
            text = f"⚠️ Копія бази {copy.name} завелика для Telegram. Завантажте її з сервера самі."
            if await telegram.notify(text):
                self.sent = copy.name
            return 0
        content = await asyncio.to_thread(copy.read_bytes)
        if not await telegram.send_file(copy.name, content, "Копія бази магазину (зашифрована). Не видаляйте останні."):
            return 0
        self.sent = copy.name
        return 1

    async def _alarm_if_stale(self) -> None:
        now = self.clock()
        newest = _newest("db_*.dump")
        fresh = newest is not None and now - newest.stat().st_mtime < STALE
        recently = self.alarmed_at is not None and now - self.alarmed_at < 24 * HOUR
        if fresh or recently or now - self.started < GRACE:
            return
        if await telegram.notify("⚠️ <b>Немає свіжої копії бази магазину.</b> Перевірте сервер: можливо, скінчилося місце на диску."):
            self.alarmed_at = now


watch = Watch()
