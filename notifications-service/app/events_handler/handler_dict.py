from app.models import NotificationTypeEnum
from app.events_handler import (
    on_user_logged_in, on_product_created, on_registrate_as_provider, on_order_created,
    on_payment_created, on_payment_succeeded, on_payment_expired,
)

EVENT_HANDLER={
    NotificationTypeEnum.USER_LOGGED_IN.value: on_user_logged_in,
    NotificationTypeEnum.PRODUCT_CREATED.value: on_product_created,
    NotificationTypeEnum.REGISTRATE_AS_PROViDER.value: on_registrate_as_provider,
    NotificationTypeEnum.ORDER_CREATED.value: on_order_created,
    NotificationTypeEnum.PAYMENT_CREATED.value: on_payment_created,
    NotificationTypeEnum.PAYMENT_SUCCEEDED.value: on_payment_succeeded,
    NotificationTypeEnum.PAYMENT_EXPIRED.value: on_payment_expired,

}

