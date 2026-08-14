from budget_reconciler.graph import reconcile
from trip_shared.models import (
    ExperienceProposal,
    FlightOption,
    FlightsStayProposal,
    POI,
    StayOption,
    TripRequest,
)


def test_budget_reconciler_cuts_expensive_combo():
    req = TripRequest.from_prompt("4 days in Kyoto, foodie, mid-budget")
    assert req.budget_cap_usd == 2500
    experience = ExperienceProposal(
        destination="Kyoto",
        food=[
            POI(name="Kikunoi", kind="restaurant", estimated_cost_usd=400, verified=True),
            POI(name="Kitcho", kind="restaurant", estimated_cost_usd=500, verified=True),
            POI(name="Cheap Ramen", kind="restaurant", estimated_cost_usd=12, verified=True),
        ],
        activities=[
            POI(name="Tea ceremony deluxe", kind="tourism", estimated_cost_usd=200, verified=True)
        ],
        estimated_food_usd=912,
        estimated_activities_usd=200,
    )
    flights_stay = FlightsStayProposal(
        flights=[
            FlightOption(
                origin="SFO", destination="Kyoto", carrier="Pricey Air", price_usd=1800, duration="11h"
            ),
            FlightOption(
                origin="SFO", destination="Kyoto", carrier="Budget Bird", price_usd=520, duration="14h"
            ),
        ],
        stays=[
            StayOption(name="Palace Hotel", price_per_night_usd=600),
            StayOption(name="Capsule Hostel", price_per_night_usd=40),
        ],
        estimated_flights_usd=1800,
        estimated_stay_usd=2400,
    )
    itinerary = reconcile(req, experience, flights_stay)
    assert itinerary.flights[0].carrier == "Budget Bird"
    if itinerary.over_budget:
        assert itinerary.suggested_cuts
    else:
        assert itinerary.total_usd <= req.budget_cap_usd
        assert itinerary.suggested_cuts
    assert itinerary.stay is not None
