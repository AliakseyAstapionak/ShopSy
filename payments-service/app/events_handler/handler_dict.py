from app.models import NotificationTypeEnum
from app.events_handler.orders_hander import on_order_created

EVENT_HANDLER={
    NotificationTypeEnum.ORDER_CREATED.value: on_order_created
}
