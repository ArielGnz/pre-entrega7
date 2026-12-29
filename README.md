# API de producción y monitoreo activo (Pre-entrega 7)

API REST asíncrona (FastAPI) que expone el orquestador multi-agente del Módulo 6 (LangGraph, topología
Supervisor), con estado y checkpoints en Redis, trazas en LangSmith y aprobación humana (HITL).

## Estructura

```
app/
  main.py            # FastAPI: POST /tasks, GET /tasks/{id}, GET /health
  worker.py          # tareas asyncio en segundo plano + estado de cada trabajo en Redis
  graph.py           # grafo del M6 + nodos de aprobación y publicación (AsyncRedisSaver)
  hitl.py            # interrupt() + POST /tasks/{id}/approve
  observability.py   # LangSmith
  agents/            # supervisor, research_agent, analyst_agent, validation
  state.py, tools.py, rubric.py, llm.py
scripts/load_test.py # 5 peticiones concurrentes
screenshots/         # evidencia del dashboard
```

## Grafo

```mermaid
graph TD
    START --> supervisor
    supervisor --> research_agent --> supervisor
    supervisor --> analyst_agent --> supervisor
    supervisor --> validation --> supervisor
    supervisor -->|fin, no crítica| END
    supervisor -->|fin, crítica| human_approval
    human_approval -->|aprobada| publish_report --> END
    human_approval -->|rechazada| END
```

## Puesta en marcha

Requisitos: Python 3.12+, **Redis 8+ o Redis Stack** (el checkpointer usa JSON y búsqueda), una clave
de OpenAI y otra de LangSmith.

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # completar las claves
```

**Redis**, a elegir:

- Redis Cloud (plan gratuito): crear una base y poner su URL en `REDIS_URL`.
- Docker: `docker run -d -p 6379:6379 redis:8` y `REDIS_URL=redis://localhost:6379`.

**API**:

```bash
uvicorn app.main:app --port 8000     # documentación interactiva en http://127.0.0.1:8000/docs
```

Alternativa con Docker Compose (API + Redis): `docker compose up --build`.
*La configuración de Compose se incluye como referencia; no fue probada.*

## Uso

```bash
curl -X POST http://127.0.0.1:8000/tasks -H "Content-Type: application/json" \
     -d '{"task": "Que region vendio mas en 2024?"}'
# 202 {"job_id": "...", "status": "PENDING", "requires_approval": false}

curl http://127.0.0.1:8000/tasks/<job_id>
```

| Estado | Significado |
|---|---|
| `PENDING` | encolado |
| `RUNNING` | el grafo se está ejecutando |
| `AWAITING_APPROVAL` | pausado hasta recibir la decisión humana |
| `COMPLETED` | terminado |
| `REJECTED` | la persona rechazó la publicación |
| `FAILED` | hubo una excepción o timeout; el detalle está en `error` |

## Human-in-the-loop

Una tarea es **crítica** si produce efectos secundarios: se envía `"publish": true` o el texto pide
publicar, enviar, compartir o borrar. El grafo termina el análisis, se detiene en `human_approval` con
`interrupt()` y guarda el checkpoint en Redis. La publicación (un archivo en `published/`) solo ocurre
si se aprueba:

```bash
curl -X POST http://127.0.0.1:8000/tasks -H "Content-Type: application/json" \
     -d '{"task": "Que region vendio mas en 2024?", "publish": true}'
# esperar el estado AWAITING_APPROVAL y decidir:
curl -X POST http://127.0.0.1:8000/tasks/<job_id>/approve -H "Content-Type: application/json" \
     -d '{"approved": true, "comment": "ok"}'
```

Una segunda decisión sobre el mismo trabajo responde `409`.

## Prueba de carga (5 peticiones concurrentes)

Con la API levantada:

```bash
python scripts/load_test.py
```

En LangSmith, el proyecto indicado en `LANGSMITH_PROJECT` muestra una traza por trabajo, con sus nodos,
tokens, costo y latencia.

## Capturas

Corrida de las 5 peticiones concurrentes (proyecto `pre-entrega7-carga` en LangSmith). Latencia p95:
**37,2 s**. Costo por ejecución: entre **US$0,0010 y US$0,0028**. El nodo que más tokens consume es
`analyst_agent`, y la latencia se concentra en las llamadas al LLM.

### Trazas y costo por ejecución
![Trazas y costo](screenshots/01-trazas-costo.png)

### Detalle de una traza
![Detalle de traza](screenshots/02-detalle-traza.png)

### Latencia p95
![Latencia p95](screenshots/03-latencia-p95.png)

### Aprobación humana (reanudación del grafo)
![Aprobación humana](screenshots/04-aprobacion-humana.png)

## Decisiones de diseño

- **Sin bloqueo del event loop:** Redis se usa con cliente asíncrono y el grafo con `ainvoke`; los nodos
  síncronos corren en un threadpool.
- **Worker en el mismo proceso** (`asyncio`): suficiente para esta etapa. Si la API se reinicia, los
  trabajos a medias pasan a `FAILED`. Está pensado para un solo proceso de Uvicorn.
- **TTL de 24 h** en trabajos y checkpoints, para no llenar un Redis pequeño.
- **Sin autenticación:** antes de exponer la API, en especial `/approve`, habría que agregarla.

## Cambios sobre el Módulo 6

- El analista recibe los valores válidos de la tabla y, si agota sus pasos, redacta una respuesta en vez
  de devolver la salida cruda de una herramienta.
- Los errores de argumentos en las tools se devuelven al modelo para que los corrija.
- El prompt del validador aclara cómo evaluar las cifras.

Los datos de ventas y la base de conocimiento son **ficticios**, de ejemplo.
