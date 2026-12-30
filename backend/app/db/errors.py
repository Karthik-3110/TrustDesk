"""Database failures at the HTTP boundary. Never stringify DBAPI errors or SQL."""

import logging
import re
import traceback
from pathlib import Path

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import (
    IntegrityError,
    InterfaceError,
    OperationalError,
    SQLAlchemyError,
    TimeoutError,
)

from app.core.config import settings
from app.db.base import Base

logger = logging.getLogger("trustdesk.db")


def _response(exc, state):
    if isinstance(exc, IntegrityError) or state.startswith("23"):
        return 409, "The change conflicts with an existing record or database constraint."
    if state in {"40001", "40P01", "55P03"}:
        return 409, "A concurrent change prevented this operation. Please retry."
    if (
        getattr(exc, "connection_invalidated", False)
        or state.startswith(("08", "53"))
        or state in {"57P01", "57P02", "57P03"}
        or isinstance(exc, TimeoutError)
        or (not state and isinstance(exc, (OperationalError, InterfaceError)))
    ):
        return 503, "The database is temporarily unavailable. Please try again."
    return 500, "We couldn't complete the database operation."


def _schema_fields(diag, state):
    table = getattr(diag, "table_name", None)
    column = getattr(diag, "column_name", None)
    # PostgreSQL often supplies only message_primary for parse-time errors.
    # Extract identifiers only, then restrict them to mapped schema names.
    message = getattr(diag, "message_primary", None) or ""
    if state == "42703":
        match = re.fullmatch(r'column "(\w+)" of relation "(\w+)" does not exist', message)
        if match:
            column, table = match.groups()
        else:
            match = re.fullmatch(r"column (\w+)\.(\w+) does not exist", message)
            if match:
                table, column = match.groups()
    elif state == "42P01":
        match = re.fullmatch(r'relation "(\w+)" does not exist', message)
        if match:
            table = match[1]
    mapped = Base.metadata.tables.get(table)
    if mapped is None:
        return "-", "-"
    return table, column if column and column in mapped.c else "-"


def safe_traceback(exc):
    """Omit source, local variables, exception text, nested causes and absolute paths."""
    return "\n".join(
        f'  File "{Path(frame.f_code.co_filename).name}", line {line}, in {frame.f_code.co_name}'
        for frame, line in traceback.walk_tb(exc.__traceback__)
    )


async def database_error(request: Request, exc: SQLAlchemyError):
    original = getattr(exc, "orig", None)
    state = getattr(original, "sqlstate", None) or ""
    status, detail = _response(exc, state)
    route = getattr(request.scope.get("route"), "path", "-")
    context = ""
    if settings.app_env == "development":
        table, column = _schema_fields(getattr(original, "diag", None), state)
        sql = getattr(exc, "statement", None) or ""
        verb = re.match(r"\s*(SELECT|INSERT|UPDATE|DELETE|WITH|CREATE|ALTER)\b", sql, re.IGNORECASE)
        operation = verb[1].upper() if verb else "transaction"
        if re.match(r"\s*SELECT\s+count\(", sql, re.IGNORECASE):
            operation = "SELECT count"
        context = (
            f" driver={type(original).__name__} SQLSTATE={state or '-'}"
            f" operation={operation} table={table} column={column}"
            f"\nTraceback (most recent call last):\n{safe_traceback(exc)}"
        )
    logger.error(
        "Database operation failed %s %s %s%s", request.method, route, type(exc).__name__, context
    )
    return JSONResponse(status_code=status, content={"detail": detail})
