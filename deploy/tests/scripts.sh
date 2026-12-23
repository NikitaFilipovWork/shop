#!/usr/bin/env bash
# Перевірка deploy/update.sh і deploy/check-site.sh із підставними docker і curl: справжній сервер не потрібен.
#   bash deploy/tests/scripts.sh
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
export LOG=$TMP/log CI_RESULT=success UP_FAILS=0 BACKUP_FAILS=0 SITE_CODE=200
fails=0
ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; sed 's/^/     /' "$LOG" "$TMP/out"; fails=$((fails + 1)); fi; }

mkdir "$TMP/bin"
cat > "$TMP/bin/docker" <<'SH'
#!/usr/bin/env bash
echo "docker $*" >> "$LOG"
case "$*" in
  *"up -d --build"*)
    n=$(cat "$LOG.up" 2>/dev/null || echo 0); echo $((n + 1)) > "$LOG.up"; [ "$n" -ge "$UP_FAILS" ] ;;
  *"backup.sh once"*) [ "$BACKUP_FAILS" = 0 ] ;;
esac
SH
cat > "$TMP/bin/curl" <<'SH'
#!/usr/bin/env bash
case "$*" in
  *api.github.com*) echo "{ \"conclusion\": \"$CI_RESULT\" }" ;;
  *"-K -"*) cat > /dev/null; echo "telegram $*" >> "$LOG" ;;
  *) echo "curl $*" >> "$LOG"; [ "$SITE_CODE" = 200 ] ;;
esac
SH
chmod +x "$TMP/bin/"*
export PATH="$TMP/bin:$PATH" GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t

fresh() { # сервер на старій версії, у main — нова
  rm -rf "$TMP/up" "$TMP/srv" "$LOG" "$LOG.up"; : > "$LOG"; : > "$TMP/out"
  git init -q -b main "$TMP/up"; mkdir "$TMP/up/deploy"
  cp "$ROOT/deploy/update.sh" "$TMP/up/deploy/" 2>/dev/null
  git -C "$TMP/up" add -A; git -C "$TMP/up" commit -q --allow-empty -m one
  git clone -q "$TMP/up" "$TMP/srv"
  printf 'TELEGRAM_BOT_TOKEN=tok\nTELEGRAM_CHAT_ID=5\n' > "$TMP/srv/.env"
  OLD=$(git -C "$TMP/srv" rev-parse HEAD)
}
release() { echo "$1" > "$TMP/up/file"; git -C "$TMP/up" add -A; git -C "$TMP/up" commit -q -m "$1"; NEW=$(git -C "$TMP/up" rev-parse HEAD); }
update() { (cd "$TMP/srv" && bash deploy/update.sh) > "$TMP/out" 2>&1; }
at() { [ "$(git -C "$TMP/srv" rev-parse HEAD)" = "$1" ]; }

fresh; update
ok "нової версії немає: нічого не робимо" '[ $? = 0 ] && ! grep -q docker "$LOG" && [ -f "$TMP/srv/deploy/update.sh" ]'

fresh; release two; update
ok "зелена версія: спершу копія бази, потім оновлення" 'at "$NEW" && [ "$(grep -n "backup.sh once" "$LOG" | cut -d: -f1)" -lt "$(grep -n "up -d --build" "$LOG" | cut -d: -f1)" ]'
ok "про оновлення повідомлено" 'grep -q "telegram.*оновлено" "$LOG"'

for state in failure null cancelled; do
  fresh; release two; CI_RESULT=$state update
  ok "перевірки «$state»: лишаємось на старій" 'at "$OLD" && ! grep -q "up -d" "$LOG"'
done

fresh; release two; UP_FAILS=1 update
ok "нова версія не запустилась: повернули стару" 'at "$OLD" && [ "$(grep -c "up -d --build" "$LOG")" = 2 ] && grep -q "telegram.*повернули" "$LOG"'
: > "$LOG"; update
ok "зламану версію вдруге не пробуємо" 'at "$OLD" && ! grep -q docker "$LOG"'
release three; update
ok "виправлена версія ставиться" 'at "$NEW"'

fresh; release two; UP_FAILS=9 update
ok "не працює й стара: тривога" 'grep -q "telegram.*НЕ ПРАЦЮЄ" "$LOG"'

fresh; release two; BACKUP_FAILS=1 update
ok "без копії бази не оновлюємось" 'at "$OLD" && ! grep -q "up -d" "$LOG" && grep -q "telegram" "$LOG"'

fresh; release two; echo "правка на сервері" > "$TMP/srv/deploy/update.sh.local"; echo x >> "$TMP/srv/deploy/update.sh"; update
ok "ручні правки на сервері не затираємо" 'at "$OLD" && grep -q "^x$" "$TMP/srv/deploy/update.sh"'

check() { : > "$LOG"; TELEGRAM_BOT_TOKEN=tok TELEGRAM_CHAT_ID=5 PAUSE=0 bash "$ROOT/deploy/check-site.sh" https://shop.example "$1" > "$TMP/out" 2>&1; }
check success; ok "сайт працює: тиша" '[ $? = 0 ] && ! grep -q telegram "$LOG" && grep -q "api/health/db" "$LOG"'
export SITE_CODE=500
check success; ok "сайт упав: повідомлення й червоний результат" '[ $? != 0 ] && grep -q "telegram.*не відповідає" "$LOG"'
ok "перш ніж бити на сполох, пробуємо тричі" '[ "$(grep -c "^curl" "$LOG")" -ge 3 ]'
check failure; ok "ще лежить: не повторюємось" '[ $? != 0 ] && ! grep -q telegram "$LOG"'
export SITE_CODE=200
check failure; ok "піднявся: повідомляємо" 'grep -q "telegram.*знову працює" "$LOG"'
[ "$fails" = 0 ] && echo "Усе гаразд" || { echo "Помилок: $fails"; exit 1; }
