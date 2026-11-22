from app.models import NotificationTypeEnum
from app.events_handler import on_user_logged_in, on_product_created, on_registrate_as_provider

EVENT_HANDLER={
    NotificationTypeEnum.USER_LOGGED_IN.value: on_user_logged_in,
    NotificationTypeEnum.PRODUCT_CREATED.value: on_product_created,
    NotificationTypeEnum.REGISTRATE_AS_PROViDER.value: on_registrate_as_provider
}

