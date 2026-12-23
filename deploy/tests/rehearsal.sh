#!/usr/bin/env bash
# Репетиція запуску: справжній docker-compose.prod.yml з HTTPS у тимчасовій папці, на порожньому «сервері».
#   bash deploy/tests/rehearsal.sh        (потрібні вільні порти 80 і 443; нічого поза тимчасовою папкою не змінює)
set -u
cd "$(dirname "$0")/../.." || exit 1
TMP=$(mktemp -d); SITE=shop.internal
export COMPOSE_PROJECT_NAME=shop-rehearsal COMPOSE_FILE=docker-compose.prod.yml
git ls-files -co --exclude-standard -z | tar --null -T - -cf - 2>/dev/null | tar -xf - -C "$TMP"
cd "$TMP" || exit 1
export MSYS_NO_PATHCONV=1  # Git Bash на Windows псує шляхи всередині контейнерів
fails=0
cleanup() { docker compose down -v --rmi local > /dev/null 2>&1; cd /; docker run --rm -v "$(cygpath -m "$TMP" 2>/dev/null || echo "$TMP"):/t" postgres:17 rm -rf /t/backups; rm -rf "$TMP"; }
trap cleanup EXIT
ok() { if eval "$2" > /dev/null 2>&1; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
web() { curl -sk -m 20 --resolve "$SITE:443:127.0.0.1" --resolve "$SITE:80:127.0.0.1" --resolve "www.$SITE:443:127.0.0.1" "$@"; }
sql() { docker compose exec -T db psql -U shop -d shop -Atc "$1" | tr -d '\r'; }

rand() { openssl rand -hex 24; }
PASS=$(rand)
sed -e "s/^DOMAIN=.*/DOMAIN=$SITE/" -e "s/^DB_PASSWORD=.*/DB_PASSWORD=$(rand)/" -e "s/^SECRET_KEY=.*/SECRET_KEY=$(rand)/" \
  -e "s/^ADMIN_PASSWORD=.*/ADMIN_PASSWORD=$PASS/" -e "s/^BACKUP_PASSWORD=.*/BACKUP_PASSWORD=$(rand)/" deploy/env.prod.example > .env

start=$SECONDS
docker compose up -d --build --wait --wait-timeout 240 > up.log 2>&1 || { tail -30 up.log; docker compose logs --tail 40; exit 1; }
echo "Запуск з нуля: $((SECONDS - start)) с"
for _ in $(seq 20); do web -f -o /dev/null "https://$SITE/" && break; sleep 1; done

ok "сайт відкривається по https" 'web -f "https://$SITE/" | grep -q "<title>store"'
ok "http веде на https" 'web -o /dev/null -w "%{redirect_url}" "http://$SITE/" | grep -q "^https://$SITE/"'
ok "www веде на головну адресу" 'web -o /dev/null -w "%{redirect_url}" "https://www.$SITE/cart" | grep -qx "https://$SITE/cart"'
ok "база відповідає" 'web -f "https://$SITE/api/health/db"'
ok "пошуковики бачать справжній домен" 'web -f "https://$SITE/robots.txt" | grep -q "https://$SITE/sitemap.xml"'
ok "опис API сховано" '[ "$(web -o /dev/null -w "%{http_code}" "https://$SITE/openapi.json")" != 200 ] || ! web "https://$SITE/openapi.json" | grep -q "\"openapi\""'
ok "база назовні не відкрита" '[ -z "$(docker compose port db 5432 2>/dev/null | grep -v ":0$")" ]'
ok "бекенд назовні не відкритий" '[ -z "$(docker compose port backend 8000 2>/dev/null | grep -v ":0$")" ]'
ok "сервер працює не від root" '[ "$(docker compose exec -T backend sh -c "grep ^Uid /proc/[0-9]*/status 2>/dev/null | grep -c \"Uid:.1000\"")" -ge 1 ]'
ok "тестових товарів немає" '[ "$(sql "select count(*) from products")" = 0 ]'
web -c jar -o /dev/null -d "username=admin&password=$PASS" "https://$SITE/admin/login"
ok "вхід в адмінку" 'web -f -b jar "https://$SITE/admin/orders" | grep -qi "Замовлення"'
ok "cookie входу лише для https" 'grep -v "^# " jar | awk "{print \$4}" | grep -q TRUE'

# Покупка: товар → замовлення з оплатою при отриманні → залишок зменшився.
sql "insert into products(name,name_search,slug,description,is_published,is_featured,specs) values ('Репетиція','репетиція','rehearsal','',true,false,'[]')" 
sql "insert into variants(product_id,price,stock) select id,100,3 from products where slug='rehearsal'"
VID=$(sql "select id from variants limit 1")
printf '{"customer":{"name":"Тест Репетиція","phone":"+380501112233"},"delivery":{"method":"pickup"},"payment_method":"cod","items":[{"variant_id":%s,"qty":1}]}' "$VID" > order.json
ORDER=$(web -X POST -H 'Content-Type: application/json' --data-binary @order.json "https://$SITE/api/orders")
ok "замовлення оформлюється" '[ "$(sql "select count(*) from orders")" = 1 ]' ; [ "$(sql "select count(*) from orders")" = 1 ] || echo "     $ORDER"
ok "залишок зменшився" '[ "$(sql "select stock from variants")" = 2 ]'

# Копія бази й відновлення, ніби сервер втратили.
ok "копія бази робиться" 'docker compose exec -T backup sh /backup.sh once'
ENC=$(ls -t backups/db_*.dump.enc 2>/dev/null | head -1)
ok "є зашифрована копія" '[ -s "$ENC" ]'
ok "телефону покупця в ній не видно" '[ -s "$ENC" ] && [ "$(head -c 8 "$ENC")" = "Salted__" ] && ! grep -aq "380501112233" "$ENC"'
ok "сайт бачить копії (для Telegram)" 'docker compose exec -T backend python -c "from app import backups; assert backups._newest(\"db_*.dump.enc\")"'
sql "delete from order_items; " ; sql "delete from orders"; sql "create table zayva(id int)"
echo "зіпсована копія" > backups/db_broken.dump
ok "зіпсовану копію не приймає" '! bash deploy/restore.sh --yes backups/db_broken.dump'
ok "і сайт після цього працює на старій базі" '[ "$(sql "select count(*) from products")" = 1 ] && web -f "https://$SITE/api/health/db"'
ok "відновлення із зашифрованої копії" 'bash deploy/restore.sh --yes "$ENC"'
ok "замовлення повернулось" '[ "$(sql "select count(*) from orders")" = 1 ]'
ok "зайвого в базі не лишилось" '[ -z "$(sql "select to_regclass('"'"'zayva'"'"')")" ]'
ok "сайт після відновлення працює" 'web -f "https://$SITE/api/products" | grep -q rehearsal'

# Окремий ліміт на кожного покупця: сервер бачить справжню адресу, а підробити її заголовком не можна.
web -o /dev/null -H "X-Forwarded-For: 6.6.6.6" "https://$SITE/api/categories"
ok "адресу покупця не підробити" '! docker compose logs backend | grep -q "6\.6\.6\.6"'
[ "$fails" = 0 ] && echo "Усе гаразд за $((SECONDS - start)) с" || { echo "Помилок: $fails"; docker compose logs --tail 25 backend backup; exit 1; }
