"""Просте обмеження частоти запитів у пам'яті процесу (один сервер — цього досить).

Захищає вхід в адмінку від перебору пароля й форму замовлення від спаму.
"""

import time
from collections import deque
from collections.abc import Callable

from starlette.requests import Request


class RateLimiter:
    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._hits: dict[str, deque[float]] = {}

    def _recent(self, key: str) -> deque[float]:
        now = self.clock()
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if not hits:
            del self._hits[key]
            hits = self._hits.setdefault(key, deque())
        return hits

    def blocked(self, key: str) -> bool:
        return len(self._recent(key)) >= self.limit

    def hit(self, key: str) -> bool:
        """Рахує спробу. False — ліміт уже вичерпано (спробу не зараховано)."""
        hits = self._recent(key)
        if len(hits) >= self.limit:
            return False
        hits.append(self.clock())
        if len(self._hits) > 10_000:  # не даємо словнику рости безкінечно
            self._hits = {k: v for k, v in self._hits.items() if v}
        return True

    def reset(self) -> None:
        self._hits.clear()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# 5 невдалих входів за 15 хвилин з однієї адреси — далі чекати.
admin_login = RateLimiter(limit=5, window=15 * 60)
# 20 замовлень за 10 хвилин з однієї адреси: мобільні оператори дають одну IP багатьом людям, тож із запасом.
orders = RateLimiter(limit=20, window=10 * 60)
# «Повідомити, коли з'явиться»: щоб через форму не розсилали листи чужим людям.
stock_alerts = RateLimiter(limit=20, window=10 * 60)
# Перевірка рахунку в банку на прохання сторінки замовлення: не частіше ніж раз на 10 секунд на рахунок.
bank_check = RateLimiter(limit=1, window=10)
