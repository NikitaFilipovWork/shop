"""Каталог постачальника Vivat (cc.vivat.in.ua): знаходимо товар за артикулом і беремо його
фото, назву, бренд, групу, характеристики й відео.

Рекламний опис НЕ беремо (чужий текст), ціну — теж: ціни лише наші, з Торгсофту.

Сайт відкритий без входу. Пошук нечіткий (за «DC25-160» показує й інші DC25-...),
тому беремо лише рядок з точно таким артикулом. На сторінці товару фото 800×800.
"""

import html
import re
from dataclasses import dataclass, field

import httpx2

from app.config import settings

# Підміняється в тестах (httpx2.MockTransport).
transport: httpx2.AsyncBaseTransport | None = None

PER_PAGE = 80
_ROW = re.compile(r'data-attr-product="(\d+)"')
_SKU = re.compile(r"<th>\s*Артикул\s*</th>\s*<td>\s*([^<]+?)\s*</td>", re.IGNORECASE)
_FULL_IMAGE = re.compile(r'href="(/images/800x800/[^"]+\.(?:jpe?g|png|webp))"', re.IGNORECASE)
# Рядки «назва: значення» — і в шапці товару, і в характеристиках.
_INFO_ROW = re.compile(r'<div class="col">([^<]*)</div>\s*<div class="col">(.*?)</div>', re.DOTALL)
_BRAND_LOGO = re.compile(r"/logo_([^/\"]+)\.\w+\"", re.IGNORECASE)
# Сіра буква «V» — заставка Vivat замість фото, якого немає.
_PLACEHOLDER = "/clip_800_800."
# Позначки для своїх («Хіт продаж», «Колекція 2026») — покупцю їх не показуємо.
HIDDEN_SPECS = {"статус"}
_VIDEO = re.compile(r'href="https://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})')


@dataclass
class VivatProduct:
    url: str
    name: str | None = None
    brand: str | None = None
    group: str | None = None
    specs: list[dict[str, str]] = field(default_factory=list)  # [{"name": "Вага, г", "value": "790"}]
    video_url: str | None = None
    images: list[str] = field(default_factory=list)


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
        if url not in urls and _PLACEHOLDER not in url:
            urls.append(url)
    return urls


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def _rows(fragment: str) -> list[tuple[str, str]]:
    return [(_text(name).rstrip(":").strip(), value) for name, value in _INFO_ROW.findall(fragment)]


def clean_name(name: str) -> str:
    """Зірочка на початку назви — теж службова позначка Vivat."""
    return name.lstrip("* ")


def parse_product(page: str, url: str) -> VivatProduct:
    head, _, rest = page.partition('id="menu_properties"')
    specs_block = rest.partition('id="menu3"')[0]  # далі — сертифікати
    info = dict(_rows(head))
    logo = _BRAND_LOGO.search(info.get("Торгова марка", ""))
    video = _VIDEO.search(page)
    return VivatProduct(
        url=url,
        name=clean_name(_text(info.get("Найменування товару", ""))) or None,
        brand=(html.unescape(logo.group(1)).replace("_", " ") if logo else None),
        group=_text(info.get("Товарна група", "")) or None,
        specs=[{"name": n, "value": _text(v)} for n, v in _rows(specs_block) if n and _text(v) and n.casefold() not in HIDDEN_SPECS],
        video_url=f"https://www.youtube.com/watch?v={video.group(1)}" if video else None,
        images=parse_images(page, settings.vivat_url),
    )


async def _get(http: httpx2.AsyncClient, url: str, **kw) -> httpx2.Response:
    try:
        response = await http.get(url, **kw)
    except httpx2.HTTPError as e:
        raise VivatUnavailable(str(e)) from e
    if response.status_code >= 500 or response.status_code == 429:
        raise VivatUnavailable(f"HTTP {response.status_code}")
    return response


async def find_product(http: httpx2.AsyncClient, sku: str) -> VivatProduct | None:
    """Дані товару на Vivat; None — товару з таким артикулом там немає."""
    response = await _get(http, "/filter", params={"search": sku.strip(), "perPage": PER_PAGE})
    if response.status_code != 200:  # пошук є завжди: інша відповідь — нас не пустили, а не «товару немає»
        raise VivatUnavailable(f"HTTP {response.status_code}")
    product_url = parse_search(response.text, sku)
    if product_url is None:
        return None
    response = await _get(http, product_url)
    if response.status_code != 200:
        return None
    return parse_product(response.text, product_url)


async def download(http: httpx2.AsyncClient, url: str) -> bytes | None:
    response = await _get(http, url)
    return response.content if response.status_code == 200 else None
