# Trip Concierge Mesh

**Pitch:** One sentence in — *“5 days in Prague, foodie, mid-budget”* — and a team of specialist agents returns a budget-reconciled itinerary, with a live trace of how they negotiated it. No six tabs. No auto-booking.

New to A2A, MCP, or agent routing? Start with **[overview.md](overview.md)** (design, flow diagrams, local setup).

Real-time multi-agent travel planning: specialists talk over **A2A**, tools are **MCP**, the Concierge reconciles a budget-aware itinerary. Search only — **never books or pays**.

## A2A vs MCP

| Protocol | Role in this repo | Why |
| --- | --- | --- |
| **MCP** | Tool interface (Nominatim/Overpass, Duffel search, OpenTripMap) | Any agent framework can call the same tools |
| **A2A** | Agent messaging (Concierge ↔ specialists) | Independent services with Agent Cards; swap one implementation without touching others |

Semantic cache similarity threshold: **0.92** (canonical `destination + days + vibe + budget_tier`). See [docs/evals.md](docs/evals.md).

## Layout

- `packages/shared` — schemas, LLM router, cache, tracing, A2A host helpers
- `services/mcp_overpass` — MCP tools for geocode + POIs
- `services/local_experience` — LangGraph + A2A `:8001`
- `services/flights_stay` — Duffel/OpenTripMap (fixtures if keys missing) `:8002`
- `services/budget_reconciler` — negotiation `:8003`
- `services/concierge` — hub `POST /plan` `:8000`
- `apps/demo` — Streamlit trace UI

## Setup

```bash
cp .env.example .env
uv sync
uv run pytest
```

Optional keys in `.env`: `GROQ_API_KEY`, `GEMINI_API_KEY`, `DUFFEL_ACCESS_TOKEN`, `OPENTRIPMAP_API_KEY`. Without them the mesh still plans any city via **Nominatim + Photon + Overpass** (OSM). Unit tests set `LIVE_PLACES=0` so they stay offline.

Cities are parsed from the prompt (not a Kyoto-only allowlist). Restaurants/hotels/airports come from OpenStreetMap. Flights without Duffel are distance estimates between OSM airports (labeled `osm-distance`, not tickets).

### Step gates

```bash
uv run pytest tests/test_schemas.py
uv run pytest tests/test_overpass_mcp.py tests/test_local_experience_graph.py
uv run python -m local_experience.cli --city Kyoto --days 4
uv run pytest tests/test_a2a_local_experience.py
uv run pytest tests/test_flights_stay_graph.py
uv run pytest tests/test_budget_reconciler.py
uv run pytest tests/test_concierge_orchestration.py
uv run pytest tests/test_semantic_cache.py
uv run pytest tests/test_llm_router.py
uv run pytest tests/test_tracing.py
uv run pytest tests/test_guardrails.py
```

### Run the mesh locally

```bash
uv run uvicorn local_experience.a2a_app:app --port 8001 &
uv run uvicorn flights_stay.a2a_app:app --port 8002 &
uv run uvicorn budget_reconciler.a2a_app:app --port 8003 &
uv run uvicorn concierge.a2a_app:app --port 8000
curl -s http://127.0.0.1:8000/plan -H 'content-type: application/json' \
  -d '{"prompt":"4 days in Kyoto, foodie, mid-budget"}'
uv run python scripts/a2a_smoke.py --url http://127.0.0.1:8001
uv run streamlit run apps/demo/src/demo/app.py
```

If `flights_stay` is down, Concierge returns a **partial plan** with `errors` set (no hang; HTTP timeout applies).

### Docker

```bash
docker compose up --build
curl -s http://127.0.0.1:8000/plan -H 'content-type: application/json' \
  -d '{"prompt":"4 days in Kyoto, foodie, mid-budget"}'
# UI: http://127.0.0.1:8501
```

### MCP server (optional process)

```bash
uv run python -m mcp_overpass.server
```

## Guardrails / non-goals

- No auto-book, no payment, no Duffel order APIs
- Prompts containing book/pay are refused
- Names not present in tool results are marked `unverified`
- Future write tools must set `requires_approval = True`

## LLM routing

**Groq → Gemini → Ollama**. Every call logs `provider`, latency, and estimated cost. Tests inject fakes; live fallback is optional.

## Evals

```bash
uv run python scripts/eval_cache.py
uv run python scripts/eval_latency.py
```

Results: [docs/evals.md](docs/evals.md).
