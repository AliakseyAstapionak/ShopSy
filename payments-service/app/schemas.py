import re
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator, EmailStr
from datetime import datetime

from app.models import PaymentStatusEnum


class PaymentInfoResponse(BaseModel):
    order_id: int
    amount: Decimal
    currency: str
    status: PaymentStatusEnum
    expires_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaymentByOrderResponse(PaymentInfoResponse):
    pay_token: str


class PaymentConfirmResponse(BaseModel):
    order_id: int
    status: PaymentStatusEnum
    already_paid: bool
    message: str
