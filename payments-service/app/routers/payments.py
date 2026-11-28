import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, get_publisher
from app.models import PaymentModel, PaymentStatusEnum
from app.pay_page import render_pay_page
from app.publish_events import EventPublisher
from app.schemas import PaymentConfirmResponse, PaymentInfoResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pay", tags=["pay"])


async def get_payment_by_token(
    db: AsyncSession, token: str, for_update: bool = False
) -> PaymentModel:
    stmt = select(PaymentModel).where(PaymentModel.pay_token == token)
    if for_update:
        # блокируем строку: второй одновременный запрос (двойной клик) будет ждать первого
        stmt = stmt.with_for_update()
    payment = await db.scalar(stmt)
    if payment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ссылка на оплату недействительна")
    return payment


def get_actual_status(payment: PaymentModel) -> PaymentStatusEnum:
    # фоновой задачи на просрочку пока нет, поэтому считаем актуальный статус сами
    if (
        payment.status == PaymentStatusEnum.pending
        and payment.expires_at <= datetime.now(timezone.utc)
    ):
        return PaymentStatusEnum.expired
    return PaymentStatusEnum(payment.status)


# страница, которую пользователь открывает по ссылке
@router.get("/{token}", response_class=HTMLResponse)
async def get_pay_page(
    token: str,
    db: AsyncSession = Depends(get_db),
):
    payment = await get_payment_by_token(db, token)
    return render_pay_page(
        order_id=payment.order_id,
        amount=payment.amount,
        currency=payment.currency,
        state=get_actual_status(payment),
    )


# то же самое, но JSON (на случай если появится свой фронт)
@router.get("/{token}/info", response_model=PaymentInfoResponse)
async def get_payment_info(
    token: str,
    db: AsyncSession = Depends(get_db),
):
    payment = await get_payment_by_token(db, token)
    info = PaymentInfoResponse.model_validate(payment)
    info.status = get_actual_status(payment)
    return info


# кнопка «Оплатить»
@router.post("/{token}/confirm", response_model=PaymentConfirmResponse)
async def confirm_payment(
    token: str,
    db: AsyncSession = Depends(get_db),
    publisher: EventPublisher = Depends(get_publisher),
):
    payment = await get_payment_by_token(db, token, for_update=True)

    # уже оплачен (в том числе повторный клик): ничего не делаем и не публикуем
    if payment.status == PaymentStatusEnum.succeeded:
        await db.rollback()
        return PaymentConfirmResponse(
            order_id=payment.order_id,
            status=PaymentStatusEnum.succeeded,
            already_paid=True,
            message="Заказ уже оплачен",
        )

    # время вышло
    if payment.status == PaymentStatusEnum.expired:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Время на оплату истекло")

    if payment.expires_at <= datetime.now(timezone.utc):
        payment.status = PaymentStatusEnum.expired.value
        await db.commit()
        await publisher.on_payment_expired(
            order_id=payment.order_id,
            user_id=payment.user_id,
            payment_id=payment.id,
        )
        raise HTTPException(status.HTTP_409_CONFLICT, "Время на оплату истекло")

    # pending: просто считаем оплаченным (проверок баланса и провайдера пока нет)
    payment.status = PaymentStatusEnum.succeeded.value
    payment.paid_at = datetime.now(timezone.utc)
    await db.commit()

    await publisher.on_payment_succeeded(
        order_id=payment.order_id,
        user_id=payment.user_id,
        payment_id=payment.id,
        amount=payment.amount,
        currency=payment.currency,
        paid_at=payment.paid_at,
    )
    logger.info("Payment %s succeeded for order_id=%s", payment.id, payment.order_id)

    return PaymentConfirmResponse(
        order_id=payment.order_id,
        status=PaymentStatusEnum.succeeded,
        already_paid=False,
        message="Оплата прошла успешно",
    )
