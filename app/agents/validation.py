"""Nodo Validation: audita notas + análisis contra la rúbrica."""
import re

from langchain_core.messages import AIMessage
from pydantic import BaseModel

from ..llm import get_llm
from ..rubric import RUBRIC
from ..state import AgentState, Target


class _Out(BaseModel):
    approved: bool
    target: Target
    feedback: str


def _heuristic(notes: str, analysis: str) -> dict:
    if len(re.findall(r"\[Fuente:[^\]]+\]", notes)) < 2:
        return dict(approved=False, target="research_agent",
                    feedback="Faltan fuentes: se requieren al menos 2 hechos con [Fuente: ...].")
    if not re.search(r"\d", analysis):
        return dict(approved=False, target="analyst_agent",
                    feedback="El análisis no incluye cifras obtenidas de las herramientas.")
    if "conclusi" not in analysis.lower():
        return dict(approved=False, target="analyst_agent",
                    feedback="Falta una conclusión explícita que responda la pregunta.")
    return dict(approved=True, target=None, feedback="Cumple la rúbrica.")


def validation_node(state: AgentState) -> dict:
    notes, analysis = state.get("research_notes", ""), state.get("analysis", "")
    llm = get_llm()
    if llm:
        out = llm.with_structured_output(_Out).invoke([
            ("system", f"Eres un auditor estricto. Aprueba SOLO si se cumple toda la rúbrica:\n{RUBRIC}\n"
                       "Las cifras del análisis provienen de consultas reales a la base de datos: el criterio 2 se "
                       "cumple si el análisis muestra números concretos; no exijas el detalle de la consulta ni del cálculo. "
                       "No agregues requisitos que la rúbrica no pide.\n"
                       "Si rechazas, indica en target quién debe corregir y qué falta."),
            ("human", f"Pregunta: {state['task']}\n\nNOTAS:\n{notes}\n\nANÁLISIS:\n{analysis}")])
        verdict = dict(approved=out.approved, target=None if out.approved else out.target, feedback=out.feedback)
    else:
        verdict = _heuristic(notes, analysis)

    update = {"verdict": verdict,
              "messages": [AIMessage(content=f"[validation] {'APROBADO' if verdict['approved'] else 'RECHAZADO'}: "
                                             f"{verdict['feedback']}", name="validation")]}
    if not verdict["approved"]:
        update["revisions"] = state.get("revisions", 0) + 1
    return update
