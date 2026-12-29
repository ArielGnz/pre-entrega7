"""Worker en segundo plano (tareas asyncio) y estado de los trabajos en Redis.

Estados: PENDING -> RUNNING -> COMPLETED
                          \\-> AWAITING_APPROVAL -> RUNNING -> COMPLETED | REJECTED
         cualquier excepción -> FAILED
"""
import asyncio
import json
import logging
import os
from datetime import datetime, timezone

from langgraph.types import Command

from .observability import trace_config

log = logging.getLogger("uvicorn.error")

PENDING, RUNNING, AWAITING_APPROVAL = "PENDING", "RUNNING", "AWAITING_APPROVAL"
COMPLETED, REJECTED, FAILED = "COMPLETED", "REJECTED", "FAILED"

JOB_TTL = 60 * 60 * 24  # los trabajos expiran en 24 h (Redis gratuito: 30 MB)


class JobStore:
    """Cada trabajo es un documento JSON en la clave job:{id}."""

    def __init__(self, redis):
        self.redis = redis

    async def save(self, job: dict) -> None:
        job["updated_at"] = datetime.now(timezone.utc).isoformat()
        await self.redis.set(f"job:{job['job_id']}", json.dumps(job, ensure_ascii=False), ex=JOB_TTL)

    async def get(self, job_id: str) -> dict | None:
        raw = await self.redis.get(f"job:{job_id}")
        return json.loads(raw) if raw else None

    async def update(self, job_id: str, **fields) -> None:
        job = await self.get(job_id) or {"job_id": job_id}
        job.update(fields)
        await self.save(job)

    async def claim_approval(self, job_id: str) -> bool:
        return bool(await self.redis.set(f"approval:{job_id}", "1", nx=True, ex=JOB_TTL))

    async def fail_orphans(self) -> None:
        """Si la API se reinició, los trabajos a medias ya no tienen quien los ejecute."""
        async for key in self.redis.scan_iter("job:*"):
            job = await self.get(key.split(":", 1)[1])
            if job and job["status"] in (PENDING, RUNNING):
                await self.update(job["job_id"], status=FAILED, error="Interrumpido por reinicio de la API")


class Worker:
    def __init__(self, store: JobStore, graph):
        self.store, self.graph = store, graph
        self._tasks: set[asyncio.Task] = set()  # referencia fuerte a las tareas vivas
        self._slots = asyncio.Semaphore(int(os.getenv("MAX_CONCURRENT_JOBS", "5")))
        self.timeout = float(os.getenv("JOB_TIMEOUT", "240"))

    def submit(self, job_id: str, task: str, publish: bool, critical: bool) -> None:
        self._spawn(job_id, {"task": task, "publish": publish, "critical": critical}, "run")

    async def resume(self, job_id: str, decision: dict) -> None:
        await self.store.update(job_id, status=RUNNING, approval=decision, pending_approval=None)
        self._spawn(job_id, Command(resume=decision), "resume")

    def _spawn(self, job_id, graph_input, phase) -> None:
        t = asyncio.create_task(self._run(job_id, graph_input, phase))
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    async def _run(self, job_id: str, graph_input, phase: str) -> None:
        try:
            async with self._slots:
                await self.store.update(job_id, status=RUNNING)
                # ainvoke ejecuta los nodos síncronos en un threadpool: no bloquea el loop.
                out = await asyncio.wait_for(
                    self.graph.ainvoke(graph_input, trace_config(job_id, phase)), self.timeout)
            if out.get("__interrupt__"):
                await self.store.update(job_id, status=AWAITING_APPROVAL,
                                        pending_approval=out["__interrupt__"][0].value)
                return
            approval = out.get("approval")
            await self.store.update(
                job_id,
                status=REJECTED if approval and not approval["approved"] else COMPLETED,
                result=out.get("final_answer", ""),
                published_to=out.get("published_to"),
            )
        except asyncio.CancelledError:
            await self.store.update(job_id, status=FAILED, error="Cancelado: la API se apagó")
            raise
        except Exception as e:  # sin esto el cliente haría polling para siempre
            log.exception("Trabajo %s falló", job_id)
            await self.store.update(job_id, status=FAILED, error=f"{type(e).__name__}: {e}"[:500])

    async def shutdown(self) -> None:
        for t in list(self._tasks):
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
