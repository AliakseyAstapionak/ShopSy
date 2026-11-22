from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path
import dotenv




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


ACCESS_TOKEN_EXPIRE_SECONDS = 3600
JWT_SECRET_KEY = jwtsettings.JWT_SECRET_KEY  
ALGORITHM = "HS256"