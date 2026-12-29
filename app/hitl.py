"""Human-in-the-loop: pausa obligatoria antes de la única acción con efectos secundarios.

Flujo: supervisor -> END -> (¿crítica?) -> human_approval [interrupt] -> publish_report
El endpoint POST /tasks/{job_id}/approve reanuda el grafo con la decisión humana.
"""
import asyncio
import os
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from .state import AgentState
from .worker import AWAITING_APPROVAL

# Verbos que implican efectos fuera del sistema (publicar, enviar, borrar...).
CRITICAL_PATTERN = re.compile(
    r"\b(public\w*|publiqu\w*|env[ií]\w*|mand[aáeé]\w*|borr\w*|elimin\w*|compart\w*|publish|send|delete)\b", re.I)

PUBLISH_DIR = Path(os.getenv("PUBLISH_DIR", "published"))


def is_critical(task: str, publish: bool) -> bool:
    return publish or bool(CRITICAL_PATTERN.search(task))


def human_approval_node(state: AgentState) -> dict:
    # interrupt() guarda el checkpoint y detiene el grafo. Al reanudar, el nodo se
    # ejecuta de nuevo desde el principio: por eso no hay efectos antes de esta línea.
    decision = interrupt({
        "action": "publish_report",
        "reason": "La tarea publica un informe (efecto secundario).",
        "task": state["task"],
        "preview": state.get("final_answer", ""),
    })
    return {"approval": decision}


def publish_report_node(state: AgentState, config) -> dict:
    """Acción con efecto secundario: escribe el informe en disco."""
    PUBLISH_DIR.mkdir(parents=True, exist_ok=True)
    path = PUBLISH_DIR / f"{config['configurable']['thread_id']}.md"
    path.write_text(f"# {state['task']}\n\n{state.get('final_answer', '')}\n", encoding="utf-8")
    return {"published_to": path.as_posix()}


def route_after_supervisor_end(state: AgentState) -> str:
    return "human_approval" if state.get("critical") else "END"


def route_after_approval(state: AgentState) -> str:
    return "publish_report" if (state.get("approval") or {}).get("approved") else "END"


# ------------------------------------------------------------------- endpoint
router = APIRouter()


class ApprovalRequest(BaseModel):
    approved: bool
    comment: str = Field("", max_length=500)


@router.post("/tasks/{job_id}/approve", status_code=202)
async def approve_task(job_id: str, body: ApprovalRequest, request: Request):
    worker = request.app.state.worker
    job = await worker.store.get(job_id)
    if job is None:
        raise HTTPException(404, "Trabajo no encontrado")
    if job["status"] != AWAITING_APPROVAL:
        raise HTTPException(409, f"El trabajo no espera aprobación (estado: {job['status']})")
    # Reserva atómica: dos aprobaciones simultáneas no pueden publicar dos veces.
    if not await worker.store.claim_approval(job_id):
        raise HTTPException(409, "La decisión ya fue registrada")
    await worker.resume(job_id, body.model_dump())
    return {"job_id": job_id, "status": "RUNNING", "decision": body.approved}
