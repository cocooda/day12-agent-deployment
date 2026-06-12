import json
import logging
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import redis.asyncio as redis
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.auth import verify_api_key
from app.config import settings
from app.cost_guard import check_and_record_budget
from app.rate_limiter import check_rate_limit
from utils.mock_llm import ask as mock_ask


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        if hasattr(record, "extra"):
            payload.update(record.extra)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=True)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(settings.log_level.upper())


configure_logging()
logger = logging.getLogger("agent")
START_TIME = time.time()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = redis.from_url(settings.redis_url, decode_responses=True)
    logger.info("startup", extra={"extra": {"event": "startup", "redis_url_configured": bool(settings.redis_url)}})
    try:
        yield
    finally:
        client = getattr(app.state, "redis", None)
        if client is not None:
            await client.close()
        logger.info("shutdown", extra={"extra": {"event": "shutdown"}})


app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)


class AskRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=128)
    question: str = Field(..., min_length=1, max_length=4000)


class AskResponse(BaseModel):
    user_id: str
    answer: str
    metadata: dict


def redis_client(request: Request):
    return request.app.state.redis


async def load_history(client, user_id: str) -> list[dict]:
    raw_messages = await client.lrange(f"history:{user_id}", 0, -1)
    return [json.loads(item) for item in raw_messages]


async def append_history(client, user_id: str, role: str, content: str) -> None:
    key = f"history:{user_id}"
    message = {
        "role": role,
        "content": content,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await client.rpush(key, json.dumps(message, ensure_ascii=True))
    await client.ltrim(key, -settings.history_max_messages, -1)
    await client.expire(key, settings.history_ttl_seconds)


@app.middleware("http")
async def request_logging(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    logger.info(
        "request",
        extra={
            "extra": {
                "event": "request",
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": elapsed_ms,
            }
        },
    )
    return response


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready(client=Depends(redis_client)):
    try:
        await client.ping()
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "dependency": "redis", "error": str(exc)},
        )
    return {"status": "ready"}


@app.post("/ask", response_model=AskResponse)
async def ask_agent(
    body: AskRequest,
    request: Request,
    _api_key: str = Depends(verify_api_key),
):
    client = redis_client(request)
    await check_rate_limit(client, body.user_id, settings.rate_limit_per_minute)
    budget = await check_and_record_budget(
        client,
        body.user_id,
        settings.estimated_cost_per_request_usd,
        settings.monthly_budget_usd,
    )

    history = await load_history(client, body.user_id)
    answer = mock_ask(body.question, history=history)
    await append_history(client, body.user_id, "user", body.question)
    await append_history(client, body.user_id, "assistant", answer)

    return AskResponse(
        user_id=body.user_id,
        answer=answer,
        metadata={
            "model": settings.llm_model,
            "history_messages_used": len(history),
            "rate_limit_per_minute": settings.rate_limit_per_minute,
            "budget": budget,
            "served_at": datetime.now(timezone.utc).isoformat(),
            "uptime_seconds": round(time.time() - START_TIME, 2),
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)
