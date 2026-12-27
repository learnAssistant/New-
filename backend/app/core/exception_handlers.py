from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException


def error_response(
    request: Request, code: str, message: str, status: int, fields=None, headers=None, details=None
):
    return JSONResponse(
        status_code=status,
        headers=headers,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": getattr(request.state, "request_id", None),
                "fields": fields or {},
                **({"details": details} if details is not None else {}),
            }
        },
    )


def register_exception_handlers(app: FastAPI):
    from app.core.exceptions import AppError

    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError):
        return error_response(
            request,
            exc.code,
            exc.message,
            exc.status_code,
            headers={"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never return raw validation input (it could contain secrets).
        fields = {
            str(item["loc"][-1]): "Enter a valid value for this field." for item in exc.errors()
        }
        return error_response(
            request, "VALIDATION_ERROR", "Check the highlighted values.", 422, fields
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return error_response(
            request,
            "HTTP_ERROR",
            "The requested operation is unavailable.",
            exc.status_code,
            headers=exc.headers,
        )
