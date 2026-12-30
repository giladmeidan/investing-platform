"""One shape for every error the API answers with."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException

from floor.core.logs import request_id


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str | None


class ErrorAnswer(BaseModel):
    error: ErrorDetail


def answer(status: int, code: str, message: str) -> JSONResponse:
    detail = ErrorDetail(code=code, message=message, request_id=request_id.get())
    return JSONResponse(ErrorAnswer(error=detail).model_dump(), status_code=status)


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(OperationalError)
    @app.exception_handler(InterfaceError)
    def no_database(request: Request, error: Exception) -> JSONResponse:
        return answer(503, "database_unavailable", "The database is not answering.")

    @app.exception_handler(HTTPException)
    def http_error(request: Request, error: HTTPException) -> JSONResponse:
        code = "not_found" if error.status_code == 404 else "http_error"
        return answer(error.status_code, code, str(error.detail))

    @app.exception_handler(RequestValidationError)
    def bad_request(request: Request, error: RequestValidationError) -> JSONResponse:
        where = ", ".join(".".join(map(str, one["loc"])) for one in error.errors())
        return answer(422, "invalid_request", f"The request is not valid: {where}")
