"""Bucle mínimo de agente con herramientas (LLM decide qué tool llamar)."""
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langsmith import traceable


@traceable(run_type="chain", name="tool_agent_loop", process_inputs=lambda i: {"system": i.get("system"), "prompt": i.get("prompt")})
def run_tool_agent(llm, system: str, prompt: str, tools: list, max_steps: int = 5) -> str:
    by_name = {t.name: t for t in tools}
    bound = llm.bind_tools(tools)
    msgs = [SystemMessage(system), HumanMessage(prompt)]
    for _ in range(max_steps):
        ai = bound.invoke(msgs)
        msgs.append(ai)
        if not ai.tool_calls:
            return ai.content if isinstance(ai.content, str) else str(ai.content)
        for call in ai.tool_calls:
            try:
                out = by_name[call["name"]].invoke(call["args"])
            except Exception as e:  # argumentos inválidos del LLM: se le devuelve el error para que corrija
                out = f"ERROR en {call['name']}: {e}"
            msgs.append(ToolMessage(str(out), tool_call_id=call["id"]))
    # Se agotaron los pasos: se pide la respuesta final sin herramientas
    # (nunca se entrega la salida cruda de una tool como si fuera el informe).
    msgs.append(HumanMessage("No uses más herramientas. Redacta ahora la respuesta final con los datos obtenidos."))
    ai = llm.invoke(msgs)
    return ai.content if isinstance(ai.content, str) else str(ai.content)
