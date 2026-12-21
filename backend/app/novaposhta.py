"""Клієнт API Нової Пошти: пошук міст і відділень/поштоматів.

Документація: https://developers.novaposhta.ua/ (модель AddressGeneral).
Для пошуку міст і відділень ключ не обов'язковий, але з ключем ліміти вищі —
задається в .env як NP_API_KEY.
"""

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
    def __init__(self, api_key: str, transport: httpx2.AsyncBaseTransport | None = None, timeout: float = 10):
        self.api_key = api_key
        self.transport = transport
        self.timeout = timeout

    async def _call(self, method: str, props: dict) -> list[dict]:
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


def get_np_client() -> NovaPoshtaClient:
    return NovaPoshtaClient(api_key=settings.np_api_key)
