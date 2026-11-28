"""Одноразовые коды на почту: подтверждение регистрации, 2FA при входе, смена почты.

Состояние хранится в Redis (hash `users:code:<purpose>:<sid>`):
    hashed_code — HMAC от кода (сам код в Redis не лежит)
    attempts    — сколько попыток ввода осталось
    cd_ident    — по чему считается пауза между отправками (почта или id пользователя)
    ttl         — время жизни сессии (нужно при повторной отправке)
    + произвольные данные (payload), которые нужны после подтверждения кода.

`sid` — случайный непрозрачный идентификатор, который лежит у клиента в httponly-cookie
(`reg_token` / `2fa_token`). Это НЕ JWT: такую cookie нельзя подсунуть шлюзу вместо `access_token`
и обойти 2FA, а ещё её можно отозвать, просто удалив ключ в Redis.
"""
import hashlib
import hmac
import secrets
from typing import Awaitable, Callable, Literal

from fastapi import HTTPException, Request, status

from app.config import CODE_ATTEMPTS, CODE_RESEND_COOLDOWN, JWT_SECRET_KEY
from app.redis import redis_client

Purpose = Literal['reg', '2fa', 'email_change']

_SERVICE_FIELDS = ('hashed_code', 'attempts', 'cd_ident', 'ttl')


def _key(purpose: Purpose, sid: str) -> str:
    return f'users:code:{purpose}:{sid}'


def _cd_key(purpose: Purpose, ident: str) -> str:
    return f'users:code_cd:{purpose}:{ident}'


def sid_from_cookie(request: Request, cookie_name: str) -> str:
    sid = request.cookies.get(cookie_name)
    if not sid:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail='Сессия не найдена, начните заново')
    return sid


def generate_code() -> str:
    return f'{secrets.randbelow(900000) + 100000}'    # 6 цифр, 100000–999999


def new_session_id() -> str:
    return secrets.token_urlsafe(32)


def hash_code(sid: str, code: str) -> str:
    return hmac.new(JWT_SECRET_KEY.encode(), f'{sid}:{code}'.encode(), hashlib.sha256).hexdigest()


async def _take_cooldown(purpose: Purpose, ident: str) -> None:
    cd_key = _cd_key(purpose, ident)
    if not await redis_client.set(cd_key, 1, nx=True, ex=CODE_RESEND_COOLDOWN):
        ttl = max(await redis_client.ttl(cd_key), 1)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            detail=f'Код уже отправлен. Повторить можно через {ttl} сек.')


async def start_code_session(purpose: Purpose, payload: dict, ttl: int, cooldown_ident: str,
                             sid: str | None = None) -> tuple[str, str]:
    """Создаёт сессию с новым кодом. Возвращает (sid, код); код надо отправить пользователю на почту.
    Если для cooldown_ident пауза ещё не прошла — 429 (и никакой сессии не создаётся)."""
    await _take_cooldown(purpose, cooldown_ident)
    sid = sid or new_session_id()
    code = generate_code()
    key = _key(purpose, sid)
    mapping = {**payload, 'hashed_code': hash_code(sid, code), 'attempts': CODE_ATTEMPTS,
               'cd_ident': cooldown_ident, 'ttl': ttl}
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.delete(key)          # на случай старой сессии с тем же sid (смена почты)
        pipe.hset(key, mapping=mapping)
        pipe.expire(key, ttl)
        await pipe.execute()
    return sid, code


async def peek_field(purpose: Purpose, sid: str, field: str) -> str | None:
    """Читает поле payload, не трогая код и попытки (нужно, например, чтобы узнать uid до проверки кода)."""
    return await redis_client.hget(_key(purpose, sid), field)


async def resend_code(purpose: Purpose, sid: str) -> tuple[str, dict]:
    """Выпускает новый код для существующей сессии (старый перестаёт работать, попытки сбрасываются).
    Возвращает (код, payload сессии)."""
    key = _key(purpose, sid)
    data = await redis_client.hgetall(key)
    if not data or 'cd_ident' not in data:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail='Сессия истекла, начните заново')
    await _take_cooldown(purpose, data['cd_ident'])
    code = generate_code()
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.hset(key, mapping={'hashed_code': hash_code(sid, code), 'attempts': CODE_ATTEMPTS})
        pipe.expire(key, int(data['ttl']))
        await pipe.execute()
    payload = {k: v for k, v in data.items() if k not in _SERVICE_FIELDS}
    return code, payload


async def verify_code(purpose: Purpose, sid: str, code: str,
                      on_wrong: Callable[[], Awaitable[None]] | None = None) -> dict:
    """Проверяет код. При успехе сессия удаляется (код одноразовый) и возвращается её payload.
    Ошибки: 401 — код истёк / неверный, 429 — попытки закончились. on_wrong вызывается при неверном коде."""
    key = _key(purpose, sid)
    stored = await redis_client.hget(key, 'hashed_code')
    if stored is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail='Код истёк, запросите новый')
    attempts_left = await redis_client.hincrby(key, 'attempts', -1)
    if attempts_left < 0:
        await redis_client.delete(key)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail='Попытки закончились, запросите новый код')
    if not hmac.compare_digest(hash_code(sid, code), stored):
        if on_wrong is not None:
            await on_wrong()
        if attempts_left == 0:
            await redis_client.delete(key)
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail='Неверный код. Попытки закончились')
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=f'Неверный код. Осталось попыток: {attempts_left}')

    # код верный: забираем данные и удаляем сессию одной транзакцией, чтобы два
    # параллельных запроса с верным кодом не прошли оба
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.hgetall(key)
        pipe.delete(key)
        payload, deleted = await pipe.execute()
    if not deleted or 'cd_ident' not in payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail='Код истёк, запросите новый')
    return {k: v for k, v in payload.items() if k not in _SERVICE_FIELDS}
