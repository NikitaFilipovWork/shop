"""Готовність до продакшену: суворі налаштування, захист від перебору пароля й спаму замовленнями."""

import pytest

from app.config import Settings, production_problems, settings
from app.ratelimit import RateLimiter
from tests.test_admin import admin_client, login  # noqa: F401
from tests.test_orders import kite, order_payload  # noqa: F401

GOOD = dict(
    environment="production",
    secret_key="x" * 40,
    admin_password="Very-Long-Pass-123",
    site_url="https://shop.example.ua",
    api_url="https://shop.example.ua",
    mono_token="token",
)


def test_production_settings_ok():
    assert production_problems(Settings(**GOOD)) == []


@pytest.mark.parametrize(
    ("override", "word"),
    [
        ({"secret_key": "dev-secret-change-me"}, "SECRET_KEY"),
        ({"secret_key": "short"}, "SECRET_KEY"),
        ({"admin_password": ""}, "ADMIN_PASSWORD"),
        ({"admin_password": "admin"}, "ADMIN_PASSWORD"),
        ({"site_url": "http://shop.example.ua"}, "SITE_URL"),
        ({"api_url": "http://localhost:8000"}, "API_URL"),
        ({"mono_token": "", "payment_provider": "mono", "cash_on_delivery": False}, "MONO_TOKEN"),
        ({"payment_provider": "liqpay", "liqpay_sandbox": True, "liqpay_private_key": "k", "liqpay_public_key": "p"}, "LIQPAY_SANDBOX"),
        ({"debug": True}, "DEBUG"),
    ],
)
def test_production_settings_problems(override, word):
    problems = production_problems(Settings(**(GOOD | override)))
    assert any(word in p for p in problems), problems


def test_dev_has_no_checks():
    assert production_problems(Settings(environment="dev")) == []


def test_rate_limiter_window():
    now = [1000.0]
    limiter = RateLimiter(limit=3, window=60, clock=lambda: now[0])
    assert [limiter.hit("ip") for _ in range(4)] == [True, True, True, False]
    assert limiter.hit("other") is True
    now[0] += 61
    assert limiter.hit("ip") is True


async def test_admin_login_bruteforce_blocked(admin_client):
    for _ in range(5):
        r = await login(admin_client, password="wrong")
        assert r.status_code == 400
    r = await login(admin_client)  # навіть правильний пароль — зачекайте
    assert r.status_code == 429
    assert "Забагато спроб" in r.text


async def test_order_spam_blocked(client, kite):
    blue = kite.variants[0]
    codes = [
        (await client.post("/api/orders", json=order_payload([{"variant_id": blue.id, "qty": 1}]))).status_code
        for _ in range(21)
    ]
    assert codes[:2] == [201, 201]
    assert codes[-1] == 429


async def test_session_cookie_secure_in_production():
    from app.admin import session_cookie_options

    assert session_cookie_options(Settings(**GOOD))["https_only"] is True
    assert session_cookie_options(Settings(environment="dev"))["https_only"] is False


async def test_admin_login_with_cyrillic_does_not_crash(admin_client, monkeypatch):
    """Менеджер забув перемкнути розкладку: це «невірний пароль», а не помилка сервера."""
    r = await login(admin_client, password="фвьшт")
    assert r.status_code == 400

    monkeypatch.setattr(settings, "admin_password", "Дуже-Довгий-Пароль-1")
    r = await login(admin_client, password="Дуже-Довгий-Пароль-1")
    assert r.status_code == 302


def test_site_does_not_depend_on_foreign_servers():
    """Шрифти лежать у нас: сайт не чекає на чужі сервери, а політика безпеки їх і не дозволяє."""
    from pathlib import Path

    frontend = Path(__file__).parents[2] / "frontend"
    for name in ("index.html", "nginx.conf"):
        text = (frontend / name).read_text()
        assert "googleapis" not in text and "gstatic" not in text, name


def test_survives_database_restart():
    """Після перезапуску бази (оновлення, перезавантаження) старі з'єднання перевіряємо, а не падаємо з 500."""
    from app.db import engine

    assert engine.pool._pre_ping is True


# ---------- запуск на комп'ютері власника (Windows, Docker Desktop) ----------


def _repo(path: str) -> str:
    from pathlib import Path

    return (Path(__file__).parents[2] / path).read_text()


def test_windows_line_endings_do_not_break_start():
    """Git на Windows міняє кінці рядків: start.sh з \\r падав на «set -e», і магазин не піднімався."""
    assert "eol=lf" in _repo(".gitattributes")
    assert r"sed -i 's/\r$//' start.sh" in _repo("backend/Dockerfile")


def test_local_docker_reads_keys_from_backend_env():
    """Ключі власник вписує в backend/.env — локальний Docker має брати їх звідти, а не затирати порожніми."""
    compose = _repo("docker-compose.yml")
    assert "path: ./backend/.env" in compose and "required: false" in compose
    for key in ("MONO_TOKEN", "LIQPAY_PRIVATE_KEY", "TELEGRAM_BOT_TOKEN", "SMTP_PASSWORD"):
        assert f"{key}:" not in compose, key


def test_local_database_port():
    """Порт бази відкрито лише для цього комп'ютера і не 5432: його часто займає інша програма."""
    assert '"127.0.0.1:${DB_PORT:-5433}:5432"' in _repo("docker-compose.yml")
    assert "localhost:5433" in _repo("backend/.env.example")
