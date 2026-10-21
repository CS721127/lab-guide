from typing import Literal

from fastapi import FastAPI, Response
from pydantic import BaseModel


app = FastAPI(
    title="LabGuide API",
    version="0.0.1",
    description="Local foundation API. Learning and execution routes are planned.",
)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: Literal["labguide-api"]


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health(response: Response) -> HealthResponse:
    """Report process liveness; dependency readiness is checked separately."""
    response.headers["Cache-Control"] = "no-store"
    return HealthResponse(status="ok", service="labguide-api")
