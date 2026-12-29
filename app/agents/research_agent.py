"""Especialista de investigación: recopila hechos CON fuente."""
from langchain_core.messages import AIMessage

from ..llm import get_llm
from ..state import AgentState
from ..tools import get_research_tools, search_knowledge_base

SYSTEM = (
    "Eres un investigador. Usa las herramientas de búsqueda y devuelve una lista de "
    "hechos relevantes; cada hecho debe terminar con su fuente en formato [Fuente: ...]. "
    "Si recibes feedback de validación, corrige exactamente lo que pide."
)


def research_node(state: AgentState) -> dict:
    feedback = ""
    v = state.get("verdict")
    if v and not v["approved"] and v["target"] == "research_agent":
        feedback = v["feedback"]

    llm = get_llm()
    if llm:
        from .common import run_tool_agent
        prompt = f"Tarea: {state['task']}\n" + (f"Feedback de validación: {feedback}" if feedback else "")
        notes = run_tool_agent(llm, SYSTEM, prompt, get_research_tools())
    else:
        # Modo offline: 1ra pasada superficial; si Validation pide más, amplía la búsqueda.
        raw = search_knowledge_base.invoke({"query": state["task"]}).splitlines()
        notes = "\n".join(raw if feedback else raw[:1])

    return {
        "research_notes": notes,
        "verdict": None,  # el trabajo cambió: el veredicto anterior ya no aplica
        "messages": [AIMessage(content=f"[research_agent]\n{notes}", name="research_agent")],
    }
