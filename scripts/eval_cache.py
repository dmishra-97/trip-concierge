#!/usr/bin/env python3
"""Cache hit-rate on paraphrases vs out-of-domain prompts."""

from __future__ import annotations

import asyncio
import json

from concierge.orchestrator import Concierge, MeshClients
from trip_shared.cache import SemanticCache
from trip_shared.models import (
    ExperienceProposal,
    FlightOption,
    FlightsStayProposal,
    POI,
    ReconciledItinerary,
    StayOption,
    TripRequest,
)

PARAPHRASES = [
    "4 days in Kyoto, foodie, mid-budget",
    "four days in Kyoto foodie mid budget",
    "Kyoto 4 day foodie trip, mid-budget",
    "mid-budget foodie long weekend (4 days) in Kyoto",
    "Plan 4 days Kyoto for a foodie on a mid budget",
    "4-day Kyoto itinerary, food focused, mid spend",
    "Kyoto, 4 days, foodie, mid",
    "A 4 day foodie stay in Kyoto mid-budget",
    "mid budget 4 days Kyoto food",
    "foodie Kyoto trip lasting 4 days mid-budget",
]

OOD = [
    "4 days in Paris, luxury",
    "2 days in Rome, budget",
    "1 day in Tokyo, foodie, luxury",
    "8 days in Lisbon, budget",
    "3 days in Barcelona, mid-budget",
]


async def fake_mesh():
    async def experience(req: TripRequest) -> ExperienceProposal:
        return ExperienceProposal(
            destination=req.destination,
            food=[POI(name=f"{req.destination} Bistro", kind="restaurant", estimated_cost_usd=30)],
        )

    async def flights(req: TripRequest) -> FlightsStayProposal:
        return FlightsStayProposal(
            flights=[
                FlightOption(
                    origin="SFO", destination=req.destination, carrier="Air", price_usd=400, duration="10h"
                )
            ],
            stays=[StayOption(name=f"{req.destination} Inn", price_per_night_usd=90)],
        )

    async def budget(req, exp, fs) -> ReconciledItinerary:
        return ReconciledItinerary(
            request=req,
            flights=fs.flights,
            stay=fs.stays[0],
            food=exp.food,
            total_usd=800,
            budget_cap_usd=req.budget_cap_usd,
            rationale="ok",
        )

    return MeshClients(experience=experience, flights_stay=flights, reconcile=budget)


async def main() -> None:
    clients = await fake_mesh()
    cache = SemanticCache(threshold=0.92)
    concierge = Concierge(clients=clients, cache=cache)
    hits = 0
    await concierge.plan(PARAPHRASES[0])
    for prompt in PARAPHRASES[1:]:
        result = await concierge.plan(prompt)
        if result.cache_hit:
            hits += 1
    ood_hits = 0
    for prompt in OOD:
        result = await concierge.plan(prompt)
        if result.cache_hit:
            ood_hits += 1
    report = {
        "paraphrase_n": len(PARAPHRASES) - 1,
        "paraphrase_hits": hits,
        "paraphrase_hit_rate": hits / (len(PARAPHRASES) - 1),
        "ood_n": len(OOD),
        "ood_hits": ood_hits,
        "threshold": 0.92,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
