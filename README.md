# Магазин канцелярии

План проекта: [PLAN.md](PLAN.md).

```
backend/    FastAPI + SQLAlchemy (async) + Alembic
frontend/   React + TypeScript (Vite)
docker-compose.yml   весь магазин в Docker (база, API, сайт) — для своего компьютера
docker-compose.prod.yml + deploy/   справжній сайт в інтернеті (HTTPS, бекапи)
```

Запуск в интернете — [docs/DEPLOY.md](docs/DEPLOY.md).

## Быстрый запуск: всё в Docker (посмотреть и потыкать)

Нужен только Docker Desktop (запущенный). В папке проекта:

```powershell
docker compose up --build
```

Первый раз сборка займёт несколько минут. Потом:

- Сайт: http://localhost:8080
- Админка: http://localhost:8080/admin — логин `admin`, пароль `admin` (только для своего компьютера!)
- Товаров сначала нет: загрузите файл в «Імпорт залишків» и нажмите «Показати всі на сайті».
  Нужны пробные товары — `$env:SEED=1` перед запуском; при обычном запуске они удаляются сами.

Остановить: `Ctrl+C` или `docker compose down`. Данные базы сохраняются между запусками;
стереть всё и начать с нуля: `docker compose down -v`.

Пока ключей нет, онлайн-оплата выключена: кнопка «Оплатити» покажет «Онлайн-оплата тимчасово недоступна».
Чтобы включить оплату, почту или Telegram, скопируйте `backend/.env.example` в `backend/.env`, впишите ключи и
снова запустите `docker compose up --build`. Что ещё не подключено, видно на главной странице админки.

Не запускается? Частые причины:
- не запущен Docker Desktop, или он очень старый (нужен Compose 2.24 или новее — обновите Docker Desktop);
- порт 8080 занят другой программой: `$env:WEB_PORT=8090; docker compose up --build` → сайт на http://localhost:8090;
- скачана старая версия: `git pull`.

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
Продажи с сайта, которые ещё не проведены в Торгсофте, импорт вычитает сам. Когда провели продажу в Торгсофте,
отметьте заказ: Замовлення → галочка → «Дії» → «Проведено в Торгсофті».
Если один артикул стоит у нескольких цветов, в файле нужен штрихкод, код товара или цвет — иначе строка попадёт в ошибки.
Новые товары появляются скрытыми. Показать все сразу: Товари → зелёная кнопка «Показати всі на сайті».

## Фото товаров

- **Автоматически с Vivat.** После «Застосувати» в импорте магазин в фоне ищет фото на cc.vivat.in.ua
  по артикулу — для товаров, у которых фото нет и которых ещё не искали (то есть для новых).
  Если поиск прервался (перезапуск, Vivat не отвечал), магазин продолжит его сам в течение 5 минут.
  Итог и список «не найдено» — Админка → «Фото з Vivat»; там же кнопка «Шукати ще раз»
  (она же — «Знайти фото» в списке товаров).
  Товары с фото (с Vivat или загруженными вручную) не трогаются. Отключить: `VIVAT_PHOTOS=false`.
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

## Письма покупателю

Включаются, когда заполнены `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`. Письма: заказ принят (со ссылкой на оплату),
одно напоминание через 20 часов, оплачено, отправлено с ТТН, можно забрать, отменено, «знову в наявності».
Проверить почту и Telegram: главная страница админки → «Надіслати пробні сповіщення».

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
- `GET /api/variants?ids=` — актуальные цены и остатки для корзины
- `POST /api/variants/{id}/notify` — «Повідомити, коли з'явиться»

## API заказов и оплаты

- `POST /api/orders` — оформить заказ
- `GET /api/orders/{token}` — заказ по секретной ссылке (с `payment_status`)
- `POST /api/orders/{token}/payment` — начать оплату (409 с `detail.items`, если товар раскупили): `{"kind": "redirect", "url"}` (monobank)
  или `{"kind": "form", "action", "data", "signature"}` (LiqPay)
- `POST /api/payments/mono/webhook` — сюда monobank шлёт изменения статуса счёта
- `POST /api/payments/liqpay/callback` — сюда LiqPay шлёт результат оплаты

## Миграции

После изменения моделей в `backend/app/models/`:

```powershell
uv run alembic revision --autogenerate -m "описание"
uv run alembic upgrade head
```
