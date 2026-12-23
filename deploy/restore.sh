#!/usr/bin/env bash
# Відновлення бази з копії — звичайної (.dump) або зашифрованої з Telegram (.dump.enc, пароль BACKUP_PASSWORD у .env).
# Файл має лежати в папці backups.
#   bash deploy/restore.sh backups/db_ДАТА.dump.enc
# Копію спершу розгортаємо в окрему базу: якщо файл зіпсований чи пароль не той, магазин лишається як був.
set -eu
yes=; [ "${1:-}" != --yes ] || { yes=1; shift; }
[ $# = 1 ] || { echo "Як запускати: bash deploy/restore.sh backups/db_ДАТА.dump"; exit 2; }
cd "$(dirname "$0")/.."
name=$(basename "$1")
[ -f "backups/$name" ] || { echo "Немає файла backups/$name"; exit 2; }
compose() { docker compose -f docker-compose.prod.yml "$@"; }

if [ -z "$yes" ]; then
  echo "База магазину стане такою, як у $name. Замовлення, зроблені після цієї копії, зникнуть."
  read -r -p "Напишіть «так», щоб продовжити: " answer
  [ "$answer" = "так" ] || { echo "Нічого не змінено."; exit 1; }
fi

echo "1/3 Перевіряю копію…"
compose exec -T backup sh -eu -s "$name" <<'SH'
file=/backups/$1
trap 'rm -f /tmp/restore.dump' EXIT
case "$1" in
  *.enc) openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:BACKUP_PASSWORD -in "$file" -out /tmp/restore.dump ||
           { echo "Не вдалося розшифрувати: перевірте BACKUP_PASSWORD у .env"; exit 1; } ;;
  *) cp "$file" /tmp/restore.dump ;;
esac
psql -q -h db -U shop -d postgres -v ON_ERROR_STOP=1 -c 'DROP DATABASE IF EXISTS shop_restore' -c 'CREATE DATABASE shop_restore'
pg_restore -h db -U shop -d shop_restore --exit-on-error /tmp/restore.dump ||
  { psql -q -h db -U shop -d postgres -c 'DROP DATABASE shop_restore'; echo "Копія зіпсована. Магазин не змінено."; exit 1; }
SH

echo "2/3 Зберігаю теперішню базу про всяк випадок…"
compose stop backend
trap 'compose start backend' EXIT
compose exec -T backup sh /backup.sh once

echo "3/3 Підміняю базу…"
compose exec -T backup sh -eu -s <<'SH'
psql -q -h db -U shop -d postgres -v ON_ERROR_STOP=1 \
  -c 'DROP DATABASE shop WITH (FORCE)' -c 'ALTER DATABASE shop_restore RENAME TO shop'
SH
trap - EXIT
compose up -d --wait --wait-timeout 240 backend
echo "Готово: магазин працює на базі з $name."
