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



class RabbitMQSettings(BaseSettings):
    RABBIT_URL: str

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')

rabbitmqsettings = RabbitMQSettings()


class URLSettings(BaseSettings):
    CATALOG_URL: str
    USERS_URL: str

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')

urlsettings = URLSettings()


class RedisSettings(BaseSettings):
    REDIS_HOST: str
    REDIS_PORT: int = 6379

    @property
    def REDIS_URL(self) -> str:
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/0"

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')

redissettings = RedisSettings()
