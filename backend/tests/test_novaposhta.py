"""Нова Пошта: клієнт API і наші ендпоінти /api/np/*.

Сервер Нової Пошти тут підмінений (MockTransport) — тести не ходять в інтернет.
"""

import json

import httpx2
import pytest

from app.main import app
from app.novaposhta import NovaPoshtaClient, NovaPoshtaError, get_np_client

CITY = {
    "Ref": "city-kyiv",
    "Description": "Київ",
    "AreaDescription": "Київська",
    "SettlementTypeDescription": "місто",
}
WAREHOUSES = [
    {"Ref": "wh-1", "Description": "Відділення №1: вул. Пирогівський шлях, 135", "Number": "1", "CategoryOfWarehouse": "Branch"},
    {"Ref": "pm-5", "Description": "Поштомат №5: вул. Хрещатик, 1", "Number": "5", "CategoryOfWarehouse": "Postomat"},
]


def np_server(handler):
    """Підмінений сервер НП: handler(method, props) -> dict відповіді."""
    seen = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        seen.append(body)
        return httpx2.Response(200, json=handler(body["calledMethod"], body["methodProperties"]))

    return httpx2.MockTransport(respond), seen


def ok(data):
    return {"success": True, "data": data, "errors": [], "warnings": []}


async def test_search_cities():
    transport, seen = np_server(lambda m, p: ok([CITY]))
    client = NovaPoshtaClient(api_key="KEY", transport=transport)

    cities = await client.search_cities("Київ")

    assert [c.model_dump() for c in cities] == [{"ref": "city-kyiv", "name": "Київ", "area": "Київська"}]
    assert seen[0]["apiKey"] == "KEY"
    assert seen[0]["calledMethod"] == "getCities"
    assert seen[0]["methodProperties"]["FindByString"] == "Київ"


async def test_warehouses():
    transport, seen = np_server(lambda m, p: ok(WAREHOUSES))
    client = NovaPoshtaClient(api_key="", transport=transport)

    result = await client.warehouses("city-kyiv", "хрещатик")

    assert [w.model_dump() for w in result] == [
        {"ref": "wh-1", "name": "Відділення №1: вул. Пирогівський шлях, 135", "number": "1", "kind": "branch"},
        {"ref": "pm-5", "name": "Поштомат №5: вул. Хрещатик, 1", "number": "5", "kind": "postomat"},
    ]
    props = seen[0]["methodProperties"]
    assert (seen[0]["calledMethod"], props["CityRef"], props["FindByString"]) == ("getWarehouses", "city-kyiv", "хрещатик")


async def test_api_error_raises():
    transport, _ = np_server(lambda m, p: {"success": False, "data": [], "errors": ["API key expired"]})
    client = NovaPoshtaClient(api_key="", transport=transport)

    with pytest.raises(NovaPoshtaError):
        await client.search_cities("Київ")


async def test_network_error_raises():
    def boom(request):
        raise httpx2.ConnectError("no network")

    client = NovaPoshtaClient(api_key="", transport=httpx2.MockTransport(boom))

    with pytest.raises(NovaPoshtaError):
        await client.search_cities("Київ")


# ---------- Наші ендпоінти ----------


@pytest.fixture
def fake_np():
    transport, seen = np_server(lambda m, p: ok([CITY] if m == "getCities" else WAREHOUSES))
    app.dependency_overrides[get_np_client] = lambda: NovaPoshtaClient(api_key="", transport=transport)
    yield seen
    app.dependency_overrides.pop(get_np_client, None)


async def test_cities_endpoint(client, fake_np):
    r = await client.get("/api/np/cities", params={"q": "Київ"})

    assert r.status_code == 200
    assert r.json() == [{"ref": "city-kyiv", "name": "Київ", "area": "Київська"}]


async def test_cities_endpoint_needs_two_letters(client, fake_np):
    r = await client.get("/api/np/cities", params={"q": "К"})

    assert r.status_code == 422
    assert fake_np == []


async def test_warehouses_endpoint(client, fake_np):
    r = await client.get("/api/np/warehouses", params={"city_ref": "city-kyiv", "q": "1"})

    assert r.status_code == 200
    assert [w["ref"] for w in r.json()] == ["wh-1", "pm-5"]


async def test_np_down_gives_502(client):
    transport, _ = np_server(lambda m, p: {"success": False, "data": [], "errors": ["down"]})
    app.dependency_overrides[get_np_client] = lambda: NovaPoshtaClient(api_key="", transport=transport)
    try:
        r = await client.get("/api/np/cities", params={"q": "Київ"})
    finally:
        app.dependency_overrides.pop(get_np_client, None)

    assert r.status_code == 502
    assert "Нова Пошта" in r.json()["detail"]


def np_city(ref, name, kind, area="Обл."):
    return {"Ref": ref, "Description": name, "AreaDescription": area, "SettlementTypeDescription": kind}


async def test_cities_sorted_big_cities_first():
    """НП повертає міста в алфавітному порядку, і «Київ» губиться серед сіл «Київець»."""
    data = [
        np_city("v1", "Київець", "село"),
        np_city("v2", "Київське", "селище"),
        np_city("c2", "Київська Слобода", "місто"),
        np_city("c1", "Київ", "місто"),
    ]
    transport, _ = np_server(lambda m, p: ok(data))
    client = NovaPoshtaClient(api_key="", transport=transport)

    cities = await client.search_cities("київ")

    assert [c.ref for c in cities] == ["c1", "c2", "v1", "v2"]


async def test_cities_starting_with_query_go_first():
    data = [
        np_city("a", "Велика Біла", "село"),
        np_city("b", "Біла Церква", "місто"),
        np_city("c", "Біле", "село"),
    ]
    transport, _ = np_server(lambda m, p: ok(data))
    client = NovaPoshtaClient(api_key="", transport=transport)

    cities = await client.search_cities("Біл")

    assert [c.ref for c in cities] == ["b", "c", "a"]
