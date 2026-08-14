Trip Concierge Mesh — Project Reference
A real-time, multi-agent travel planning platform built with A2A, MCP, orchestration, and semantic caching — 100% free and open-source stack.

1. Problem statement
Trip planning today means opening 6+ tabs (flights, hotels, restaurants, activities, budget spreadsheets) and manually reconciling them yourself. Existing AI trip planners are single-agent chatbots that call a few tools and dump a list — they don't reason about trade-offs across domains (e.g., "if we splurge on the hotel, where does the food budget shrink?"), they don't remember your taste over time, and they re-run the full expensive pipeline for every near-duplicate request.
Trip Concierge Mesh solves this by modeling trip planning the way a real travel agency team would: independent specialists (flights/stay, local experience, budget) who each own their own tools, communicate over an open agent-to-agent protocol, and negotiate a final plan together — with a caching layer so repeated or similar requests don't re-trigger the full multi-agent pipeline every time.
Core product goal: given "4 days in Kyoto, foodie, mid-budget", return a reconciled itinerary (flights + stay + food/activities within budget) in one request, with full visibility into how the agents arrived at it.
What this project is meant to prove (for an Agentic AI Developer role):
* Can build agents that talk to each other, not just call tools (A2A)
* Can build clean, reusable tool interfaces any agent framework can call (MCP)
* Understands cost/latency control in production (semantic caching, multi-model routing)
* Can design multi-agent orchestration with real negotiation, not just sequential chaining
* Understands production concerns: observability, guardrails, containerized deployment

2. System architecture (recap)
User → Concierge agent (A2A hub, publishes Agent Card)
           │
           ├──► Flights & Stay agent   (own MCP tools: Duffel, OpenTripMap/Overpass)
           ├──► Local Experience agent (own MCP tools: Overpass, OpenTripMap)
           └──► Budget Reconciler agent (negotiates trade-offs across proposals)

Semantic cache (Qdrant) sits in front of:
  - the Concierge (cache whole trip requests)
  - each specialist's expensive tool/LLM calls (cache sub-queries)
Each agent is an independently deployable FastAPI + Docker service with its own signed Agent Card, discoverable and callable over A2A — so any one of them could be swapped for a third-party implementation without touching the others.

3. Tech stack — all free / open-source
Agent orchestration & protocols
Component	Tool	License / Cost	Notes
Agent orchestration (per-agent logic)	LangGraph	Open source	Graph/state-machine based — most in-demand orchestration pattern
Agent-to-agent protocol	a2a-sdk (official Python SDK)	Apache 2.0, free	pip install a2a-sdk. Implements A2A Protocol Spec v1.0. Repo: a2aproject/a2a-python
Tool invocation protocol	MCP (official Python SDK, Anthropic)	Apache 2.0, free	Each specialist agent exposes its own tools as an MCP server
A2A validation/testing	a2a-inspector	Open source, free	Official tool to verify your agent is A2A-compliant before wiring up the mesh
A2A samples/reference	a2aproject/a2a-samples	Open source	Working Python examples to bootstrap from
LLM inference (multi-model routing)
Component	Tool	Free tier limits	Notes
Fast/cheap inference	Groq	30 RPM, ~14,400 RPD (model-dependent), no credit card	Runs open-source models (Llama 3.3 70B) extremely fast — good default path
High-capability fallback	Google AI Studio (Gemini 2.5 Flash)	~1,500 requests/day, 1M token context, no credit card	Use for complex reasoning steps (e.g., Budget Reconciler negotiation logic)
Local, zero rate-limit fallback	Ollama (Llama 3.1/3.3 8B)	Free forever, local compute only	Use as the "cheapest possible" rung in your cost-aware routing logic
Model variety / testing	OpenRouter (:free models)	20 RPM, 50–1000 RPD depending on credit history	Optional — useful if you want to A/B test models
Caveat: free tiers change without notice — build a fallback chain (Groq → Gemini → Ollama) rather than depending on a single provider, and log which tier served each request. This is itself a good interview talking point.
Data sources (travel domain)
Component	Tool	Cost	Notes
Flights	Duffel (test mode)	Free (sandbox)	Realistic API shape; test data isn't real pricing/schedules
POIs / attractions / restaurants / hotels metadata	OpenTripMap API	Free tier	10M+ POIs worldwide, integrates OSM + Wikidata + Wikipedia
Restaurants/cafes/amenities by tag	Overpass API (OpenStreetMap)	Free, no key, no billing	Query by amenity tag (e.g., restaurant, cafe) within a radius
Geocoding (place name → coordinates)	Nominatim (OpenStreetMap)	Free	Needed to anchor Overpass/OpenTripMap queries
Memory, caching & data layer
Component	Tool	Cost	Notes
Vector DB (RAG + semantic cache + taste memory)	Qdrant (self-hosted via Docker) or Chroma (embedded)	Free, open source	Use separate collections: trip_cache, subquery_cache, user_taste_memory
Embeddings	sentence-transformers (local)	Free, runs on CPU	No API cost; alternative: Google's free embedding endpoint
Cache metadata / task queue	Redis (self-hosted)	Free, open source	Backs semantic cache TTLs and A2A long-running task state
Observability, deployment & demo
Component	Tool	Cost	Notes
Tracing / evals	Langfuse (self-host) or Arize Phoenix	Free, open source	Full trace of agent steps, tool calls, cache hit/miss, cost per request
API layer	FastAPI	Free, open source	Each agent = one FastAPI app wrapped as an A2A server
Containerization	Docker + Docker Compose	Free	One container per agent — proves independent deployability
Demo/trace UI	Streamlit or a small Next.js app	Free	Shows agent-to-agent trace live, not just the final answer
4. Build order checklist
* [ ] 1. Stand up one MCP tool server (Overpass wrapper) + one LangGraph agent calling it directly
* [ ] 2. Wrap that agent as an A2A server (a2a-sdk), verify with a2a-inspector
* [ ] 3. Build the second specialist agent (Flights & Stay — Duffel + OpenTripMap as MCP tools)
* [ ] 4. Build the third specialist agent (Budget Reconciler)
* [ ] 5. Build the Concierge agent: discovers Agent Cards, delegates via SendMessage/SendStreamingMessage, tracks tasks via GetTask/SubscribeToTask
* [ ] 6. Add Qdrant + semantic cache layer (embed query → similarity search → hit/miss → store); tune similarity threshold against a small eval set of paraphrased queries
* [ ] 7. Add multi-model routing (Groq → Gemini → Ollama fallback chain) with per-request cost/latency logging
* [ ] 8. Add Langfuse tracing across all four services
* [ ] 9. Add guardrails: never auto-book/pay, human-approval gate before any side-effecting action, input/output validation
* [ ] 10. Docker Compose the full mesh; write a README explicitly stating which protocol (A2A vs MCP) is doing what and why
* [ ] 11. Build the trace/demo UI showing agent negotiation live
* [ ] 12. Write up your eval results: cache hit rate, $ saved, latency P50/P95, negotiation success rate

5. Key interview talking points this project unlocks
* Why A2A and MCP are complementary, not competing (A2A = agent messaging, MCP = tool invocation)
* How you tuned the semantic cache similarity threshold and what happens at the edge cases
* The cache invalidation strategy you chose (TTL vs event-based) and why
* A specific failure mode you caught (e.g., hallucinated hotel amenity) and the guardrail/eval that catches it
* The cost/latency trade-off your model routing makes, with real numbers from your traces
* Why each agent is an independently deployable service, and what that buys you (swap one implementation without touching the others)
