from trip_shared.models import TripRequest, extract_destination


def test_trip_request_from_prompt_kyoto():
    req = TripRequest.from_prompt("4 days in Kyoto, foodie, mid-budget")
    assert req.destination == "Kyoto"
    assert req.days == 4
    assert req.vibe == "foodie"
    assert req.budget_tier == "mid"
    assert req.budget_cap_usd == 2500.0


def test_trip_request_budget_tier_luxury():
    req = TripRequest.from_prompt("3 days in Paris, luxury")
    assert req.destination == "Paris"
    assert req.budget_tier == "luxury"


def test_extract_destination_not_hardcoded_to_kyoto():
    assert extract_destination("5 days in Prague, foodie") == "Prague"
    assert extract_destination("weekend in New York") == "New York"
    assert extract_destination("Plan 4 days in Hanoi, budget") == "Hanoi"
    assert extract_destination("3 days in Ho Chi Minh City, foodie") == "Ho Chi Minh City"
    req = TripRequest.from_prompt("5 days in Prague, foodie, mid-budget")
    assert req.destination == "Prague"
    assert req.destination != "Kyoto"


def test_origin_from_prompt():
    req = TripRequest.from_prompt("4 days in Lisbon from JFK, foodie")
    assert req.origin == "JFK"
    assert req.destination == "Lisbon"


def test_trip_request_from_prompt_kyoto():
    req = TripRequest.from_prompt("4 days in Kyoto, foodie, mid-budget")
    assert req.destination == "Kyoto"
    assert req.days == 4
    assert req.vibe == "foodie"
    assert req.budget_tier == "mid"
    assert req.budget_cap_usd == 2500.0


def test_trip_request_budget_tier_luxury():
    req = TripRequest.from_prompt("3 days in Paris, luxury")
    assert req.destination == "Paris"
    assert req.budget_tier == "luxury"
