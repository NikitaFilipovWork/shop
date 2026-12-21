# Магазин канцелярии

План проекта: [PLAN.md](PLAN.md).

```
backend/    FastAPI + SQLAlchemy (async) + Alembic
frontend/   React + TypeScript (Vite)
docker-compose.yml   PostgreSQL для разработки
```

## Запуск для разработки

Нужны: Docker Desktop, [uv](https://docs.astral.sh/uv/), Node.js 20+.

**1. База данных** (Docker Desktop должен быть запущен):

```powershell
docker compose up -d db
```

**2. Бэкенд** (в папке `backend`):

```powershell
copy .env.example .env
uv sync
uv run alembic upgrade head
uv run python -m app.seed   # тестові товари (повторний запуск нічого не дублює)
uv run uvicorn app.main:app --reload --reload-dir app
```

API: http://localhost:8000, документация Swagger: http://localhost:8000/docs.

**3. Фронтенд** (в папке `frontend`):

```powershell
npm install
npm run dev
```

Сайт: http://localhost:5173. Запросы `/api/*` проксируются на бэкенд.

## Тесты

```powershell
cd backend
uv run pytest
```

Тесты идут на SQLite в памяти, Docker для них не нужен. Разработка ведётся по TDD:
сначала тест, который падает, потом код.

## Админка

http://localhost:8000/admin — логин и пароль задаются в `backend/.env`
(`ADMIN_USERNAME`, `ADMIN_PASSWORD`). Пока пароль пустой, войти нельзя.

## Тесты фронтенда

```powershell
cd frontend
npm test
```

## API каталога

- `GET /api/categories` — категории
- `GET /api/products` — список: `category`, `q`, `min_price`, `max_price`, `color` (несколько), `brand` (несколько), `in_stock`, `featured`, `sort` (`popular` | `price_asc` | `price_desc` | `new`), `page`, `page_size` (до 60)
- `GET /api/products/filters?category=` — какие бренды, цвета и диапазон цен есть (для фильтров)
- `GET /api/products/{slug}` — карточка товара с вариантами

## Миграции

После изменения моделей в `backend/app/models/`:

```powershell
uv run alembic revision --autogenerate -m "описание"
uv run alembic upgrade head
```
