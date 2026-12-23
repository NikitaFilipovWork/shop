from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки приложения. Читаются из переменных окружения и файла .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Назва магазину для заголовків сторінок і превʼю в месенджерах (має збігатися з frontend/src/config.ts).
    shop_name: str = "store"

    # "production" — справжній сайт в інтернеті: сервер не запуститься зі слабкими налаштуваннями.
    environment: str = "dev"

    database_url: str = "postgresql+asyncpg://shop:shop@localhost:5433/shop"
    # Адреса фронтенда, которым разрешено ходить в API (CORS).
    cors_origins: list[str] = ["http://localhost:5173"]
    debug: bool = False

    # Подпись cookie сессии админки. В продакшене — длинная случайная строка.
    secret_key: str = "dev-secret-change-me"
    # Вход в админку. Пока пароль пустой, войти нельзя.
    admin_username: str = "admin"
    admin_password: str = ""

    # Нова Пошта: ключ з особистого кабінету (Налаштування → Безпека → API-ключ).
    # Для пошуку міст і відділень можна залишити порожнім.
    np_api_key: str = ""

    # Яким сервісом приймати оплату: "liqpay" (основний) або "mono" (monobank, запасний).
    payment_provider: str = "liqpay"
    # monobank: токен з https://web.monobank.ua (або тестовий з https://api.monobank.ua/).
    # Поки токен порожній, оплата через monobank вимкнена.
    mono_token: str = ""
    mono_api_url: str = "https://api.monobank.ua"

    # LiqPay: ключі з кабінету (Налаштування → API). Поки приватний ключ порожній, оплата вимкнена.
    liqpay_public_key: str = ""
    liqpay_private_key: str = ""
    # Тестовий режим: гроші не списуються, LiqPay повертає статус «sandbox».
    liqpay_sandbox: bool = True
    # Адреси сайту й API: сюди LiqPay повертає покупця і надсилає callback.
    site_url: str = "http://localhost:5173"
    api_url: str = "http://localhost:8000"

    # Telegram: сповіщення менеджеру (див. app/telegram.py). Порожній токен = вимкнено.
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Папка з копіями бази на справжньому сервері (див. app/backups.py). Порожньо — копій немає (тест, розробка).
    backups_dir: str = ""

    # Через скільки днів неоплачене замовлення скасовується само (0 — ніколи).
    unpaid_order_days: int = 3

    # Оплата при отриманні. false — лише онлайн.
    cash_on_delivery: bool = True

    # Пошта для листів покупцю (оплату отримано, відправлено з ТТН). Порожній SMTP_HOST = вимкнено.
    smtp_host: str = ""
    smtp_port: int = 465  # 465 — SSL, 587 — STARTTLS
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""  # напр. «store <shop@example.com>»; порожньо — SMTP_USER

    # Папка, де лежать фото товарів (на сайті — /media/...).
    media_dir: str = "media"
    # Хостинг без постійного диска (безкоштовний Render): копії фото тримаємо в базі, звідти вони й повертаються.
    media_in_db: bool = False
    # Тестова версія для показу: закрита від пошуковиків (напис на сайті вмикає VITE_DEMO під час збірки).
    demo: bool = False
    # Каталог постачальника Vivat: звідси підтягуємо фото за артикулом (див. app/vivat.py).
    vivat_url: str = "https://cc.vivat.in.ua"
    # Шукати фото на Vivat автоматично після «Застосувати» в імпорті залишків.
    vivat_photos: bool = True

    @field_validator("database_url")
    @classmethod
    def _async_database_url(cls, url: str) -> str:
        """Хостинги дають адресу postgresql://…?sslmode=require, а нашому драйверу (asyncpg) потрібна інша форма."""
        parts = urlsplit(url)
        if parts.scheme not in ("postgres", "postgresql"):
            return url
        query = [("ssl" if k == "sslmode" else k, v) for k, v in parse_qsl(parts.query) if k != "channel_binding"]
        return urlunsplit(parts._replace(scheme="postgresql+asyncpg", query=urlencode(query)))

    @property
    def online_payment(self) -> bool:
        """Чи вписано ключі обраного платіжного сервісу."""
        if self.payment_provider == "liqpay":
            return bool(self.liqpay_public_key and self.liqpay_private_key)
        return bool(self.mono_token)


DEFAULT_SECRET = "dev-secret-change-me"


def production_problems(s: Settings) -> list[str]:
    """Що не так з налаштуваннями для справжнього сайту. Порожній список — усе гаразд."""
    if s.environment != "production":
        return []
    problems = []
    if s.secret_key == DEFAULT_SECRET or len(s.secret_key) < 32:
        problems.append("SECRET_KEY: потрібен випадковий рядок щонайменше з 32 символів")
    if len(s.admin_password) < 12 or s.admin_password.lower() in {"admin", "password", "admin12345678"}:
        problems.append("ADMIN_PASSWORD: потрібен складний пароль щонайменше з 12 символів")
    for name, url in (("SITE_URL", s.site_url), ("API_URL", s.api_url)):
        if not url.startswith("https://") or "localhost" in url:
            problems.append(f"{name}: має бути адреса сайту з https://")
    # Без ключів банку можна працювати, якщо є оплата при отриманні. Вписали лише один ключ LiqPay — це помилка.
    if s.payment_provider == "mono" and not s.mono_token and not s.cash_on_delivery:
        problems.append("MONO_TOKEN: без токена monobank покупці не зможуть оплатити")
    if s.payment_provider == "liqpay":
        one_key = bool(s.liqpay_public_key) != bool(s.liqpay_private_key)
        if one_key or not (s.online_payment or s.cash_on_delivery):
            problems.append("LIQPAY_PUBLIC_KEY / LIQPAY_PRIVATE_KEY: без ключів оплата не працює")
        if s.liqpay_sandbox and s.online_payment and not s.demo:
            problems.append("LIQPAY_SANDBOX: увімкнено тестовий режим — гроші не списуватимуться")
        test_keys = [k.startswith("sandbox_") for k in (s.liqpay_public_key, s.liqpay_private_key)]
        if any(test_keys) and not s.demo:
            problems.append("LIQPAY_PUBLIC_KEY / LIQPAY_PRIVATE_KEY: це тестові ключі — гроші не надходитимуть")
    # Тестовий сайт не має брати справжні гроші, навіть якщо туди помилково вписали бойові ключі.
    if s.demo and s.online_payment and not (s.payment_provider == "liqpay" and s.liqpay_sandbox and all(test_keys)):
        problems.append("DEMO: на тестовому сайті можна лише тестові ключі LiqPay (sandbox_…) і LIQPAY_SANDBOX=true")
    if s.debug:
        problems.append("DEBUG: вимкніть на справжньому сайті")
    return problems


settings = Settings()
