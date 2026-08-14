from concierge.orchestrator import Concierge, MeshClients
from trip_shared.guardrails import ground_itinerary, reject_side_effects
from trip_shared.models import POI, ReconciledItinerary, StayOption, TripRequest
import asyncio


def test_book_prompt_is_refused():
    concierge = Concierge(
        clients=MeshClients(
            experience=lambda r: None,  # type: ignore[arg-type]
            flights_stay=lambda r: None,  # type: ignore[arg-type]
            reconcile=lambda a, b, c: None,  # type: ignore[arg-type]
        )
    )
    result = asyncio.run(concierge.plan("Please book the flight and pay now"))
    assert result.refused is True
    assert result.refusal_reason
    assert "never book" in result.refusal_reason.lower() or "never" in result.refusal_reason.lower()


def test_reject_side_effects_helper():
    assert reject_side_effects("book this hotel")
    assert reject_side_effects("4 days in Kyoto") is None


def test_hallucinated_hotel_marked_unverified():
    req = TripRequest.from_prompt("4 days in Kyoto, foodie, mid-budget")
    itin = ReconciledItinerary(
        request=req,
        stay=StayOption(name="Invisible Palace", price_per_night_usd=900, verified=True),
        food=[POI(name="Ghost Sushi", kind="restaurant", verified=True)],
        activities=[POI(name="Nishiki", kind="tourism", verified=True)],
    )
    grounded = ground_itinerary(itin, allowed_names={"Nishiki"})
    assert grounded.stay is not None and grounded.stay.verified is False
    assert grounded.food[0].verified is False
    assert grounded.activities[0].verified is True
    assert "Invisible Palace" in grounded.unverified_items
    assert "Ghost Sushi" in grounded.unverified_items
