"""Supervisor: decide dinámicamente el siguiente nodo (Literal en las aristas)."""
from typing import get_args

from pydantic import BaseModel

from ..llm import get_llm
from ..rubric import RUBRIC
from ..state import MAX_REVISIONS, MAX_STEPS, AgentState, Route

SUPERVISOR_PROMPT = f"""Eres el Supervisor de un equipo con: research_agent (busca hechos con fuente),
analyst_agent (consulta datos y concluye) y validation (audita con la rúbrica).
Elige el siguiente paso. Reglas:
- Sin notas de investigación -> research_agent. Con notas y sin análisis -> analyst_agent.
- Con ambos y sin veredicto vigente -> validation.
- Solo puedes responder END si validation APROBÓ el trabajo actual.
- Si validation rechazó, devuelve el trabajo al agente indicado en el veredicto.
Rúbrica que validation aplicará (úsala para anticipar fallas):
{RUBRIC}"""


class Decision(BaseModel):
    next: Route
    reason: str


def _guard(state: AgentState, wanted: str) -> str:
    """Reglas duras que ni el LLM puede saltarse."""
    v = state.get("verdict")
    if state.get("steps", 0) >= MAX_STEPS:
        return "END"
    if not state.get("research_notes"):
        return "research_agent"
    if not state.get("analysis"):
        return "analyst_agent"
    if v is None:
        return "validation"
    if v["approved"]:
        return "END"
    if state.get("revisions", 0) > MAX_REVISIONS:
        return "END"  # se agotaron los reintentos: se entrega lo mejor disponible
    return v["target"] or wanted  # rechazado -> al agente responsable


def _rule_based(state: AgentState) -> str:
    return _guard(state, "research_agent")


def supervisor_node(state: AgentState) -> dict:
    llm = get_llm()
    if llm:
        ctx = (f"Tarea: {state['task']}\nnotas={bool(state.get('research_notes'))} "
               f"análisis={bool(state.get('analysis'))} veredicto={state.get('verdict')}")
        d = llm.with_structured_output(Decision).invoke([("system", SUPERVISOR_PROMPT), ("human", ctx)])
        nxt = _guard(state, d.next)  # el guard corrige decisiones inválidas del LLM
    else:
        nxt = _rule_based(state)
    assert nxt in get_args(Route)
    update = {"next": nxt, "steps": state.get("steps", 0) + 1}
    if nxt == "END":
        v = state.get("verdict")
        warn = "" if v and v["approved"] else "\n\n⚠️ Entregado sin aprobación completa (reintentos agotados)."
        update["final_answer"] = f"{state.get('analysis','')}{warn}"
    return update


def route_from_supervisor(state: AgentState) -> Route:
    """Función de la arista condicional."""
    return state["next"]
