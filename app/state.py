"""Esquema de datos compartido por todos los nodos del grafo."""
from typing import Annotated, Literal, Optional, TypedDict

from langgraph.graph.message import add_messages

# Posibles destinos que el Supervisor puede elegir (aristas condicionales).
Route = Literal["research_agent", "analyst_agent", "validation", "END"]
# A quién se le devuelve el trabajo cuando Validation rechaza.
Target = Literal["research_agent", "analyst_agent"]

MAX_REVISIONS = 2   # reintentos máximos tras un rechazo de Validation
MAX_STEPS = 10      # tope duro de pasos del supervisor (anti-bucles)


class Verdict(TypedDict):
    approved: bool
    target: Optional[Target]  # a quién corregir si no fue aprobado
    feedback: str


class AgentState(TypedDict, total=False):
    messages: Annotated[list, add_messages]  # traza de la conversación
    task: str                                # pregunta del usuario
    research_notes: str                      # salida del Research Agent
    analysis: str                            # salida del Analyst Agent
    verdict: Optional[Verdict]               # última decisión de Validation
    next: Route                              # decisión del Supervisor
    revisions: int                           # rechazos acumulados
    steps: int                               # pasos del supervisor
    final_answer: str                        # respuesta final (tras END)
    # --- Human-in-the-loop (Módulo 7) ---
    publish: bool                            # el cliente pide publicar (efecto secundario)
    critical: bool                           # la tarea requiere aprobación humana
    approval: Optional[dict]                 # decisión humana: {approved, comment}
    published_to: str                        # ruta del informe publicado
