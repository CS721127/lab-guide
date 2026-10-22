import logging
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from labguide_api.database import DatabaseConfigurationError, check_database


logger = logging.getLogger(__name__)


app = FastAPI(
    title="LabGuide API",
    version="0.0.1",
    description="Local API and database readiness. Learning and execution routes are planned.",
)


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
    """Check the database and required course table; never run migrations here."""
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
