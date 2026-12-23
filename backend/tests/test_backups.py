"""Копія бази поза сервером: зашифрований файл іде в Telegram, а якщо копій немає — сигнал."""

import os
import time

import httpx2
import pytest

from app import backups, dashboard, telegram
from app.config import settings

HOUR = 3600


@pytest.fixture
def tg(monkeypatch):
    calls = []

    def handler(request):
        calls.append((request.url.path.rsplit("/", 1)[1], request.content))
        return httpx2.Response(calls_status[0], json={"ok": True})

    calls_status = [200]
    monkeypatch.setattr(telegram, "transport", httpx2.MockTransport(handler))
    monkeypatch.setattr(settings, "telegram_bot_token", "t")
    monkeypatch.setattr(settings, "telegram_chat_id", "1")
    calls_ok = lambda status: calls_status.__setitem__(0, status)  # noqa: E731
    return calls, calls_ok


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "backups_dir", str(tmp_path))
    return tmp_path


def put(folder, name, hours_ago=0.0, content=b"secret-bytes"):
    path = folder / name
    path.write_bytes(content)
    at = time.time() - hours_ago * HOUR
    os.utime(path, (at, at))
    return path


async def test_newest_encrypted_copy_is_sent_once(folder, tg):
    calls, _ = tg
    put(folder, "db_2026-12-22_0100.dump.enc", 24)
    put(folder, "db_2026-12-23_0100.dump.enc", 1, b"newest-copy")
    put(folder, "db_2026-12-23_0100.dump", 1, b"plain-with-phones")
    watch = backups.Watch()
    assert await watch.run() == 1
    assert await watch.run() == 0
    assert [c[0] for c in calls] == ["sendDocument"]
    assert b"newest-copy" in calls[0][1] and b"plain-with-phones" not in calls[0][1]


async def test_plain_copy_never_leaves_the_server(folder, tg):
    calls, _ = tg
    put(folder, "db_2026-12-23_0100.dump", 1)
    await backups.Watch().run()
    assert calls == []


async def test_failed_sending_is_retried(folder, tg):
    calls, status = tg
    put(folder, "db_1.dump.enc", 1)
    put(folder, "db_1.dump", 1)
    watch = backups.Watch()
    status(500)
    assert await watch.run() == 0
    status(200)
    assert await watch.run() == 1


async def test_too_big_copy_is_reported_not_lost_silently(folder, tg, monkeypatch):
    calls, _ = tg
    monkeypatch.setattr(backups, "MAX_BYTES", 5)
    put(folder, "db_1.dump", 1)
    put(folder, "db_1.dump.enc", 1)
    watch = backups.Watch()
    await watch.run()
    await watch.run()
    assert [c[0] for c in calls] == ["sendMessage"]


@pytest.mark.parametrize("hours_ago", [30, None])
async def test_missing_copies_raise_alarm_once_a_day(folder, tg, hours_ago):
    calls, _ = tg
    if hours_ago:
        put(folder, "db_1.dump", hours_ago)
    clock = [time.time()]
    watch = backups.Watch(clock=lambda: clock[0])
    await watch.run()
    assert calls == []  # сервер щойно стартував: перша копія ще робиться
    clock[0] += 3 * HOUR
    await watch.run()
    await watch.run()
    assert [c[0] for c in calls] == ["sendMessage"]
    clock[0] += 25 * HOUR
    await watch.run()
    assert len(calls) == 2


async def test_switched_off_without_folder(tg, monkeypatch):
    monkeypatch.setattr(settings, "backups_dir", "")
    assert await backups.Watch().run() == 0
    assert tg[0] == []


def test_home_shows_if_copies_leave_the_server(folder, monkeypatch):
    def check():
        return next((c for c in dashboard.setup_checks() if c.name == "Копії бази поза сервером"), None)

    monkeypatch.setattr(settings, "telegram_bot_token", "t")
    monkeypatch.setattr(settings, "telegram_chat_id", "1")
    assert check().ok is False
    put(folder, "db_1.dump.enc")
    assert check().ok is True
    monkeypatch.setattr(settings, "backups_dir", "")
    assert check() is None  # тестовий сайт: копій немає й не має бути
