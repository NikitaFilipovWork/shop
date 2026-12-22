"""Клієнт інтернет-еквайрингу monobank (plata by mono / monopay).

Документація: https://api.monobank.ua/docs/acquiring.html

- Рахунок: POST /api/merchant/invoice/create із заголовком X-Token → {invoiceId, pageUrl}.
- Покупець платить на pageUrl, потім monobank повертає його на redirectUrl.
- Результат приходить вебхуком на webHookUrl. Тіло підписане ECDSA (SHA-256),
  підпис у заголовку X-Sign (base64). Відкритий ключ: GET /api/merchant/pubkey.
"""

import base64
import binascii
import logging

import httpx2
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from app.config import settings

log = logging.getLogger(__name__)

# Підміняється в тестах (httpx2.MockTransport).
transport: httpx2.AsyncBaseTransport | None = None
# Відкритий ключ monobank (PEM). Кешуємо: він змінюється рідко.
_pubkey_cache: bytes | None = None

TIMEOUT = 15


class MonoError(Exception):
    """monobank не відповів або відповів помилкою."""


def _client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(
        base_url=settings.mono_api_url,
        headers={"X-Token": settings.mono_token},
        timeout=TIMEOUT,
        transport=transport,
    )


async def create_invoice(body: dict) -> tuple[str, str]:
    """Створює рахунок. Повертає (invoiceId, pageUrl)."""
    try:
        async with _client() as c:
            r = await c.post("/api/merchant/invoice/create", json=body)
        r.raise_for_status()
        data = r.json()
        return str(data["invoiceId"]), str(data["pageUrl"])
    except (httpx2.HTTPError, ValueError, KeyError) as e:
        log.error("monobank: не вдалося створити рахунок: %r", e)
        raise MonoError(str(e)) from e


async def invoice_status(invoice_id: str, timeout: float = TIMEOUT) -> dict:
    """Стан рахунку: ті самі поля, що й у вебхуку (потрібно, якщо вебхук загубився)."""
    try:
        async with _client() as c:
            r = await c.get("/api/merchant/invoice/status", params={"invoiceId": invoice_id}, timeout=timeout)
        r.raise_for_status()
        data = r.json()
    except (httpx2.HTTPError, ValueError) as e:
        raise MonoError(str(e)) from e
    if not isinstance(data, dict):
        raise MonoError("Очікувався JSON-об'єкт")
    return data


async def _load_pubkey() -> bytes:
    global _pubkey_cache
    async with _client() as c:
        r = await c.get("/api/merchant/pubkey")
    r.raise_for_status()
    _pubkey_cache = base64.b64decode(r.json()["key"])
    return _pubkey_cache


def _check(pem: bytes, body: bytes, signature: bytes) -> bool:
    try:
        key = load_pem_public_key(pem)
        if not isinstance(key, ec.EllipticCurvePublicKey):
            return False
        key.verify(signature, body, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError):
        return False


async def verify(body: bytes, x_sign: str | None) -> bool:
    """Перевіряє підпис вебхука. Якщо ключ змінився — один раз завантажує новий."""
    if not x_sign:
        return False
    try:
        signature = base64.b64decode(x_sign, validate=True)
    except (binascii.Error, ValueError):
        return False
    try:
        if _pubkey_cache is not None and _check(_pubkey_cache, body, signature):
            return True
        return _check(await _load_pubkey(), body, signature)
    except (httpx2.HTTPError, ValueError, KeyError) as e:
        log.error("monobank: не вдалося отримати відкритий ключ: %r", e)
        return False


def kopecks(amount) -> int:
    """Гривні (Decimal) → копійки (int) без похибок float."""
    return int((amount * 100).to_integral_value())
