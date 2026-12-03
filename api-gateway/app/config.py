from pathlib import Path
from typing import Dict, Literal, Set
from pydantic_settings import BaseSettings, SettingsConfigDict
import re

ENV_FILE = Path(__file__).resolve().parent.parent / '.env'


class URLSettings(BaseSettings):
    USERS_URL: str
    CATALOG_URL: str  
    NOTIFICATIONS_URL: str
    ORDERS_URL: str
    PAYMENTS_URL: str
    CHAT_URL: str = 'http://shopsy-chat-service:8000'

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')


urlsettings = URLSettings()


ROUTES = {
    # словарь где первой части url apigateway сопостовляется base_url самого сервиса
    "users": urlsettings.USERS_URL,
    "catalog": urlsettings.CATALOG_URL,
    'notifications': urlsettings.NOTIFICATIONS_URL,
    "orders": urlsettings.ORDERS_URL,
    "payments": urlsettings.PAYMENTS_URL,
    "chat": urlsettings.CHAT_URL,

}

UserRole = Literal['public', 'customer', 'provider', 'admin']

AVAILABILITY: Dict[tuple, set[UserRole]] = {
    # Словарь где соответствующему url в apigateway сопоставляются допустимые роли

    # users
    ("POST", "users/login"): {'public'},

    ("POST", "users/registration"): {'public'},
    ("POST", "users/registration/verify_email"): {'public'},               # шаг 2: код из письма
    ("POST", "users/registration/verify_email/resend_code"): {'public'},
    ("POST", "users/registration/as_provider"): {'customer'},

    ("POST", "users/login/2fa"): {'public'},                               # вход с 2FA: код из письма
    ("POST", "users/login/2fa/resend"): {'public'},
    ("POST", "users/forgot_password"): {'public'},
    ("POST", "users/reset_password"): {'public'},

    ("POST", "users/me/email"): {'customer', 'provider', 'admin'},         # смена почты: шаг 1
    ("POST", "users/me/email/confirm"): {'customer', 'provider', 'admin'}, # шаг 2: код
    ("POST", "users/me/email/resend_code"): {'customer', 'provider', 'admin'},
    ("POST", "users/me/2fa/enable"): {'customer', 'provider', 'admin'},
    ("POST", "users/me/2fa/disable"): {'customer', 'provider', 'admin'},

    ("POST", "users/logout"): {'customer', 'provider', 'admin'},

    ("GET", "users/me/avatar"): {'customer', 'provider', 'admin'},
    ("PUT", "users/me/avatar"): {'customer', 'provider', 'admin'},
    ("DELETE", "users/me/avatar"): {'customer', 'provider', 'admin'},

    ("GET", "users/me"): {'customer', 'provider', 'admin'},
    ("GET", "users/me/settings"): {'customer', 'provider', 'admin'},
    ("PATCH", "users/me"): {'customer', 'provider', 'admin'},                 # имя, почта (почта — по паролю)
    ("PATCH", "users/me/settings"): {'customer', 'provider', 'admin'},
    ("PATCH", "users/me/provider"): {'provider', 'admin'},                    # данные магазина
    ("POST", "users/me/password"): {'customer', 'provider', 'admin'},

    # catalog
    ("POST", "catalog"): {'provider', 'admin'},
    ("GET", 'catalog'): {'public'},
    ("GET", "catalog/categories"): {'public'},                       # словарь категорий
    ("GET", "catalog/my_archive"): {'provider', 'admin'},
    ("GET", "catalog/my_favourites"): {'customer', 'provider', 'admin'},

    # notifications
    ("GET", 'notifications'): {'admin'},
    ("GET", 'notifications/my'): {'customer', 'provider', 'admin'},
    ("POST", 'notifications/my/read_all'): {'customer', 'provider', 'admin'},   # прочитать все мои

    # orders
    ("GET", "orders/basket"): {'customer', 'provider', 'admin'},      # показать корзину
    ("PUT", "orders/basket"): {'customer', 'provider', 'admin'},      # добавить позицию
    ("DELETE", "orders/basket"): {'customer', 'provider', 'admin'},   # очистить корзину

    ("POST", "orders/order"): {'customer', 'provider', 'admin'},          # оформить заказ
    ("GET", "orders/order"): {'customer', 'provider', 'admin'},           # список моих заказов
    ("GET", "orders/seller/stats"): {'provider', 'admin'},               # статистика продаж продавца

    # chat (WebSocket: /gateway/chat/ws — отдельный обработчик в main.py)
    ("GET", "chat/conversations"): {'customer', 'provider', 'admin'},    # мои диалоги
    ("POST", "chat/conversations"): {'customer', 'provider', 'admin'},   # начать диалог по товару
}

PATTERN_AVAILABILITY: Dict[tuple, set[UserRole]] = {
    # media

    # users/media/avatars/{name}
    ("GET", r"users/media/avatars/[^/]+"): {'public'},

    ("GET", r"^/?users/\d+$"): {"public"},
    ("GET", r"^/?users/\d+/avatar$"): {"public"},

    ("GET", r"^/?catalog/\d+$"): {"public"},
    ("GET", r"^/?catalog/media/products/[^/]+$"): {"public"},
    ("PATCH", r"^/?catalog/\d+/stock$"): {"provider", "admin"},             # продавец меняет количество товара
    ("POST", r"^/?catalog/\d+/photos$"): {"provider", "admin"},
    ("DELETE", r"^/?catalog/\d+/photos/\d+$"): {"provider", "admin"},
    ("PUT", r"^/?catalog/\d+/toggle_favourite$"): {"customer", 'provider', 'admin'},
    ("PUT", r"^/?catalog/\d+/toggle_archive$"): {"customer", 'provider', 'admin'},

    # отзывы и рейтинг: читать может любой, писать — вошедший (покупку проверяет catalog-service через orders)
    ("GET", r"^/?catalog/\d+/reviews$"): {"public"},
    ("POST", r"^/?catalog/\d+/reviews$"): {"customer", 'provider', 'admin'},
    ("PUT", r"^/?catalog/\d+/reviews$"): {"customer", 'provider', 'admin'},
    ("DELETE", r"^/?catalog/\d+/reviews$"): {"customer", 'provider', 'admin'},

    ("DELETE", r"^/?orders/basket/\d+$"): {"customer", 'provider', 'admin'},
    ("GET", r"^/?orders/order/\d+$"): {"customer", 'provider', 'admin'},

    # notifications: отметить одно уведомление прочитанным (сервис проверяет, что оно своё)
    ("PATCH", r"^/?notifications/\d+/read$"): {"customer", 'provider', 'admin'},

    ("GET", r"^/?chat/conversations/\d+$"): {"customer", 'provider', 'admin'},
    ("GET", r"^/?chat/conversations/\d+/messages$"): {"customer", 'provider', 'admin'},
    ("POST", r"^/?chat/conversations/\d+/messages$"): {"customer", 'provider', 'admin'},
    ("POST", r"^/?chat/conversations/\d+/read$"): {"customer", 'provider', 'admin'},

    # payments: платёж по номеру заказа (для кнопки «Оплатить» на странице заказа), чужие платежи сервис не отдаёт
    ("GET", r"^/?payments/order/\d+$"): {"customer", 'provider', 'admin'},

    # payments: ссылка на оплату открывается по токену, который знает только владелец заказа
    ("GET", r"^/?payments/pay/[^/]+$"): {"public"},
    ("GET", r"^/?payments/pay/[^/]+/info$"): {"public"},
    ("POST", r"^/?payments/pay/[^/]+/confirm$"): {"public"},
}

def get_roles(route_key: tuple[str, str]) -> set[UserRole]:
    method, full_path = route_key

    for (rule_method, pattern), roles in PATTERN_AVAILABILITY.items():
        if rule_method == method and re.fullmatch(pattern, full_path):
            return roles         

    return AVAILABILITY.get(route_key, set())


class JWTSettings(BaseSettings):
    JWT_SECRET_KEY: str

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra='ignore')


jwtsettings = JWTSettings()