"""Пошук фото товару в каталозі постачальника Vivat за артикулом."""

from pathlib import Path

import httpx2
import pytest

from app import vivat

FIXTURES = Path(__file__).parent / "fixtures"
SEARCH = (FIXTURES / "vivat_search.html").read_text(encoding="utf-8")
PRODUCT = (FIXTURES / "vivat_product.html").read_text(encoding="utf-8")
BASE = "https://cc.vivat.in.ua"


def test_search_finds_exact_sku_ignoring_case():
    # Пошук Vivat нечіткий: повертає й схожі артикули. Беремо лише точний збіг.
    assert vivat.parse_search(SEARCH, "DC25-160") == f"{BASE}/product/105329"
    assert vivat.parse_search(SEARCH, " dc25-2705 ") == f"{BASE}/product/104391"
    assert vivat.parse_search(SEARCH, "DC25-16") is None


def test_product_images_full_size_in_order_without_duplicates():
    assert vivat.parse_images(PRODUCT, BASE) == [
        f"{BASE}/images/800x800/image/LKImages/Kite/2025/70390_DC25-160_01.jpg",
        f"{BASE}/images/800x800/image/LKImages/Kite/2025/70390_DC25-160_02.jpg",
    ]


def test_product_info_without_supplier_text_and_price():
    info = vivat.parse_product(PRODUCT, f"{BASE}/product/105329")

    assert (info.name, info.brand, info.group) == ("Ланчбокс DC & Co", "Kite", "Ланчбокси")
    assert info.specs == [{"name": "Вага, г", "value": "190"}, {"name": "Матеріал", "value": "Харчовий пластик"}]
    assert info.video_url == "https://www.youtube.com/watch?v=JMey_GsJAs4"
    assert len(info.images) == 2
    assert info.url == f"{BASE}/product/105329"
    assert "Рекламний" not in repr(info) and "210" not in repr(info)  # чужий текст і ціну не беремо


def test_product_info_when_page_has_almost_nothing():
    info = vivat.parse_product("<html></html>", "u")

    assert (info.name, info.brand, info.group, info.specs, info.video_url, info.images) == (None, None, None, [], None, [])


def fake_vivat(requests: list[str] | None = None, *, status: int = 200):
    def handler(request: httpx2.Request) -> httpx2.Response:
        if requests is not None:
            requests.append(str(request.url))
        if status != 200:
            return httpx2.Response(status)
        if request.url.path == "/filter":
            return httpx2.Response(200, text=SEARCH)
        if request.url.path == "/product/105329":
            return httpx2.Response(200, text=PRODUCT)
        if request.url.path.endswith(".jpg"):
            return httpx2.Response(200, content=b"\xff\xd8\xff" + request.url.path.encode(), headers={"content-type": "image/jpeg"})
        return httpx2.Response(404)

    return httpx2.MockTransport(handler)


async def test_find_product_by_sku():
    requests: list[str] = []
    async with vivat.client(fake_vivat(requests)) as http:
        info = await vivat.find_product(http, "DC25-160")

    assert len(info.images) == 2
    assert "search=DC25-160" in requests[0] and "perPage=80" in requests[0]


async def test_find_product_not_found():
    async with vivat.client(fake_vivat()) as http:
        assert await vivat.find_product(http, "NOPE-1") is None


async def test_download_image():
    async with vivat.client(fake_vivat()) as http:
        content = await vivat.download(http, f"{BASE}/images/800x800/image/LKImages/a.jpg")

    assert content.startswith(b"\xff\xd8\xff")


async def test_vivat_down_raises_unavailable():
    async with vivat.client(fake_vivat(status=503)) as http:
        with pytest.raises(vivat.VivatUnavailable):
            await vivat.find_product(http, "DC25-160")
