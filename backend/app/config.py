from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки приложения. Читаются из переменных окружения и файла .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://shop:shop@localhost:5432/shop"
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

    # Яким сервісом приймати оплату: "mono" (monobank, основний) або "liqpay" (запасний).
    payment_provider: str = "mono"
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

    # Папка, де лежать фото товарів (на сайті — /media/...).
    media_dir: str = "media"
    # Каталог постачальника Vivat: звідси підтягуємо фото за артикулом (див. app/vivat.py).
    vivat_url: str = "https://cc.vivat.in.ua"
    # Шукати фото на Vivat автоматично після «Застосувати» в імпорті залишків.
    vivat_photos: bool = True


settings = Settings()
