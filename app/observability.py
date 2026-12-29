"""Observabilidad con LangSmith.

LangGraph y LangChain se instrumentan solos cuando LANGSMITH_TRACING=true: cada nodo,
cada llamada al LLM (con tokens y costo) y cada tool quedan en la traza del trabajo.
"""
import logging
import os

from dotenv import load_dotenv

log = logging.getLogger("uvicorn.error")


def init_observability() -> bool:
    load_dotenv()
    enabled = os.getenv("LANGSMITH_TRACING", "").lower() == "true" and bool(os.getenv("LANGSMITH_API_KEY"))
    if enabled:
        log.info("LangSmith activo, proyecto '%s'", os.getenv("LANGSMITH_PROJECT", "default"))
    else:
        os.environ["LANGSMITH_TRACING"] = "false"
        log.warning("LangSmith desactivado: no se enviarán trazas.")
    return enabled


def trace_config(job_id: str, phase: str) -> dict:
    """Config de LangGraph: thread_id para el checkpoint y metadatos para filtrar trazas."""
    return {
        "configurable": {"thread_id": job_id},
        "run_name": f"multiagente-{phase}",
        "tags": ["pre-entrega7", phase],
        "metadata": {"job_id": job_id, "thread_id": job_id},
    }


def flush_traces() -> None:
    """Envía las trazas pendientes antes de apagar la API."""
    if os.getenv("LANGSMITH_TRACING") == "true":
        from langchain_core.tracers.langchain import wait_for_all_tracers

        wait_for_all_tracers()
