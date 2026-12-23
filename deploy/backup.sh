#!/bin/sh
# Раз на добу: копія бази (pg_dump) і архів фото. Зберігаємо KEEP_DAYS днів.
# Є BACKUP_PASSWORD — поруч кладемо зашифровану копію: її сайт надсилає в Telegram (backend/app/backups.py).
#   sh /backup.sh once — одна копія бази просто зараз (перед оновленням чи відновленням)
set -eu

dump() {
  stamp=$(date +%Y-%m-%d_%H%M%S)
  file="/backups/db_$stamp.dump"
  if ! pg_dump -h db -U shop -d shop -Fc -f "$file.tmp"; then
    echo "$(date) ПОМИЛКА копії бази" >&2
    rm -f "$file.tmp"
    return 1
  fi
  mv "$file.tmp" "$file"
  echo "$(date) копія бази: db_$stamp.dump"
  [ -n "${BACKUP_PASSWORD:-}" ] || return 0
  if openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass env:BACKUP_PASSWORD -in "$file" -out "$file.enc.tmp"; then
    mv "$file.enc.tmp" "$file.enc"
  else
    echo "$(date) ПОМИЛКА шифрування копії" >&2
    rm -f "$file.enc.tmp"
    return 1
  fi
}

if [ "${1:-}" = once ]; then
  dump
  exit
fi

while true; do
  # Старі прибираємо лише після вдалої нової: якщо копії перестали робитися, останні лишаються.
  if dump; then
    find /backups \( -name 'db_*.dump' -o -name 'db_*.dump.enc' \) -mtime +"$KEEP_DAYS" -delete
  fi
  stamp=$(date +%Y-%m-%d_%H%M)
  if tar -czf "/backups/media_$stamp.tar.gz.tmp" -C /media .; then
    mv "/backups/media_$stamp.tar.gz.tmp" "/backups/media_$stamp.tar.gz"
    echo "$(date) архів фото: media_$stamp.tar.gz"
    find /backups -name 'media_*.tar.gz' -mtime +7 -delete
  else
    rm -f "/backups/media_$stamp.tar.gz.tmp"
  fi
  sleep 86400
done
