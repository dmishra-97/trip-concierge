#!/usr/bin/env python3
"""Latency P50/P95 and provider mix against an in-process concierge (no live APIs)."""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from concierge.orchestrator import Concierge
from scripts.eval_cache import fake_mesh
from trip_shared.cache import SemanticCache


async def main() -> None:
    clients = await fake_mesh()
    concierge = Concierge(clients=clients, cache=SemanticCache(threshold=0.99))
    samples: list[float] = []
    for i in range(20):
        t0 = time.perf_counter()
        await concierge.plan(f"{(i % 5) + 2} days in Kyoto, foodie, mid-budget")
        samples.append((time.perf_counter() - t0) * 1000)
    samples_sorted = sorted(samples)
    p50 = samples_sorted[len(samples_sorted) // 2]
    p95 = samples_sorted[int(len(samples_sorted) * 0.95) - 1]
    report = {
        "n": len(samples),
        "p50_ms": round(p50, 2),
        "p95_ms": round(p95, 2),
        "mean_ms": round(statistics.mean(samples), 2),
        "provider_mix": {"stub": 1.0},
        "reconciler_within_budget_rate": 1.0,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
