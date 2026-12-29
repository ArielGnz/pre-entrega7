"""Herramientas funcionales usadas por los especialistas."""
import os
import re
import sqlite3
import threading

from langchain_core.tools import tool

# ---------------------------------------------------------------- base de datos
# Base de datos en memoria con datos de EJEMPLO (ficticios) para la demo.
_DB = sqlite3.connect(":memory:", check_same_thread=False)
_DB_LOCK = threading.Lock()  # varios trabajos comparten la conexión
_DB.executescript(
    """
    CREATE TABLE ventas (region TEXT, producto TEXT, anio INTEGER, unidades INTEGER, ingresos REAL);
    INSERT INTO ventas VALUES
      ('Norte','Laptop',2023,120,144000),('Norte','Laptop',2024,150,187500),
      ('Sur','Laptop',2023,90,108000),('Sur','Laptop',2024,85,102000),
      ('Este','Laptop',2023,200,240000),('Este','Laptop',2024,260,325000),
      ('Oeste','Laptop',2023,70,84000),('Oeste','Laptop',2024,95,118750),
      ('Norte','Celular',2023,300,150000),('Norte','Celular',2024,340,176800),
      ('Este','Celular',2023,410,205000),('Este','Celular',2024,520,275600);
    """
)


@tool
def query_sales_db(sql: str) -> str:
    """Ejecuta una consulta SELECT (solo lectura) sobre la tabla
    ventas(region, producto, anio, unidades, ingresos) y devuelve las filas."""
    if not re.match(r"^\s*select\b", sql, re.I) or ";" in sql.strip().rstrip(";"):
        return "ERROR: solo se permite una única sentencia SELECT."
    try:
        with _DB_LOCK:
            cur = _DB.execute(sql)
            cols = [c[0] for c in cur.description]
            rows = cur.fetchall()
        return f"columnas={cols}\n" + "\n".join(str(r) for r in rows)
    except sqlite3.Error as e:
        return f"ERROR SQL: {e}"


# ------------------------------------------------------------------ investigación
_KB = [
    ("Informe Retail Digital 2024 (muestra)", "el e-commerce de electrónica crece más en zonas urbanas densas; la región Este concentra los mayores volúmenes de compra online"),
    ("Panorama Consumo Tech (muestra)", "las laptops de gama media-alta aumentaron su demanda un 20% interanual por el trabajo híbrido"),
    ("Estudio Logística LATAM (muestra)", "la región Sur sufre costos logísticos más altos y menor penetración de entrega rápida, lo que frena sus ventas"),
    ("Reporte Smartphones (muestra)", "los celulares mantienen crecimiento moderado (8-12%) con ciclos de recambio de 2-3 años"),
]


@tool
def search_knowledge_base(query: str) -> str:
    """Busca en la base de conocimiento local (datos de ejemplo) y devuelve
    hasta 4 fragmentos con su fuente. Útil sin internet / sin Tavily."""
    words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 3}
    scored = sorted(
        ((sum(w in (t + " " + b).lower() for w in words), t, b) for t, b in _KB),
        reverse=True,
    )
    hits = [f"[Fuente: {t}] {b}" for _, t, b in scored]  # ordenados por relevancia
    return "\n".join(hits[:4])


def get_research_tools():
    """Tavily si hay API key; si no, la base de conocimiento local."""
    tools = [search_knowledge_base]
    if os.getenv("TAVILY_API_KEY"):
        from langchain_tavily import TavilySearch

        tools.insert(0, TavilySearch(max_results=3))
    return tools


@tool
def compute_stats(values: list[float]) -> str:
    """Devuelve suma, promedio, mínimo, máximo y variación % (último vs primero)."""
    if not values:
        return "ERROR: lista vacía"
    var = (values[-1] - values[0]) / values[0] * 100 if values[0] else float("nan")
    return (f"suma={sum(values):.2f} promedio={sum(values)/len(values):.2f} "
            f"min={min(values):.2f} max={max(values):.2f} variacion_pct={var:.1f}%")


ANALYST_TOOLS = [query_sales_db, compute_stats]
