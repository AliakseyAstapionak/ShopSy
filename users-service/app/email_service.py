import logging
from email.message import EmailMessage
from typing import Literal

import aiosmtplib

from app.config import mailsettings as settings

logger = logging.getLogger(__name__)

CodePurpose = Literal['reg', '2fa', 'email_change']

_TEMPLATES = {
    'reg': ('Подтверждение почты в {app}',
            'Ваш код для подтверждения регистрации в {app}: {code}\n'
            'Код действителен {minutes} мин.\n\n'
            'Если вы не регистрировались, просто проигнорируйте это письмо.'),
    '2fa': ('Код для входа в {app}',
            'Ваш код подтверждения для входа в {app}: {code}\n'
            'Код действителен {minutes} мин.\n\n'
            'Если это были не вы — смените пароль: кто-то знает его и пытается войти в ваш аккаунт.'),
    'email_change': ('Подтверждение новой почты в {app}',
                     'Ваш код для привязки этой почты к аккаунту в {app}: {code}\n'
                     'Код действителен {minutes} мин.\n\n'
                     'Если вы этого не запрашивали, просто проигнорируйте это письмо.'),
}


class EmailService:

    @staticmethod
    async def _send(message: EmailMessage) -> None:
        implicit_tls = settings.SMTP_PORT == 465     # 465 — сразу TLS, 587/25 — STARTTLS
        await aiosmtplib.send(
            message,
            hostname=settings.SMTP_HOST, port=settings.SMTP_PORT,
            username=settings.SMTP_USER, password=settings.SMTP_PASSWORD,
            use_tls=implicit_tls, start_tls=not implicit_tls,
        )

    @staticmethod
    async def _send_safe(message: EmailMessage, what: str, email_to: str) -> None:
        try:
            await EmailService._send(message)
        except Exception:
            logger.exception('Не удалось отправить письмо (%s) на %s', what, email_to)

    @staticmethod
    async def send_reset_password_link(email_to: str, reset_link: str, ttl_seconds: int) -> None:
        message = EmailMessage()
        message['From'] = settings.SMTP_FROM
        message['To'] = email_to
        message['Subject'] = f'Восстановление пароля в {settings.APP_NAME}'
        message.set_content(
            f'Здравствуйте!\n\n'
            f'Мы получили запрос на восстановление пароля для вашего аккаунта в {settings.APP_NAME}.\n'
            f'Чтобы задать новый пароль, перейдите по ссылке:\n\n{reset_link}\n\n'
            f'Ссылка действительна {max(ttl_seconds // 60, 1)} мин. и работает один раз.\n\n'
            f'Если вы не запрашивали восстановление, просто проигнорируйте это письмо: пароль останется прежним.')
        await EmailService._send_safe(message, 'сброс пароля', email_to)

    @staticmethod
    async def send_password_changed(email_to: str) -> None:
        message = EmailMessage()
        message['From'] = settings.SMTP_FROM
        message['To'] = email_to
        message['Subject'] = f'Пароль изменён в {settings.APP_NAME}'
        message.set_content(
            f'Здравствуйте!\n\nПароль вашего аккаунта в {settings.APP_NAME} был изменён.\n'
            f'Если это были не вы, немедленно восстановите доступ через «Забыли пароль».')
        await EmailService._send_safe(message, 'пароль изменён', email_to)

    @staticmethod
    async def send_code(email_to: str, code: str, purpose: CodePurpose, ttl_seconds: int) -> None:
        """Письмо с кодом. Запускается через BackgroundTasks: ошибка отправки только пишется в лог
        (клиент всё равно сможет нажать «отправить повторно»)."""
        subject, body = _TEMPLATES[purpose]
        message = EmailMessage()
        message['From'] = settings.SMTP_FROM
        message['To'] = email_to
        message['Subject'] = subject.format(app=settings.APP_NAME)
        message.set_content('Здравствуйте!\n\n' + body.format(
            app=settings.APP_NAME, code=code, minutes=max(ttl_seconds // 60, 1)))
        try:
            await EmailService._send(message)
        except Exception:
            logger.exception('Не удалось отправить письмо с кодом (%s) на %s', purpose, email_to)
