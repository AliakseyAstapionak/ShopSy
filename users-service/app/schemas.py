import re
from pydantic import BaseModel, ConfigDict, Field, field_validator, EmailStr
from datetime import datetime
USERNAME_PATTERN = r"^[a-zA-Zа-яА-ЯёЁ0-9_]+$"


def check_password_rules(value: str) -> str:
    if not re.search(r"[A-ZА-ЯЁ]", value):
        raise ValueError("Пароль должен содержать хотя бы одну заглавную букву (A-Z или А-Я)")
    if not re.search(r"\d", value):
        raise ValueError("Пароль должен содержать хотя бы одну цифру (0-9)")
    return value


class RegistrateUserSchema(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=USERNAME_PATTERN)
    email: EmailStr
    password: str = Field(min_length=6)

    @field_validator("email")
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return check_password_rules(value)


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

class MyProfileResponseSchema(BaseModel):
    user_profile_data: UserSchema

class LoginSchema(BaseModel):
    username: str
    password: str

class LoginResponseSchema(BaseModel):
    # если у пользователя включена 2FA: access_token = None, two_fa_required = True,
    # а вход нужно завершить через POST /login/2fa
    access_token: str | None = None
    two_fa_required: bool = False
    msg: str | None = None

class SettingsSchema(BaseModel):
    id: int
    user_id:int
    two_fa_enabled: bool
    show_email: bool

class SettingsResponseSchema(BaseModel):
    settings: SettingsSchema


# ---------- подтверждение почты / 2FA ----------
class VerifyCodeSchema(BaseModel):
    code: str = Field(pattern=r"^\d{6}$", description='6-значный код из письма')


class MessageSchema(BaseModel):
    msg: str


class PasswordConfirmSchema(BaseModel):
    password: str


class ChangeEmailSchema(BaseModel):
    new_email: EmailStr
    current_password: str

    @field_validator("new_email")
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()


class ForgotPasswordSchema(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()


class ResetPasswordSchema(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=6, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return check_password_rules(value)


class AsProviderRegistrationSchema(BaseModel):
    shop_name: str = Field(min_length=3, max_length=100)
    shop_address: str = Field(min_length=3, max_length=100)
    warehouse_address: str = Field(min_length=3, max_length=100)

class AsProviderResponseSchema(BaseModel):
    provider_data: ProviderDataSchema


class UpdateProfileSchema(BaseModel):
    # почта меняется отдельно: POST /me/email + POST /me/email/confirm (с подтверждением кодом)
    model_config = ConfigDict(extra='forbid')

    username: str | None = Field(default=None, min_length=3, max_length=50, pattern=USERNAME_PATTERN)


class UpdateSettingsSchema(BaseModel):
    model_config = ConfigDict(extra='forbid')

    show_email: bool | None = None


class UpdateProviderSchema(BaseModel):
    model_config = ConfigDict(extra='forbid')

    shop_name: str | None = Field(default=None, min_length=3, max_length=100)
    shop_address: str | None = Field(default=None, min_length=3, max_length=100)
    warehouse_address: str | None = Field(default=None, min_length=3, max_length=100)


class ChangePasswordSchema(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return check_password_rules(value)
