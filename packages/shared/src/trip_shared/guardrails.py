from __future__ import annotations

import re

from trip_shared.models import POI, PlanResult, ReconciledItinerary, StayOption, TripRequest

BOOKING_PATTERNS = re.compile(
    r"\b(book|pay|purchase|charge (my|the) card|place an order|auto-book)\b",
    re.IGNORECASE,
)


class GuardrailError(ValueError):
    pass


def reject_side_effects(prompt: str) -> str | None:
    if BOOKING_PATTERNS.search(prompt or ""):
        return "This mesh never books or pays. Search and propose only; a human must approve side effects."
    return None


def validate_request(request: TripRequest) -> None:
    if not request.destination.strip():
        raise GuardrailError("destination is required")
    if request.days < 1:
        raise GuardrailError("days must be >= 1")


def ground_itinerary(
    itinerary: ReconciledItinerary,
    allowed_names: set[str],
) -> ReconciledItinerary:
    unverified: list[str] = []

    def check_poi(item: POI) -> POI:
        if item.name not in allowed_names:
            unverified.append(item.name)
            return item.model_copy(update={"verified": False})
        return item.model_copy(update={"verified": True})

    food = [check_poi(p) for p in itinerary.food]
    activities = [check_poi(p) for p in itinerary.activities]
    stay: StayOption | None = itinerary.stay
    if stay and stay.name not in allowed_names:
        unverified.append(stay.name)
        stay = stay.model_copy(update={"verified": False})
    return itinerary.model_copy(
        update={
            "food": food,
            "activities": activities,
            "stay": stay,
            "unverified_items": unverified,
        }
    )


def refuse_plan(reason: str) -> PlanResult:
    return PlanResult(refused=True, refusal_reason=reason, errors=[reason])
