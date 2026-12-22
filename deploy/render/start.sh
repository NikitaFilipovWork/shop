#!/bin/bash
# Старт на Render: nginx (сайт) і бекенд в одному контейнері. Впаде один — зупиняємось, і Render перезапустить.
set -e
export SITE_URL="${SITE_URL:-$RENDER_EXTERNAL_URL}" API_URL="${API_URL:-$RENDER_EXTERNAL_URL}" APP_HOST=127.0.0.1

# Той самий nginx.conf, що й на своєму сервері; інші лише порт і адреса бекенду (він тут поруч, без DNS Docker).
sed -e "s/listen 80;/listen ${PORT:-10000};/" \
    -e "s/server backend:8000 resolve;/server 127.0.0.1:8000;/" \
    -e "/^resolver /d" -e "/^ *keepalive 0;/d" \
    /etc/nginx/shop.conf.template > /etc/nginx/conf.d/shop.conf
nginx -t

trap 'kill $(jobs -p) 2>/dev/null; wait; exit 0' TERM INT
sh /app/start.sh &
BACKEND=$!
# Сайт відкриваємо лише разом із бекендом: інакше перший відвідувач після сну побачив би помилку замість товарів.
until python -c "import socket; socket.create_connection(('127.0.0.1', 8000), 1)" 2>/dev/null; do
  kill -0 $BACKEND 2>/dev/null || { echo "Бекенд не запустився" >&2; exit 1; }
  sleep 1
done
nginx -g "daemon off;" &
wait -n || true
echo "Один із процесів зупинився — перезапуск" >&2
exit 1
