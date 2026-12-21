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


settings = Settings()
