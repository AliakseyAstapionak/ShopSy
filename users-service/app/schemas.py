import re
from pydantic import BaseModel, ConfigDict, Field, field_validator, EmailStr
from datetime import datetime
class RegistrateUserSchema(BaseModel):
    username: str = Field(min_length=3, pattern=r"^[a-zA-Zа-яА-ЯёЁ0-9_]+$")
    email: EmailStr
    password: str = Field(min_length=6)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not re.search(r"[A-ZА-ЯЁ]", value):
            raise ValueError("Пароль должен содержать хотя бы одну заглавную букву (A-Z или А-Я)")
        
        if not re.search(r"\d", value):
            raise ValueError("Пароль должен содержать хотя бы одну цифру (0-9)")
            
        return value


class ProviderDataSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    shop_name: str
    shop_address: str
    warehouse_address: str 

class UserSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    role: str
    provider_data: ProviderDataSchema | None
    created_at: datetime

class UserResponseSchema(BaseModel):
    user: UserSchema

class LoginSchema(BaseModel):
    username: str
    password: str

class LoginResponseSchema(BaseModel):
    access_token: str

class SettingsSchema(BaseModel):
    id: int
    user_id:int
    two_fa_enabled: bool
    show_email: bool

class SettingsResponseSchema(BaseModel):
    settings: SettingsSchema




class AsProviderRegistrationSchema(BaseModel):
    shop_name: str = Field(min_length=3, max_length=100)
    shop_address: str = Field(min_length=3, max_length=100)
    warehouse_address: str = Field(min_length=3, max_length=100)

class AsProviderResponseSchema(BaseModel):
    provider_data: ProviderDataSchema