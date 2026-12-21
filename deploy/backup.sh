#!/bin/sh
# Раз на добу: копія бази (pg_dump) і архів фото. Зберігаємо KEEP_DAYS днів.
set -eu
while true; do
  stamp=$(date +%Y-%m-%d_%H%M)
  if pg_dump -h db -U shop -d shop -Fc -f "/backups/db_$stamp.dump.tmp"; then
    mv "/backups/db_$stamp.dump.tmp" "/backups/db_$stamp.dump"
    echo "$(date) копія бази: db_$stamp.dump"
  else
    echo "$(date) ПОМИЛКА копії бази" >&2
    rm -f "/backups/db_$stamp.dump.tmp"
  fi
  tar -czf "/backups/media_$stamp.tar.gz" -C /media . && echo "$(date) архів фото: media_$stamp.tar.gz"
  find /backups -name 'db_*.dump' -mtime +"$KEEP_DAYS" -delete
  find /backups -name 'media_*.tar.gz' -mtime +7 -delete
  sleep 86400
done
