# Магазин канцелярии

План проекта: [PLAN.md](PLAN.md).

```
backend/    FastAPI + SQLAlchemy (async) + Alembic
frontend/   React + TypeScript (Vite)
docker-compose.yml   весь магазин в Docker (база, API, сайт)
```

## Быстрый запуск: всё в Docker (посмотреть и потыкать)

Нужен только Docker Desktop (запущенный). В папке проекта:

```powershell
docker compose up --build
```

Первый раз сборка займёт несколько минут. Потом:

- Сайт: http://localhost:8080
- Админка: http://localhost:8080/admin — логин `admin`, пароль `admin` (только для своего компьютера!)
- Тестовые товары добавляются сами.

Остановить: `Ctrl+C` или `docker compose down`. Данные базы сохраняются между запусками;
стереть всё и начать с нуля: `docker compose down -v`.

Онлайн-оплата в таком запуске выключена (нет токена monobank): кнопка «Оплатити» покажет
«Онлайн-оплата тимчасово недоступна». Нова Пошта работает, если есть интернет.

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

## Импорт остатков из Торгсофта

Админка → «Імпорт залишків». Файл: Excel-отчёт «Стан складу» (.xlsx) или `TSGoods.trs` / .csv.
Нужны колонки «Залишок» (или «Кількість») и «Код товару» / «Артикул» / «Штрихкод».
Сначала «Перевірити» (ничего не сохраняется), потом «Застосувати».
Новые товары появляются скрытыми — включите им «Продавати на сайті».

## Товары на сайт: данные с Vivat и публикация

- **Автоматически с Vivat.** После «Застосувати» в импорте магазин в фоне ищет новые товары на cc.vivat.in.ua
  по артикулу и берёт фото (до 12), название, бренд, категорию (по группе Vivat), характеристики и видео.
  Рекламный текст описания и цены не берутся. Заполняется только пустое: правки менеджера не меняются.
  Итог — Админка → «Дані з Vivat», там же «Шукати ще раз». Отключить: `VIVAT_PHOTOS=false`.
- **«Додати на сайт».** Список скрытых товаров: готовые (фото + цена + остаток) уже отмечены — достаточно
  одной кнопки. Остальные показаны с причиной, их можно отметить самому; без цены добавить нельзя.
- Категории без опубликованных товаров на сайте не показываются.
- **Вручную.** Товар → «Фото товару»: загрузить JPG/PNG/WebP с компьютера (можно к цвету), порядок, удаление.
  Первое фото — главное в каталоге.
- Файлы лежат в папке `MEDIA_DIR` (в Docker — том `media`), на сайте адрес `/media/...`.

## Оплата: monobank (основной) или LiqPay (запасной)

Сервис выбирается одной настройкой `PAYMENT_PROVIDER` в `backend/.env`: `mono` или `liqpay`.
Пока ключ выбранного сервиса пустой, кнопка оплаты показывает «Онлайн-оплата тимчасово недоступна».
Название сервиса на страницах сайта — в `frontend/src/config.ts` (`PAYMENT`), поменять вместе с настройкой.

**monobank** (`PAYMENT_PROVIDER=mono`):
- `MONO_TOKEN` — тестовый токен с https://api.monobank.ua/ (деньги не списываются)
  или боевой из кабинета https://web.monobank.ua.
- Сайт создаёт счёт, покупатель платит на странице monobank, результат приходит вебхуком
  на `API_URL/api/payments/mono/webhook`. Подпись вебхука (ECDSA) проверяется ключом monobank.
- В счёт передаётся состав заказа (`basketOrder`): он нужен, если чеки будет выдавать ПРРО monobank.

**LiqPay** (`PAYMENT_PROVIDER=liqpay`):
- `LIQPAY_PUBLIC_KEY`, `LIQPAY_PRIVATE_KEY` — кабинет LiqPay → Налаштування → API.
- `LIQPAY_SANDBOX=true` — тестовый режим, деньги не списываются. На запуске — `false`.

Общее:
- `SITE_URL` — адрес сайта, куда сервис вернёт покупателя.
- `API_URL` — адрес API, куда сервис пришлёт результат оплаты. Должен быть доступен из интернета.

## Уведомления в Telegram

1. В Telegram: @BotFather → `/newbot` → токен в `TELEGRAM_BOT_TOKEN`.
2. Создайте группу для заказов и добавьте в неё бота.
3. `chat_id` группы (начинается с `-100…`) — в `TELEGRAM_CHAT_ID`. Узнать можно через @RawDataBot.

Пока токен пустой, уведомления выключены. Приходят: новый заказ, оплата, проблемы с оплатой.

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

## API заказов и оплаты

- `POST /api/orders` — оформить заказ
- `GET /api/orders/{token}` — заказ по секретной ссылке (с `payment_status`)
- `POST /api/orders/{token}/payment` — начать оплату: `{"kind": "redirect", "url"}` (monobank)
  или `{"kind": "form", "action", "data", "signature"}` (LiqPay)
- `POST /api/payments/mono/webhook` — сюда monobank шлёт изменения статуса счёта
- `POST /api/payments/liqpay/callback` — сюда LiqPay шлёт результат оплаты

## Миграции

После изменения моделей в `backend/app/models/`:

```powershell
uv run alembic revision --autogenerate -m "описание"
uv run alembic upgrade head
```
