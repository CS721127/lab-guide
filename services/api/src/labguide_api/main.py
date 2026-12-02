import logging
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from labguide_api.database import DatabaseConfigurationError, check_database
from labguide_api.errors import APIError, api_error_handler, database_error_handler, validation_error_handler
from labguide_api.learning import router as learning_router
from labguide_api.execution import router as execution_router
from labguide_api.retrieval import router as retrieval_router
from labguide_api.agent_api import router as agent_router
from labguide_api.runtime_api import router as runtime_router
from labguide_api.history import router as history_router
from labguide_api.auth import router as auth_router
from labguide_api.teacher import router as teacher_router
from labguide_api.catalog import router as catalog_router
from labguide_api.material_index import router as material_index_router
from labguide_api.teacher_feedback import router as teacher_feedback_router
from labguide_api.evaluation_reports import router as evaluation_reports_router
from labguide_api.project_context import router as project_context_router
from labguide_api.exercise_brief import router as exercise_brief_router


logger = logging.getLogger(__name__)


app = FastAPI(
    title="LabGuide API",
    version="0.0.2",
    description="Local single-user learning sessions and immutable code versions. Bind to loopback only.",
)
app.add_exception_handler(APIError, api_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(DatabaseConfigurationError, database_error_handler)
app.add_exception_handler(SQLAlchemyError, database_error_handler)
app.include_router(learning_router)
app.include_router(execution_router)
app.include_router(retrieval_router)
app.include_router(agent_router)
app.include_router(runtime_router)
app.include_router(history_router)
app.include_router(auth_router)
app.include_router(teacher_router)
app.include_router(catalog_router)
app.include_router(material_index_router)
app.include_router(teacher_feedback_router)
app.include_router(evaluation_reports_router)
app.include_router(project_context_router)
app.include_router(exercise_brief_router)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: Literal["labguide-api"]


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health(response: Response) -> HealthResponse:
    """Report process liveness; dependency readiness is checked separately."""
    response.headers["Cache-Control"] = "no-store"
    return HealthResponse(status="ok", service="labguide-api")


class ReadinessResponse(BaseModel):
    status: Literal["ready"]
    service: Literal["labguide-api"]
    database: Literal["ok"]


@app.get(
    "/ready", response_model=ReadinessResponse, tags=["health"],
    responses={503: {"description": "Database configuration, connection or schema unavailable"}},
)
def ready(response: Response) -> ReadinessResponse | JSONResponse:
    """Check the database and learning tables; never run migrations here."""
    try:
        check_database()
    except (DatabaseConfigurationError, SQLAlchemyError):
        trace_id = str(uuid4())
        logger.warning("database_not_ready trace_id=%s", trace_id)
        return JSONResponse(
            status_code=503, headers={"Cache-Control": "no-store"},
            content={"error": {
                "code": "database_unavailable",
                "message": "Database is not ready.", "trace_id": trace_id,
            }},
        )
    response.headers["Cache-Control"] = "no-store"
    return ReadinessResponse(status="ready", service="labguide-api", database="ok")
