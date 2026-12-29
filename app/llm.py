"""Selección del LLM. Devuelve None si no hay credenciales (modo offline)."""
import os

from dotenv import load_dotenv

load_dotenv()

TIMEOUT = float(os.getenv("LLM_TIMEOUT", "60"))


def get_llm():
    if os.getenv("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=os.getenv("LLM_MODEL") or "gpt-4o-mini", temperature=0, timeout=TIMEOUT, max_retries=3)
    if os.getenv("ANTHROPIC_API_KEY"):
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model="claude-haiku-5-5", temperature=0, timeout=TIMEOUT, max_retries=3)
    return None
