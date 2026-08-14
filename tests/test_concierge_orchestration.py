import asyncio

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


def test_concierge_calls_specialists_then_budget():
    order: list[str] = []

    async def experience(req: TripRequest) -> ExperienceProposal:
        order.append("local_experience")
        return ExperienceProposal(
            destination=req.destination,
            food=[POI(name="Nishiki", kind="restaurant", estimated_cost_usd=20)],
            activities=[POI(name="Fushimi", kind="tourism", estimated_cost_usd=10)],
        )

    async def flights(req: TripRequest) -> FlightsStayProposal:
        order.append("flights_stay")
        return FlightsStayProposal(
            flights=[
                FlightOption(
                    origin="SFO", destination=req.destination, carrier="Sandbox", price_usd=500, duration="12h"
                )
            ],
            stays=[StayOption(name="Inn", price_per_night_usd=80)],
        )

    async def budget(req, exp, fs) -> ReconciledItinerary:
        order.append("budget_reconciler")
        return ReconciledItinerary(
            request=req,
            flights=fs.flights,
            stay=fs.stays[0],
            food=exp.food,
            activities=exp.activities,
            total_usd=900,
            budget_cap_usd=req.budget_cap_usd,
            over_budget=False,
            rationale="Fits mid-budget.",
        )

    clients = MeshClients(experience=experience, flights_stay=flights, reconcile=budget, call_order=order)
    concierge = Concierge(clients=clients, cache=SemanticCache(threshold=0.99))
    result = asyncio.run(concierge.plan("4 days in Kyoto, foodie, mid-budget"))
    assert order == ["local_experience", "flights_stay", "budget_reconciler"]
    assert result.itinerary is not None
    assert result.itinerary.total_usd == 900
    assert not result.cache_hit
