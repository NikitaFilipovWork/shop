#!/bin/bash
# Перевірка пакета для Render: збирається, стартує на порожній базі, сайт і адмінка відкриваються.
# Запуск з кореня проєкту:  bash deploy/render/smoke.sh
set -e
PORT=${SMOKE_PORT:-8098}
docker build -q -t shop-render -f deploy/render/Dockerfile .
cleanup() { docker rm -f smoke-app smoke-db >/dev/null 2>&1 || true; docker network rm smoke-net >/dev/null 2>&1 || true; }
cleanup; trap cleanup EXIT
docker network create smoke-net >/dev/null
docker run -d --name smoke-db --network smoke-net -e POSTGRES_USER=shop -e POSTGRES_PASSWORD=shop -e POSTGRES_DB=shop postgres:17 >/dev/null
for _ in $(seq 30); do docker exec smoke-db pg_isready -h 127.0.0.1 -U shop >/dev/null 2>&1 && break; sleep 1; done
docker run -d --name smoke-app --network smoke-net -p "127.0.0.1:$PORT:10000" --memory 512m --cpus "${SMOKE_CPUS:-1}" \
  --cap-drop ALL --security-opt no-new-privileges \
  -e DATABASE_URL=postgresql://shop:shop@smoke-db:5432/shop -e RENDER_EXTERNAL_URL=https://shop-demo.example.com \
  -e SECRET_KEY=smoke-only-secret-smoke-only-secret-1234 -e ADMIN_PASSWORD=smoke-only-password \
  -e ENVIRONMENT=production -e DEMO=true -e MEDIA_IN_DB=true -e SEED="${SMOKE_SEED:-0}" shop-render >/dev/null
START=$SECONDS
for _ in $(seq 120); do
  curl -sf "http://127.0.0.1:$PORT/api/health/db" >/dev/null && break
  [ "$(docker inspect -f "{{.State.Running}}" smoke-app)" = true ] || break
  sleep 1
done
curl -sf "http://127.0.0.1:$PORT/api/health/db" >/dev/null || { docker logs smoke-app; exit 1; }
echo "Стартував за $((SECONDS - START)) с"
for path in catalog admin/login api/categories robots.txt; do curl -sf -o /dev/null "http://127.0.0.1:$PORT/$path" || { echo "Не відкрилось: $path"; docker logs smoke-app; exit 1; }; done
HEAD=$(curl -sf "http://127.0.0.1:$PORT/")
[[ $HEAD == *'content="noindex"'* && $HEAD == *'https://shop-demo.example.com/'* ]] || { echo "Немає заголовків від бекенду"; echo "$HEAD"; exit 1; }
# 3D-кімната віддається стисненою ще під час збірки, інакше телефон качає вдвічі більше.
ROOM=$(docker exec smoke-app sh -c "find / -xdev -name 'room-lo-*.glb' 2>/dev/null | head -1 | xargs -r basename")
[ -n "$ROOM" ] || { echo "Немає файлу 3D-кімнати"; exit 1; }
curl -sf -o /dev/null -D - -H 'Accept-Encoding: gzip' "http://127.0.0.1:$PORT/assets/$ROOM" | grep -qi '^content-encoding: gzip' || { echo "3D-кімната без стиснення"; exit 1; }
docker stats --no-stream --format 'Пам'"'"'ять: {{.MemUsage}}' smoke-app
if [ -n "$SMOKE_KEEP" ]; then trap - EXIT; fi
echo "Усе гаразд"
