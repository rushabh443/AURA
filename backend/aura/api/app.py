"""FastAPI application factory and exception handlers for AURA."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from aura.agent.pipeline import AuraPipelineError
from aura.api.routes import chat, conversations, health, memory, users
from aura.api.schemas import ErrorResponse
from aura.config import settings
from aura.db.conversations import ConversationNotFoundError
from aura.db.database import DatabaseConnectionError, DatabaseError, StateNotFoundError
from aura.llm.ollama_client import OllamaClientError
from aura.tools.executor import ToolExecutionError


def _error_response(status_code: int, error_code: str, detail: str) -> JSONResponse:
    payload = ErrorResponse(error_code=error_code, detail=detail)
    return JSONResponse(status_code=status_code, content=payload.model_dump())


def create_app() -> FastAPI:
    """Create and configure the AURA FastAPI application."""
    application = FastAPI(
        title="AURA API",
        description="Adaptive User-aware Reasoning Assistant REST API",
        version="0.8.0",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health.router)
    application.include_router(users.router)
    application.include_router(conversations.router)
    application.include_router(memory.router)
    application.include_router(chat.router)

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        summary = "; ".join(
            f"{'.'.join(str(loc) for loc in err.get('loc', ()))}: {err.get('msg', 'invalid')}"
            for err in errors
        )
        return _error_response(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "validation_error",
            summary or "Request validation failed.",
        )

    @application.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == status.HTTP_404_NOT_FOUND else "http_error"
        return _error_response(exc.status_code, code, str(exc.detail))

    @application.exception_handler(ValueError)
    async def handle_value_error(_request: Request, exc: ValueError) -> JSONResponse:
        return _error_response(status.HTTP_400_BAD_REQUEST, "invalid_request", str(exc))

    @application.exception_handler(ConversationNotFoundError)
    async def handle_conversation_not_found(
        _request: Request, exc: ConversationNotFoundError
    ) -> JSONResponse:
        return _error_response(status.HTTP_404_NOT_FOUND, "not_found", str(exc))

    @application.exception_handler(StateNotFoundError)
    async def handle_state_not_found(_request: Request, exc: StateNotFoundError) -> JSONResponse:
        return _error_response(status.HTTP_404_NOT_FOUND, "not_found", str(exc))

    @application.exception_handler(DatabaseConnectionError)
    async def handle_db_connection_error(
        _request: Request, exc: DatabaseConnectionError
    ) -> JSONResponse:
        return _error_response(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "database_unavailable",
            str(exc),
        )

    @application.exception_handler(OllamaClientError)
    async def handle_ollama_error(_request: Request, exc: OllamaClientError) -> JSONResponse:
        return _error_response(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "llm_unavailable",
            str(exc),
        )

    @application.exception_handler(DatabaseError)
    async def handle_database_error(_request: Request, exc: DatabaseError) -> JSONResponse:
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "database_error",
            str(exc),
        )

    @application.exception_handler(AuraPipelineError)
    async def handle_pipeline_error(_request: Request, exc: AuraPipelineError) -> JSONResponse:
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "pipeline_error",
            str(exc),
        )

    @application.exception_handler(ToolExecutionError)
    async def handle_tool_error(_request: Request, exc: ToolExecutionError) -> JSONResponse:
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "tool_error",
            str(exc),
        )

    return application


app = create_app()
