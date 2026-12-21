"""LiqPay: кодування даних і підпис (API v3).

data      = base64(JSON з параметрами)
signature = base64(sha1(private_key + data + private_key))
Документація: https://www.liqpay.ua/doc/api/internet_acquiring/checkout
"""

import base64
import hashlib
import hmac
import json
import secrets

CHECKOUT_URL = "https://www.liqpay.ua/api/3/checkout"


def encode(params: dict) -> str:
    return base64.b64encode(json.dumps(params, ensure_ascii=False).encode()).decode()


def decode(data: str) -> dict:
    return json.loads(base64.b64decode(data))


def sign(data: str, private_key: str) -> str:
    return base64.b64encode(hashlib.sha1((private_key + data + private_key).encode()).digest()).decode()


def verify(data: str, signature: str, private_key: str) -> bool:
    return hmac.compare_digest(sign(data, private_key), signature)


def make_order_id(order_number: str) -> str:
    """Ідентифікатор спроби оплати для LiqPay: «10001-a1b2c3».

    LiqPay не приймає повторно той самий order_id, тому кожна спроба отримує новий.
    """
    return f"{order_number}-{secrets.token_hex(3)}"


def order_number_from(liqpay_order_id: str) -> str:
    return liqpay_order_id.split("-", 1)[0]
