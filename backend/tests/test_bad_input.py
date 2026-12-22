"""Сміття в запиті — це помилка запиту (4xx), а не сервера (500)."""

import pytest
from sqlalchemy.exc import DataError

from app.services import catalog
from tests.test_orders import order_payload

BIG = 99999999999999


@pytest.mark.parametrize(
    "url",
    [
        f"/api/variants?ids={BIG}",
        f"/api/products?ids={BIG}",
        "/api/products?page=99999999999999999999",
        "/api/products?min_price=1e400",
        "/api/products?max_price=1e400",
    ],
)
async def test_huge_numbers(client, url):
    r = await client.get(url)
    assert r.status_code in (200, 422), url
    if r.status_code == 200:  # ids з адреси чистимо мовчки: «Ви переглядали» просто порожнє
        assert r.json()["items"] == []


async def test_huge_ids_in_bodies(client):
    assert (await client.post("/api/orders", json=order_payload([{"variant_id": BIG, "qty": 1}]))).status_code == 422
    assert (await client.post(f"/api/variants/{BIG}/notify", json={"email": "a@b.co"})).status_code == 422


async def test_text_the_database_rejects(client, monkeypatch):
    """PostgreSQL не приймає нульовий байт у тексті (SQLite у тестах приймає, тому підміняємо)."""

    async def reject(*_args, **_kw):
        raise DataError("SELECT", {}, Exception("invalid byte sequence"))

    monkeypatch.setattr(catalog, "list_products", reject)
    r = await client.get("/api/products", params={"q": "\0"})
    assert r.status_code == 422
    assert "invalid byte" not in r.text  # подробиць бази не показуємо
