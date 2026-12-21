"""Підпис і кодування даних LiqPay (без мережі)."""

import base64
import hashlib
import json

from app import liqpay

PRIVATE = "sandbox_private_key"


def test_encode_is_base64_json():
    data = liqpay.encode({"version": 3, "amount": 10.5, "description": "Замовлення №10001"})

    decoded = json.loads(base64.b64decode(data))
    assert decoded == {"version": 3, "amount": 10.5, "description": "Замовлення №10001"}


def test_decode_roundtrip():
    params = {"order_id": "10001-ab", "status": "success"}
    assert liqpay.decode(liqpay.encode(params)) == params


def test_signature_matches_liqpay_formula():
    data = liqpay.encode({"order_id": "10001"})

    # Формула з документації LiqPay: base64(sha1(private_key + data + private_key)).
    expected = base64.b64encode(hashlib.sha1((PRIVATE + data + PRIVATE).encode()).digest()).decode()
    assert liqpay.sign(data, PRIVATE) == expected


def test_verify():
    data = liqpay.encode({"order_id": "10001"})
    good = liqpay.sign(data, PRIVATE)

    assert liqpay.verify(data, good, PRIVATE)
    assert not liqpay.verify(data, good, "other_key")
    assert not liqpay.verify(data + "x", good, PRIVATE)
    assert not liqpay.verify(data, "", PRIVATE)


def test_order_id_roundtrip():
    payment_id = liqpay.make_order_id("10001")

    assert payment_id.startswith("10001-")
    assert liqpay.order_number_from(payment_id) == "10001"
    # Кожна спроба оплати — новий order_id для LiqPay (інакше повторна оплата після збою відхиляється).
    assert liqpay.make_order_id("10001") != payment_id
