# Trip Concierge Mesh — Overview

**Pitch:** One sentence in — *“5 days in Prague, foodie, mid-budget”* — and a team of specialist agents returns a budget-reconciled itinerary, with a live trace of how they negotiated it. No six tabs. No auto-booking.

This document is the guided tour: what the product is, what A2A / MCP / routing actually mean, how a request flows, which APIs are used, and how to run it on your laptop.

---

## 1. The problem in one picture

A human trip planner juggles flights, hotels, restaurants, and a spreadsheet. A typical chatbot calls a few tools and dumps a list. It does not ask: *if the hotel is expensive, which meals should we drop?*

This project models a **travel agency floor**:

| Role | What it owns | Port (local) |
| --- | --- | --- |
| **Concierge** | Front desk. Parses the request, delegates, returns the final pack + trace | `8000` |
| **Flights & Stay** | How you get there and where you sleep | `8002` |
| **Local Experience** | Food and activities in the destination | `8001` |
| **Budget Reconciler** | Trade-offs so the total fits the cap | `8003` |

They are **separate processes**. That is the point: you can replace one specialist without rewriting the others.

```mermaid
flowchart LR
  You[You] --> Demo[Streamlit_demo]
  You --> Curl[curl_POST_plan]
  Demo --> Concierge
  Curl --> Concierge
  Concierge --> Cache[Semantic_cache]
  Concierge --> FS[FlightsStay]
  Concierge --> LE[LocalExperience]
  Concierge --> BR[BudgetReconciler]
  FS --> OSM_FS[OSM_airports_hotels]
  LE --> OSM_LE[OSM_restaurants_POIs]
  BR --> FS
  BR --> LE
```

---

## 2. Vocabulary (no prior knowledge required)

### Agent

An **agent** here is a small service that:

1. Reads a structured request (city, days, vibe, budget).
2. Optionally calls an LLM for a short rationale.
3. **Must** call tools for facts (places, airports) instead of inventing hotel names.
4. Returns JSON another agent can consume.

LangGraph is the library that wires those steps as a graph: `geocode → fetch POIs → draft proposal`.

### MCP (Model Context Protocol) — *how an agent uses tools*

Think **USB for tools**. MCP is a standard so *any* agent framework can call `geocode_place` or `find_pois` the same way.

In this repo:

- MCP **defines** the tool surface (Nominatim geocode, Overpass POIs).
- Specialists also import those tools **in-process** for speed.
- You can still run the MCP server as its own process: `uv run python -m mcp_overpass.server`.

**MCP is not how agents talk to each other.** It is how an agent talks to OpenStreetMap (or Duffel).

### A2A (Agent-to-Agent protocol) — *how agents talk to each other*

Think **email + business card for agents**.

Each specialist publishes an **Agent Card** (identity, skills, URL) at:

- `/.well-known/agent.json` (convenience)
- `/.well-known/agent-card.json` (A2A spec)

Another agent discovers that card and sends a **JSON-RPC** `SendMessage` (A2A 1.0), with header `A2A-Version: 1.0`. The specialist runs its graph, writes an **artifact** (the JSON proposal), and marks the **task** complete.

**A2A is not how we query maps.** It is how Concierge asks Flights & Stay for a proposal.

| | A2A | MCP |
| --- | --- | --- |
| Relationship | Agent ↔ agent | Agent ↔ tool / data API |
| Analogy | Colleagues messaging | Calling a calculator |
| In this repo | Concierge ↔ three specialists | Overpass, Nominatim, Photon, optional Duffel |

### Agentic routing (two kinds)

**1. Who should work on this request?**  
Concierge always fans out to Flights & Stay **and** Local Experience, **then** Budget Reconciler. That is orchestration, not a chatbot picking a random tool.

**2. Which LLM should write the one-sentence rationale?**  
`LLMClient` tries **Groq → Gemini → Ollama**. If Groq returns 429/5xx, the next provider runs. Tests inject fakes; without keys, a **stub** is used so the mesh still returns a plan.

```mermaid
flowchart TD
  Prompt[User_prompt] --> Guard[Guardrails_no_book_no_pay]
  Guard -->|ok| Parse[Parse_TripRequest]
  Parse --> Hit{Semantic_cache_hit}
  Hit -->|yes| Done[Return_cached_itinerary]
  Hit -->|no| Fan[Fan_out_specialists]
  Fan --> LE[LocalExperience]
  Fan --> FS[FlightsStay]
  LE --> BR[BudgetReconciler]
  FS --> BR
  BR --> Ground[Mark_unverified_names]
  Ground --> Store[Write_cache]
  Store --> Done
```

---

## 3. End-to-end request flow

Example: `POST /plan` with `{"prompt": "5 days in Prague, foodie, mid-budget"}`.

```mermaid
sequenceDiagram
  participant U as You
  participant C as Concierge_8000
  participant Cache as Semantic_cache
  participant LE as LocalExperience_8001
  participant FS as FlightsStay_8002
  participant BR as Budget_8003
  participant OSM as Nominatim_Overpass_Photon

  U->>C: POST /plan
  C->>C: Refuse if book/pay
  C->>C: Parse city, days, vibe, budget cap
  C->>Cache: Embed canonical key
  alt similar trip already planned
    Cache-->>C: hit
    C-->>U: itinerary plus cache_hit true
  else miss
    C->>LE: POST /plan TripRequest
    LE->>OSM: geocode Prague, restaurants, attractions
    OSM-->>LE: POIs
    LE-->>C: ExperienceProposal
    C->>FS: POST /plan TripRequest
    FS->>OSM: airports, hotels
    OSM-->>FS: IATA plus stays
    FS-->>C: FlightsStayProposal
    C->>BR: both proposals plus budget cap
    BR-->>C: ReconciledItinerary plus trade-offs
    C->>C: Ground names against tool results
    C->>Cache: store
    C-->>U: itinerary plus agent trace
  end
```

**What you get back**

- Chosen (or estimated) flight and stay
- Food and activities with estimated costs
- `total_usd` vs `budget_cap_usd`
- `suggested_cuts` if the first combo was too expensive
- `trace`: which agent ran, duration, errors
- `cache_hit` on a repeat / paraphrase

Concierge currently calls specialists over **HTTP `/plan`** (same JSON the A2A artifact uses). Each service still speaks A2A (`SendMessage` on `/`) so you can inspect them with `scripts/a2a_smoke.py` or an A2A inspector.

If Flights & Stay is down, Concierge **does not hang**: it records `errors`, still asks Budget Reconciler, and returns a **partial plan**.

---

## 4. Technical design

### 4.1 Process and package layout

uv workspace. Shared Pydantic models live in `packages/shared` so A2A / HTTP payloads stay stable.

```text
packages/shared          schemas, LLM router, cache, tracing, A2A host
services/mcp_overpass    Nominatim + Overpass + Photon tools (MCP server)
services/local_experience  LangGraph + A2A + POST /plan
services/flights_stay      LangGraph + A2A + POST /plan
services/budget_reconciler negotiation graph + A2A
services/concierge         hub
apps/demo                  Streamlit
```

Each agent is a Starlette app: A2A JSON-RPC routes + `/health` + `/plan`. Docker Compose runs one container per agent plus Qdrant and Redis.

### 4.2 Parsing the prompt

`TripRequest.from_prompt` is **not** a Kyoto allowlist. It extracts:

- destination from `in …` / `to …` (e.g. Prague, Ho Chi Minh City)
- origin from `from JFK` (default `SFO`)
- days, vibe (`foodie`), budget tier → a numeric cap (mid ≈ $2500)

### 4.3 Data plane (free public APIs)

No Google Maps key required for the default path.

| Need | API | Cost | Used by |
| --- | --- | --- | --- |
| Place name → lat/lon | **Nominatim** (OSM), fallback **Photon** (Komoot) | Free; send a User-Agent | Local Experience, Flights & Stay |
| Restaurants, cafes, attractions | **Overpass** (`overpass-api.de`, mirror `overpass.kumi.systems`) | Free; can throttle | Local Experience |
| Same, if Overpass times out | **Photon** biased to lat/lon (`q=restaurant`) | Free | Local Experience |
| Hotels / hostels | Overpass `tourism=hotel`, Photon `q=hotel` | Free | Flights & Stay |
| Nearby airport IATA | Overpass `aeroway=aerodrome` + `iata=*` | Free | Flights & Stay |
| Live flight offers (optional) | **Duffel** test mode | Free sandbox; not live prices | Flights & Stay if `DUFFEL_ACCESS_TOKEN` set |
| Stay metadata (optional) | **OpenTripMap** | Free key | Flights & Stay if key set |
| Flights with no Duffel | Haversine between OSM airports | Labeled `osm-distance` — **not a ticket** | Flights & Stay |

`LIVE_PLACES=1` (default when you run the apps) hits those APIs. Unit tests set `LIVE_PLACES=0` so CI never waits on Overpass.

### 4.4 Budget negotiation (not a summarizer)

Budget Reconciler starts from the **nicest stay** (or mid-tier) plus specialist food, then **cuts** until under cap: cheaper stay → drop splurge meals → skip activities. It returns `over_budget` + `suggested_cuts` if it still cannot fit.

### 4.5 Semantic cache

Canonical key: `destination + days + vibe + budget_tier` (so paraphrases hit). Embed with a local hash vector (Qdrant optional in Compose). Threshold **0.92**. TTL via settings (`CACHE_TTL_SECONDS`).

### 4.6 Guardrails

- Prompts with book / pay / charge card are **refused**
- Tools are **search-only**; `requires_approval = True` on the travel tool class
- POI/hotel names not in tool results are marked **`unverified`**

### 4.7 Observability

Spans log `span.start` / `span.end`. If `LANGFUSE_HOST` is set, traces are also sent to Langfuse; otherwise it is a no-op (tests still pass).

---

## 5. Run locally

**Prereqs:** Python 3.11+, [uv](https://docs.astral.sh/uv/), optional Docker.

### 5.1 Install

```bash
git clone https://github.com/dmishra-97/trip-concierge.git
cd trip-concierge
git checkout feature/v1-trip-concierge-mesh   # or main, once merged
cp .env.example .env
uv sync
uv run pytest
```

Keys in `.env` are **optional**. Empty keys → OSM path + LLM stub. Set `GROQ_API_KEY` / `GEMINI_API_KEY` if you want real rationales.

### 5.2 One specialist (sanity)

```bash
LIVE_PLACES=1 uv run python -m local_experience.cli --city Prague --days 5 --vibe foodie
```

You should see JSON whose `food` names are Prague venues, not Kyoto fixtures.

### 5.3 Full mesh (four terminals)

```bash
uv run uvicorn local_experience.a2a_app:app --port 8001
uv run uvicorn flights_stay.a2a_app:app --port 8002
uv run uvicorn budget_reconciler.a2a_app:app --port 8003
uv run uvicorn concierge.a2a_app:app --port 8000
```

Then:

```bash
curl -s http://127.0.0.1:8000/plan \
  -H 'content-type: application/json' \
  -d '{"prompt":"5 days in Prague, foodie, mid-budget"}'
```

A2A smoke (Agent Card + `SendMessage`):

```bash
uv run python scripts/a2a_smoke.py --url http://127.0.0.1:8001 \
  --prompt "5 days in Prague, foodie"
```

Demo UI (trace + cache hit/miss):

```bash
uv run streamlit run apps/demo/src/demo/app.py
```

Open http://127.0.0.1:8501 — default prompt can be changed to any city.

### 5.4 Docker Compose

```bash
docker compose up --build
# Concierge: http://127.0.0.1:8000/plan
# UI:        http://127.0.0.1:8501
```

### 5.5 Optional MCP process

```bash
uv run python -m mcp_overpass.server
```

---

## 6. What this is *not*

- Not a booking engine. No payment, no Duffel orders.
- Flight rows without Duffel are **estimates** from map geometry.
- Overpass public instances can be slow; Photon is the fallback so other cities still work.

Further reading: [README.md](README.md) (A2A vs MCP table, evals), [summary.md](summary.md) (original product brief), [docs/evals.md](docs/evals.md).
