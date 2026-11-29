from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / '.env'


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


class URLSettings(BaseSettings):
    ORDERS_URL: str
    USERS_URL: str

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')

urlsettings = URLSettings()
