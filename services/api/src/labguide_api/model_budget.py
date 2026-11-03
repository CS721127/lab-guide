"""先在数据库预留一次请求，再请求 NVIDIA；未知结果不自动重试。"""
import os
from uuid import uuid4

from dotenv import dotenv_values
from sqlalchemy import Column, DateTime, String, Table, Text, Uuid, func, insert, select, text, update
from sqlalchemy.dialects.postgresql import JSONB

from labguide_api.database import ROOT, app_engine
from labguide_api.learning import canonical_hash
from labguide_api.nvidia import ModelError, NvidiaClient, model_settings
from labguide_api.tables import metadata

requests = Table("model_requests", metadata,
    Column("id", Uuid, primary_key=True), Column("owner_id", Uuid), Column("request_sha256", String(64)),
    Column("model", Text), Column("status", String(16)), Column("response", JSONB),
    Column("error_code", String(64)), Column("created_at", DateTime(timezone=True)))


def daily_limit():
    local = dotenv_values(ROOT / ".env", interpolate=False)
    try:
        limit = int(os.environ.get("LABGUIDE_MODEL_MAX_CALLS", local.get("LABGUIDE_MODEL_MAX_CALLS") or "200"))
        if not 0 <= limit <= 1000:
            raise ValueError()
        return limit
    except ValueError:
        raise ModelError("invalid_model_budget") from None


def today_usage(connection):
    return connection.execute(select(func.count()).select_from(requests).where(
        requests.c.created_at >= text("date_trunc('day', CURRENT_TIMESTAMP AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'"),
    )).scalar_one()


def call_model(owner, messages, *, tools=None, request_id=None, max_tokens=1024):
    settings = model_settings()
    client = NvidiaClient(**settings)
    payload={"messages": messages, "tools": tools, "max_tokens": max_tokens, "model": settings["model"]}
    return reserved_call(owner,payload,settings['model'],lambda:client.complete(messages,tools=tools,max_tokens=max_tokens),request_id=request_id)


def reserved_call(owner,payload,model,invoke,*,request_id=None):
    identifier = request_id or uuid4()
    digest = canonical_hash(payload)
    with app_engine().begin() as connection:
        connection.execute(text("SELECT pg_advisory_xact_lock(35423701)"))
        previous = connection.execute(select(requests).where(requests.c.id == identifier)).mappings().one_or_none()
        if previous:
            if previous["owner_id"] != owner or previous["request_sha256"] != digest:
                raise ModelError("model_request_conflict")
            if previous["status"] == "completed":
                return previous["response"]
            raise ModelError(previous["error_code"] or "model_request_outcome_unknown")
        if today_usage(connection) >= daily_limit():
            raise ModelError("model_budget_exhausted")
        connection.execute(insert(requests).values(id=identifier, owner_id=owner,
            request_sha256=digest, model=model, status="reserved"))
    try:
        result = invoke()
    except ModelError as error:
        with app_engine().begin() as connection:
            connection.execute(update(requests).where(requests.c.id == identifier).values(
                status="failed", error_code=error.code))
        raise
    with app_engine().begin() as connection:
        connection.execute(update(requests).where(requests.c.id == identifier).values(
            status="completed", response=result))
    return result
