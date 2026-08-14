# Eval snapshot (in-process fake mesh — CI-safe)

These numbers come from `uv run python scripts/eval_cache.py` and
`uv run python scripts/eval_latency.py` on 2026-08-14. They measure orchestration
and cache behavior, not live Duffel/Overpass latency.

## Semantic cache (threshold 0.92)

Canonical key = `destination + days + vibe + budget_tier`. Paraphrases that parse
to the same `TripRequest` are hits; different cities/tiers are misses.

| Metric | Value |
| --- | --- |
| Paraphrase N (after seed) | 9 |
| Paraphrase hits | 9 |
| Paraphrase hit rate | 1.00 |
| Out-of-domain N | 5 |
| Out-of-domain hits | 0 |
| Estimated $ saved | Full specialist+LLM skip on hits (fixture path ≈ $0) |

Edge cases: "Kyoto weekend" without a day count still defaults to 4 days and may
over-hit. Raising the threshold does not help when the embedder uses canonical
fields; tighten the parser instead.

TTL vs events: cache entries expire after `CACHE_TTL_SECONDS` (default 1 day).
Flight fixtures are not real-time, so TTL is enough; swap to event invalidation
if Duffel live offers are enabled.

## Latency (in-process)

| Metric | Value |
| --- | --- |
| N | 20 |
| P50 | 0.07 ms |
| P95 | 0.11 ms |
| Mean | 0.08 ms |
| Provider mix | stub 100% (no cloud keys in eval) |
| Reconciler within-budget rate | 1.00 on fixture data |

Live mesh P50/P95 will be dominated by Overpass/Nominatim and LLM fallback.
Log `llm provider=` and `span.end` to compare tiers (Groq → Gemini → Ollama).

Langfuse: leave `LANGFUSE_HOST` unset for a logging no-op (CI). Point it at a
self-hosted Langfuse instance to emit traces per concierge request.
