"""Каталог постачальника Vivat (cc.vivat.in.ua): знаходимо товар за артикулом і беремо його фото.

Сайт відкритий без входу. Пошук нечіткий (за «DC25-160» показує й інші DC25-...),
тому беремо лише рядок з точно таким артикулом. На сторінці товару фото 800×800.
"""

import html
import re

import httpx2

from app.config import settings

# Підміняється в тестах (httpx2.MockTransport).
transport: httpx2.AsyncBaseTransport | None = None

PER_PAGE = 80
_ROW = re.compile(r'data-attr-product="(\d+)"')
_SKU = re.compile(r"<th>\s*Артикул\s*</th>\s*<td>\s*([^<]+?)\s*</td>", re.IGNORECASE)
_FULL_IMAGE = re.compile(r'href="(/images/800x800/[^"]+\.(?:jpe?g|png|webp))"', re.IGNORECASE)


class VivatUnavailable(Exception):
    """Сайт Vivat не відповідає — спробуємо пізніше, товар не позначаємо як «не знайдено»."""


def client(transport_override: httpx2.AsyncBaseTransport | None = None) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(
        base_url=settings.vivat_url,
        transport=transport_override or transport,
        timeout=20,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (shop photo import)"},
    )


def parse_search(page: str, sku: str) -> str | None:
    """Адреса сторінки товару з точно таким артикулом (без різниці великі/малі літери)."""
    wanted = sku.strip().casefold()
    chunks = _ROW.split(page)  # [перед рядками, id, рядок, id, рядок, ...]
    for product_id, row in zip(chunks[1::2], chunks[2::2]):
        match = _SKU.search(row)
        if match and html.unescape(match.group(1)).strip().casefold() == wanted:
            return f"{settings.vivat_url}/product/{product_id}"
    return None


def parse_images(page: str, base: str) -> list[str]:
    urls: list[str] = []
    for path in _FULL_IMAGE.findall(page):
        url = base + html.unescape(path)
        if url not in urls:
            urls.append(url)
    return urls


async def _get(http: httpx2.AsyncClient, url: str, **kw) -> httpx2.Response:
    try:
        response = await http.get(url, **kw)
    except httpx2.HTTPError as e:
        raise VivatUnavailable(str(e)) from e
    if response.status_code >= 500 or response.status_code == 429:
        raise VivatUnavailable(f"HTTP {response.status_code}")
    return response


async def find_images(http: httpx2.AsyncClient, sku: str) -> list[str]:
    """Адреси фото товару на Vivat; [] — товару з таким артикулом там немає."""
    response = await _get(http, "/filter", params={"search": sku.strip(), "perPage": PER_PAGE})
    if response.status_code != 200:  # пошук є завжди: інша відповідь — нас не пустили, а не «товару немає»
        raise VivatUnavailable(f"HTTP {response.status_code}")
    product_url = parse_search(response.text, sku)
    if product_url is None:
        return []
    response = await _get(http, product_url)
    if response.status_code != 200:
        return []
    return parse_images(response.text, settings.vivat_url)


async def download(http: httpx2.AsyncClient, url: str) -> bytes | None:
    response = await _get(http, url)
    return response.content if response.status_code == 200 else None
