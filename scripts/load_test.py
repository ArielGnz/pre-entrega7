"""Prueba de carga: 5 peticiones concurrentes contra la API.

Uso:  python scripts/load_test.py [--url http://127.0.0.1:8000]
"""
import argparse
import asyncio
import time

import httpx

TASKS = [
    "¿Qué región vendió más en 2024 y qué tendencia de e-commerce lo respalda?",
    "¿Cómo evolucionaron los ingresos de laptops entre 2023 y 2024 y por qué?",
    "Compara las ventas de celulares entre la región Norte y la región Este.",
    "¿Por qué la región Sur vende menos laptops? Apóyate en datos y fuentes.",
    "¿Qué producto creció más en unidades en 2024 y qué tendencia lo explica?",
]


async def run_one(client: httpx.AsyncClient, task: str) -> dict:
    start = time.perf_counter()
    r = await client.post("/tasks", json={"task": task})
    r.raise_for_status()
    job_id = r.json()["job_id"]
    accepted = time.perf_counter() - start
    while True:
        job = (await client.get(f"/tasks/{job_id}")).raise_for_status().json()
        if job["status"] not in ("PENDING", "RUNNING"):
            break
        if time.perf_counter() - start > 300:
            job["status"] = "TIMEOUT"
            break
        await asyncio.sleep(1)
    return {"job_id": job_id, "status": job["status"], "accepted": accepted,
            "total": time.perf_counter() - start, "error": job.get("error")}


async def main(url: str) -> None:
    async with httpx.AsyncClient(base_url=url, timeout=30) as client:
        results = await asyncio.gather(*(run_one(client, t) for t in TASKS))
    for x in results:
        print(f"{x['job_id']}  {x['status']:<10} aceptada en {x['accepted']:.2f}s  "
              f"terminada en {x['total']:.1f}s  {x['error'] or ''}")
    totals = sorted(x["total"] for x in results)
    # p95 por interpolación lineal (el dato oficial es el del dashboard de LangSmith).
    pos = 0.95 * (len(totals) - 1)
    low = int(pos)
    p95 = totals[low] + (totals[min(low + 1, len(totals) - 1)] - totals[low]) * (pos - low)
    print(f"\nLatencia p95 vista por el cliente: {p95:.1f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    asyncio.run(main(parser.parse_args().url))
