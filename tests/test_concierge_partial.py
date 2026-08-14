import asyncio

from concierge.orchestrator import Concierge, MeshClients
from trip_shared.cache import SemanticCache
from trip_shared.models import ExperienceProposal, POI, ReconciledItinerary, TripRequest
from trip_shared.models import FlightsStayProposal


def test_partial_plan_when_flights_fail():
    async def experience(req: TripRequest) -> ExperienceProposal:
        return ExperienceProposal(
            destination=req.destination,
            food=[POI(name="Nishiki", kind="restaurant", estimated_cost_usd=20)],
        )

    async def flights(req: TripRequest) -> FlightsStayProposal:
        raise TimeoutError("flights_stay unreachable")

    async def budget(req, exp, fs) -> ReconciledItinerary:
        return ReconciledItinerary(
            request=req,
            food=exp.food,
            total_usd=20,
            budget_cap_usd=req.budget_cap_usd,
            rationale="Partial: no flights",
        )

    clients = MeshClients(experience=experience, flights_stay=flights, reconcile=budget)
    concierge = Concierge(clients=clients, cache=SemanticCache(threshold=0.99))
    result = asyncio.run(concierge.plan("4 days in Kyoto, foodie, mid-budget"))
    assert result.itinerary is not None
    assert any("flights_stay" in e for e in result.errors)
    assert result.itinerary.rationale
