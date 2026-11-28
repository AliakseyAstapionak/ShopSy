from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ENV_FILE = Path(__file__).resolve().parent.parent / '.env'

class URLSettings(BaseSettings):
    USERS_URL: str
    CATALOG_URL: str
    NOTIFICATIONS_URL: str

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')


urlsettings = URLSettings()
class DBSettings(BaseSettings):
    DB_USER: str
    DB_PASS: str
    DB_HOST: str
    DB_PORT: int
    DB_NAME: str

    @property
    def DB_URL(self) -> str:
        return f'postgresql+asyncpg://{self.DB_USER}:{self.DB_PASS}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}'

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')

dbsettings = DBSettings()

class JWTSettings(BaseSettings):
    JWT_SECRET_KEY: str

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')

jwtsettings = JWTSettings()


class RabbitMQSettings(BaseSettings):
    RABBIT_URL: str

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')

rabbitmqsettings = RabbitMQSettings()


class RedisSettings(BaseSettings):
    REDIS_HOST: str
    REDIS_PORT: int

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')


redissettings = RedisSettings()


class MailSettings(BaseSettings):
    SMTP_HOST: str
    SMTP_PORT: int
    SMTP_USER: str
    SMTP_PASSWORD: str
    SMTP_FROM: str
    APP_NAME: str = 'Marketplace'   # подставляется в тему и текст писем
    # куда ведёт ссылка из письма о сбросе пароля: {FRONTEND_URL}/reset_password?token=...
    FRONTEND_URL: str = 'http://localhost:8000'

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')

mailsettings = MailSettings()


ACCESS_TOKEN_EXPIRE_SECONDS = 3600
JWT_SECRET_KEY = jwtsettings.JWT_SECRET_KEY
ALGORITHM = "HS256"

# ---------- коды подтверждения (почта / 2FA) ----------
REGISTRATION_CODE_TTL = 600     # сколько живёт код при регистрации, сек
TWO_FA_CODE_TTL = 300           # сколько живёт код 2FA при входе, сек
EMAIL_CHANGE_CODE_TTL = 600     # сколько живёт код при смене почты, сек
CODE_ATTEMPTS = 5               # сколько раз можно ошибиться в коде
CODE_RESEND_COOLDOWN = 60       # пауза между отправками кода, сек
PASSWORD_RESET_TTL = 900        # сколько живёт ссылка сброса пароля, сек
