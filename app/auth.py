from __future__ import annotations

import re
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from . import database

SESSION_COOKIE = "openbridge_session"
CSRF_COOKIE = "openbridge_csrf"

# Per-process protection supplements account quotas. Use a shared gateway/WAF for larger deployments.
_attempts: dict[str, deque[float]] = defaultdict(deque)


def enforce_auth_rate_limit(request: Request, action: str, limit: int = 8, window: int = 600) -> None:
    ip = request.client.host if request.client else "unknown"
    key = f"{action}:{ip}"
    now = time.monotonic()
    events = _attempts[key]
    while events and now - events[0] > window:
        events.popleft()
    if len(_attempts) > 10000:
        for old_key, old_events in list(_attempts.items()):
            while old_events and now - old_events[0] > window:
                old_events.popleft()
            if not old_events:
                _attempts.pop(old_key, None)
    if len(events) >= limit:
        raise HTTPException(status_code=429, detail="Muitas tentativas. Aguarde alguns minutos e tente novamente.")
    events.append(now)


def validate_email(email: str) -> str:
    value = email.strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise HTTPException(status_code=422, detail="Informe um e-mail válido.")
    return value


def validate_password(password: str) -> None:
    if len(password) < 10:
        raise HTTPException(status_code=422, detail="A senha precisa ter pelo menos 10 caracteres.")
    if len(password) > 128:
        raise HTTPException(status_code=422, detail="A senha não pode ultrapassar 128 caracteres.")


async def require_user(request: Request) -> dict:
    user = database.get_session_user(request.cookies.get(SESSION_COOKIE))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Entre na sua conta para continuar.")
    return user
