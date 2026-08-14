from starlette.testclient import TestClient

from budget_reconciler.a2a_app import create_app as budget_app
from flights_stay.a2a_app import create_app as flights_app


def test_flights_stay_card_and_plan():
    client = TestClient(flights_app())
    card = client.get("/.well-known/agent.json")
    assert card.status_code == 200
    assert "Flights" in card.json()["name"]
    planned = client.post("/plan", json={"prompt": "4 days in Kyoto, foodie, mid-budget"})
    assert planned.status_code == 200
    assert planned.json()["flights"]


def test_budget_card():
    client = TestClient(budget_app())
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/.well-known/agent.json").status_code == 200
