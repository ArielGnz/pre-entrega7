"""Orquestador del Módulo 6 (topología Supervisor) + aprobación humana y checkpointer."""
from langgraph.graph import END, START, StateGraph

from .agents import analyst_node, research_node, route_from_supervisor, supervisor_node, validation_node
from .hitl import human_approval_node, publish_report_node, route_after_approval, route_after_supervisor_end
from .state import AgentState


def route_supervisor(state: AgentState) -> str:
    nxt = route_from_supervisor(state)
    return route_after_supervisor_end(state) if nxt == "END" else nxt


def build_graph(checkpointer=None):
    g = StateGraph(AgentState)
    g.add_node("supervisor", supervisor_node)
    g.add_node("research_agent", research_node)
    g.add_node("analyst_agent", analyst_node)
    g.add_node("validation", validation_node)
    g.add_node("human_approval", human_approval_node)
    g.add_node("publish_report", publish_report_node)

    g.add_edge(START, "supervisor")
    g.add_conditional_edges(
        "supervisor",
        route_supervisor,
        {"research_agent": "research_agent", "analyst_agent": "analyst_agent",
         "validation": "validation", "human_approval": "human_approval", "END": END},
    )
    for n in ("research_agent", "analyst_agent", "validation"):
        g.add_edge(n, "supervisor")
    g.add_conditional_edges("human_approval", route_after_approval,
                            {"publish_report": "publish_report", "END": END})
    g.add_edge("publish_report", END)
    return g.compile(checkpointer=checkpointer)
