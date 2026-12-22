#!/bin/sh
# Старт контейнера бекенду: права на папку фото → далі все від звичайного користувача (не root).
set -e
mkdir -p "${MEDIA_DIR:-/app/media}"
chown -R app:app "${MEDIA_DIR:-/app/media}"
export HOME=/app
exec setpriv --reuid=app --regid=app --init-groups sh -c '
  alembic upgrade head
  if [ "$SEED" = "1" ]; then python -m app.seed; else python -m app.seed --clean; fi
  exec uvicorn app.main:app --host ${APP_HOST:-0.0.0.0} --port 8000 --proxy-headers --forwarded-allow-ips="*" --no-server-header
'
