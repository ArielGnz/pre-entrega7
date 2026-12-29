"""Especialista de análisis: consulta la base de datos y calcula métricas."""
from langchain_core.messages import AIMessage

from ..llm import get_llm
from ..state import AgentState
from ..tools import ANALYST_TOOLS, compute_stats, query_sales_db

SYSTEM = (
    "Eres un analista de datos. Usa query_sales_db (tabla ventas: region, producto, anio, "
    "unidades, ingresos; valores exactos: region 'Norte'|'Sur'|'Este'|'Oeste', producto 'Laptop'|'Celular' "
    "(no hay Celular en Sur ni Oeste), anio 2023|2024) y compute_stats para obtener cifras reales. Entrega: cifras "
    "concretas + una CONCLUSIÓN explícita que use las notas de investigación. "
    "El informe debe tener: una sección CIFRAS con los números devueltos por las herramientas "
    "(desglosados por región, producto o año según la pregunta) y una sección final CONCLUSIÓN. "
    "Si recibes feedback de validación, corrige exactamente lo que pide."
)


def analyst_node(state: AgentState) -> dict:
    feedback = ""
    v = state.get("verdict")
    if v and not v["approved"] and v["target"] == "analyst_agent":
        feedback = v["feedback"]

    llm = get_llm()
    if llm:
        from .common import run_tool_agent
        prompt = (f"Tarea: {state['task']}\n\nNotas de investigación:\n{state.get('research_notes','')}\n"
                  + (f"\nFeedback de validación: {feedback}" if feedback else ""))
        analysis = run_tool_agent(llm, SYSTEM, prompt, ANALYST_TOOLS)
    else:
        # Modo offline: pipeline determinista con las mismas tools.
        rows = query_sales_db.invoke({"sql":
            "SELECT region, SUM(ingresos) AS ingresos FROM ventas WHERE anio=2024 "
            "GROUP BY region ORDER BY ingresos DESC"})
        top = rows.splitlines()[1].strip("()").replace("'", "").split(", ")
        series = query_sales_db.invoke({"sql":
            f"SELECT SUM(ingresos) FROM ventas WHERE region='{top[0]}' GROUP BY anio ORDER BY anio"})
        vals = [float(x.strip("(),")) for x in series.splitlines()[1:]]
        stats = compute_stats.invoke({"values": vals})
        analysis = (
            f"Ingresos 2024 por región:\n{rows}\n\nEvolución de '{top[0]}' 2023→2024: {stats}\n\n"
            f"CONCLUSIÓN: la región {top[0]} lidera 2024 con {float(top[1]):,.0f} en ingresos. "
            f"Esto es coherente con la investigación:\n{state.get('research_notes','')}"
        )

    return {
        "analysis": analysis,
        "verdict": None,  # el trabajo cambió: el veredicto anterior ya no aplica
        "messages": [AIMessage(content=f"[analyst_agent]\n{analysis}", name="analyst_agent")],
    }
