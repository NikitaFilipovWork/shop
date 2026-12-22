"""Клієнт API Нової Пошти: пошук міст і відділень/поштоматів.

Документація: https://developers.novaposhta.ua/ (модель AddressGeneral).
Для пошуку міст і відділень ключ не обов'язковий, але з ключем ліміти вищі —
задається в .env як NP_API_KEY.
"""

import time
from collections.abc import Callable
from functools import lru_cache
from typing import Literal

import httpx2
from pydantic import BaseModel

from app.config import settings

NP_URL = "https://api.novaposhta.ua/v2.0/json/"


class NovaPoshtaError(Exception):
    pass


class City(BaseModel):
    ref: str
    name: str
    area: str


class Warehouse(BaseModel):
    ref: str
    name: str
    number: str
    kind: Literal["branch", "postomat", "other"]


_KINDS = {"Branch": "branch", "Postomat": "postomat"}


class NovaPoshtaClient:
    """Відповіді тримаємо в пам'яті: міста й відділення змінюються рідко, а шукають їх під час кожного замовлення."""

    FRESH = 60 * 60  # стільки секунд не перепитуємо
    STALE = 24 * 60 * 60  # а якщо НП не відповідає — показуємо й давнішу відповідь
    CACHE_SIZE = 1000

    def __init__(
        self,
        api_key: str,
        transport: httpx2.AsyncBaseTransport | None = None,
        timeout: float = 10,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.api_key = api_key
        self.transport = transport
        self.timeout = timeout
        self.clock = clock
        self._cache: dict[tuple, tuple[float, list[dict]]] = {}

    async def _call(self, method: str, props: dict) -> list[dict]:
        key = (method, *(v.strip().casefold() for v in props.values()))
        saved = self._cache.get(key)
        if saved and self.clock() - saved[0] < self.FRESH:
            return saved[1]
        try:
            data = await self._request(method, props)
        except NovaPoshtaError:
            if saved and self.clock() - saved[0] < self.STALE:
                return saved[1]
            raise
        self._cache.pop(key, None)  # щойно отримане — у кінець черги, найдавніше витісняється першим
        self._cache[key] = (self.clock(), data)
        if len(self._cache) > self.CACHE_SIZE:
            del self._cache[next(iter(self._cache))]
        return data

    async def _request(self, method: str, props: dict) -> list[dict]:
        payload = {"apiKey": self.api_key, "modelName": "AddressGeneral", "calledMethod": method, "methodProperties": props}
        try:
            async with httpx2.AsyncClient(transport=self.transport, timeout=self.timeout) as http:
                r = await http.post(NP_URL, json=payload)
                r.raise_for_status()
                body = r.json()
        except (httpx2.HTTPError, ValueError) as e:
            raise NovaPoshtaError(str(e)) from e
        if not body.get("success"):
            raise NovaPoshtaError("; ".join(map(str, body.get("errors") or ["unknown error"])))
        return body.get("data") or []

    async def search_cities(self, query: str, limit: int = 20) -> list[City]:
        data = await self._call("getCities", {"FindByString": query, "Limit": str(limit), "Page": "1"})
        # НП віддає за алфавітом: «Київ» губиться серед сіл «Київець». Ставимо першими
        # точний збіг, потім назви, що починаються з запиту, і серед них — міста.
        q = query.strip().casefold()

        def rank(c: dict) -> tuple[bool, bool, bool]:
            name = c["Description"].casefold()
            return (name != q, not name.startswith(q), c.get("SettlementTypeDescription") != "місто")

        data = sorted(data, key=rank)
        return [City(ref=c["Ref"], name=c["Description"], area=c.get("AreaDescription", "")) for c in data]

    async def warehouses(self, city_ref: str, query: str = "", limit: int = 50) -> list[Warehouse]:
        data = await self._call(
            "getWarehouses", {"CityRef": city_ref, "FindByString": query, "Limit": str(limit), "Page": "1"}
        )
        return [
            Warehouse(
                ref=w["Ref"],
                name=w["Description"],
                number=str(w.get("Number", "")),
                kind=_KINDS.get(w.get("CategoryOfWarehouse", ""), "other"),
            )
            for w in data
        ]


@lru_cache
def get_np_client() -> NovaPoshtaClient:
    return NovaPoshtaClient(api_key=settings.np_api_key)
