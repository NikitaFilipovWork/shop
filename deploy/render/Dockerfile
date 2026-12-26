# Увесь магазин в одному контейнері — для безкоштовного Render (див. render.yaml, docs/RENDER.md).
# Збірка з кореня проєкту:  docker build -f deploy/render/Dockerfile .
FROM node:22-alpine AS site
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
# Напис «Тестова версія» на кожній сторінці.
ENV VITE_DEMO=1
RUN npm run build && find dist/assets -name '*.glb' -size +1000k -exec gzip -9 -k {} \;

FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends nginx-light && rm -rf /var/lib/apt/lists/* /etc/nginx/sites-enabled/default
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/venv PATH="/venv/bin:$PATH"
COPY backend/pyproject.toml backend/uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev --no-install-project
COPY backend/ .
RUN python -m compileall -q app alembic
COPY --from=site /app/dist /usr/share/nginx/html
COPY frontend/nginx.conf /etc/nginx/shop.conf.template
COPY deploy/render/start.sh /render-start.sh
RUN sed -i 's/\r$//' start.sh /render-start.sh /etc/nginx/shop.conf.template
# Усе працює від звичайного користувача: Render обмежує права root, і root не міг би стежити за бекендом.
RUN useradd --system --uid 1000 --home /app app \
    && sed -i -e '/^user /d' -e 's#^pid .*#pid /tmp/nginx.pid;#' /etc/nginx/nginx.conf \
    && ln -sf /dev/stderr /var/log/nginx/error.log && ln -sf /dev/null /var/log/nginx/access.log \
    && mkdir -p /app/media && chown -R app /app/media /etc/nginx/conf.d /var/lib/nginx /var/log/nginx
USER app
CMD ["bash", "/render-start.sh"]
