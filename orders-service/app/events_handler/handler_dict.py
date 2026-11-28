from app.models import PaymentEventTypeEnum
from app.events_handler import on_payment_succeeded, on_payment_expired

EVENT_HANDLER={
    PaymentEventTypeEnum.PAYMENT_SUCCEEDED.value: on_payment_succeeded,
    PaymentEventTypeEnum.PAYMENT_EXPIRED.value: on_payment_expired,
}
