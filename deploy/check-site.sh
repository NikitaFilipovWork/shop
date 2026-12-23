#!/usr/bin/env bash
# Чи працює сайт. Запускає GitHub (.github/workflows/site-check.yml), тож помітить і повну втрату сервера.
#   check-site.sh https://домен [success|failure — чим закінчилась минула перевірка]
set -u
URL=${1%/} BEFORE=${2:-success}

alive() { curl -fsS -m 20 -o /dev/null "$URL/" && curl -fsS -m 20 -o /dev/null "$URL/api/health/db"; }

notify() {
  echo "$1"
  [ -n "${TELEGRAM_BOT_TOKEN:-}" ] && [ -n "${TELEGRAM_CHAT_ID:-}" ] || return 0
  printf 'url = "https://api.telegram.org/bot%s/sendMessage"\n' "$TELEGRAM_BOT_TOKEN" |
    curl -sS -m 20 -o /dev/null -K - --data-urlencode "chat_id=$TELEGRAM_CHAT_ID" --data-urlencode "text=$1" || true
}

for try in 1 2 3; do
  if alive; then
    [ "$BEFORE" != failure ] || notify "✅ Сайт знову працює: $URL"
    exit 0
  fi
  [ "$try" = 3 ] || sleep "${PAUSE:-40}"
done
[ "$BEFORE" = failure ] || notify "🔴 Сайт не відповідає: $URL"
exit 1
