#!/usr/bin/env bash
# Автооновлення справжнього сайту. Запускає cron на сервері кожні 5 хвилин (див. docs/DEPLOY.md).
# Ставить нову версію з main, лише якщо перевірки GitHub зелені. Спершу — копія бази.
# Нова версія не запустилась — повертає попередню й пише в Telegram.
set -u
REPO=${REPO:-NikitaFilipovWork/shop}

compose() { docker compose -f docker-compose.prod.yml "$@"; }

setting() { sed -n "s/^$1=//p" .env 2>/dev/null | tail -1 | tr -d "\r\"'"; }

notify() {
  echo "$(date '+%F %T') $1"
  local token chat
  token=$(setting TELEGRAM_BOT_TOKEN); chat=$(setting TELEGRAM_CHAT_ID)
  [ -n "$token" ] && [ -n "$chat" ] || return 0
  # Токен передаємо через stdin, щоб його не було видно у списку процесів.
  printf 'url = "https://api.telegram.org/bot%s/sendMessage"\n' "$token" |
    curl -sS -m 20 -o /dev/null -K - --data-urlencode "chat_id=$chat" --data-urlencode "text=$1" || true
}

notify_once() { # не повторювати те саме кожні 5 хвилин
  [ "$(cat .git/shop-told 2>/dev/null)" = "$1" ] || { notify "$2"; echo "$1" > .git/shop-told; }
}

start() { compose up -d --build --wait --wait-timeout 240; }

restart_configs() { # Caddyfile і backup.sh підключені файлами: контейнер бачить нові лише після перестворення
  git diff --quiet "$1" "$2" -- deploy || compose up -d --force-recreate --no-deps caddy backup
}

main() {
  cd "$(dirname "$0")/.." || exit 1
  if command -v flock > /dev/null; then exec 9> .git/shop-update.lock; flock -n 9 || exit 0; fi

  git fetch -q origin main || exit 1
  local old new short result
  old=$(git rev-parse HEAD); new=$(git rev-parse origin/main); short=${new:0:7}
  [ "$old" != "$new" ] || exit 0
  [ "$(cat .git/shop-failed 2>/dev/null)" != "$new" ] || exit 0

  result=$(curl -sS -m 20 "https://api.github.com/repos/$REPO/actions/workflows/tests.yml/runs?head_sha=$new&per_page=1" |
    grep -m1 -oE '"conclusion": *"[a-z_]+"' | cut -d'"' -f4)
  [ "$result" = success ] || exit 0

  if ! git diff --quiet HEAD; then
    notify_once "dirty $new" "⚠️ Магазин не оновлено: на сервері хтось змінив файли вручну (git status)."
    exit 1
  fi
  if ! compose exec -T backup sh /backup.sh once; then
    notify_once "backup $new" "⚠️ Магазин не оновлено: не вдалося зробити копію бази. Перевірте місце на диску."
    exit 1
  fi
  if ! git merge -q --ff-only "$new"; then
    notify_once "merge $new" "⚠️ Магазин не оновлено: версія на сервері розійшлася з GitHub."
    exit 1
  fi

  if start && restart_configs "$old" "$new"; then
    docker image prune -f > /dev/null
    notify "✅ Магазин оновлено: $(git log -1 --format=%s) ($short)"
    exit 0
  fi

  echo "$new" > .git/shop-failed
  compose logs --tail 40 backend
  git reset -q --hard "$old"  # правок на сервері немає — перевірили вище
  if start && restart_configs "$new" "$old"; then
    notify "⚠️ Нова версія магазину ($short) не запустилася, повернули попередню. Сайт працює."
  else
    notify "🔴 Магазин НЕ ПРАЦЮЄ після оновлення $short, і попередня версія не запустилася. Потрібна допомога."
  fi
  exit 1
}

main "$@"  # усе у функції: оновлення змінює і цей файл просто під час роботи
