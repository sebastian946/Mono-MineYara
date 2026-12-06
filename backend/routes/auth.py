"""Login tokens and the dependencies the routes use to know who is calling.

After login the client holds a signed token (JWT) and sends it on every request as
`Authorization: Bearer <token>`. A route that declares `account: CurrentAccount` only runs
for a valid token, and receives the account that token belongs to.
"""

from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from db import crud
from db.db import get_session
from models.models import AccountOut
from settings.settings import settings

ALGORITHM = "HS256"

# auto_error=False so a missing token gives our own 401 instead of FastAPI's default.
bearer_scheme = HTTPBearer(auto_error=False)

SessionDep = Annotated[Session, Depends(get_session)]


def create_access_token(account_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(account_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.API_AUTH_KEY.get_secret_value(), algorithm=ALGORITHM)


def get_current_account(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: SessionDep,
) -> AccountOut:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing, invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        payload = jwt.decode(
            credentials.credentials, settings.API_AUTH_KEY.get_secret_value(), algorithms=[ALGORITHM]
        )
        account_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise unauthorized from None
    account = crud.get_account(session, account_id)
    if account is None:
        # The token is valid but the account was deleted.
        raise unauthorized
    return account


CurrentAccount = Annotated[AccountOut, Depends(get_current_account)]
