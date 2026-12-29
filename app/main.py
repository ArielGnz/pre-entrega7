"""API REST asíncrona del sistema multi-agente."""
import os
import uuid
from contextlib import asynccontextmanager

from .observability import flush_traces, init_observability  # carga .env antes que el resto

init_observability()

import redis.asyncio as aioredis
from fastapi import FastAPI, HTTPException, Request
from langgraph.checkpoint.redis.aio import AsyncRedisSaver
from pydantic import BaseModel, Field

from .graph import build_graph
from .hitl import is_critical, router as hitl_router
from .worker import PENDING, JobStore, Worker

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Pool acotado: el plan gratuito de Redis Cloud admite pocas conexiones.
    pool = aioredis.BlockingConnectionPool.from_url(
        REDIS_URL, max_connections=10, timeout=20, decode_responses=True)
    redis = aioredis.Redis(connection_pool=pool)
    checkpoint_ttl = {"default_ttl": 60 * 24, "refresh_on_read": True}  # minutos
    async with AsyncRedisSaver.from_conn_string(REDIS_URL, ttl=checkpoint_ttl) as saver:
        await saver.asetup()
        store = JobStore(redis)
        await store.fail_orphans()
        app.state.worker = Worker(store, build_graph(saver))
        yield
        await app.state.worker.shutdown()
    await redis.aclose()
    await pool.aclose()
    flush_traces()


app = FastAPI(title="API multi-agente (Pre-entrega 7)", lifespan=lifespan)
app.include_router(hitl_router)


class TaskRequest(BaseModel):
    task: str = Field(min_length=5, max_length=2000)
    publish: bool = Field(False, description="Publicar el informe (requiere aprobación humana)")


@app.post("/tasks", status_code=202)
async def create_task(body: TaskRequest, request: Request):
    """Encola la tarea y devuelve su ID sin esperar al grafo."""
    worker = request.app.state.worker
    job_id = uuid.uuid4().hex
    critical = is_critical(body.task, body.publish)
    await worker.store.save({"job_id": job_id, "status": PENDING, "task": body.task, "critical": critical})
    worker.submit(job_id, body.task, body.publish, critical)
    return {"job_id": job_id, "status": PENDING, "requires_approval": critical}


@app.get("/tasks/{job_id}")
async def get_task(job_id: str, request: Request):
    job = await request.app.state.worker.store.get(job_id)
    if job is None:
        raise HTTPException(404, "Trabajo no encontrado")
    return job


@app.get("/health")
async def health(request: Request):
    await request.app.state.worker.store.redis.ping()
    return {"status": "ok"}
