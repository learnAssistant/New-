from secrets import compare_digest
from typing import Annotated

from fastapi import Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.exceptions import AppError

bearer = HTTPBearer(auto_error=False)


def require_token(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)]
):
    expected = request.app.state.config.api_token.get_secret_value()
    if not credentials or not compare_digest(credentials.credentials.encode(), expected.encode()):
        raise AppError("INVALID_TOKEN", "The access token was rejected.", 401)
