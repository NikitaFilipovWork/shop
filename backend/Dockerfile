FROM python:3.13-slim
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/venv PATH="/venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
# Секрет «ca» необов'язковий: потрібен лише там, де інтернет іде через проксі з власним сертифікатом.
RUN --mount=type=secret,id=ca,required=false \
    if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca SSL_CERT_FILE=/run/secrets/ca; fi; \
    pip install --no-cache-dir uv && uv sync --frozen --no-dev --no-install-project
COPY . .
# На Windows Git міняє кінці рядків (\r\n) — sh такого скрипта не розуміє.
RUN sed -i 's/\r$//' start.sh
RUN useradd --system --uid 1000 --home /app app
# Сервер «живий», якщо відповідає база (docker ps покаже healthy / unhealthy).
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health/db', timeout=4)"
# При старті: міграції бази, (за бажанням) тестові товари, потім сервер — не від root (див. start.sh).
CMD ["sh", "/app/start.sh"]
