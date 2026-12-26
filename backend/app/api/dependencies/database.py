from fastapi import Request

from app.db.session import session_scope


def get_db(request: Request):
    yield from session_scope(request.app.state.session_factory)
