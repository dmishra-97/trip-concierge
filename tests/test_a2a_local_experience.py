from starlette.testclient import TestClient
from trip_shared.a2a_host import jsonrpc_send_message_body
from local_experience.a2a_app import create_app


def test_agent_card_and_plan():
    client = TestClient(create_app())
    card = client.get("/.well-known/agent.json")
    assert card.status_code == 200
    body = card.json()
    assert body["name"] == "Local Experience Agent"
    assert body["skills"]

    well_known = client.get("/.well-known/agent-card.json")
    assert well_known.status_code == 200
    assert well_known.json()["name"] == "Local Experience Agent"

    health = client.get("/health")
    assert health.json()["status"] == "ok"

    planned = client.post("/plan", json={"prompt": "4 days in Kyoto, foodie, mid-budget"})
    assert planned.status_code == 200
    data = planned.json()
    assert data["destination"] == "Kyoto"


def test_a2a_jsonrpc_send_message():
    client = TestClient(create_app())
    payload = jsonrpc_send_message_body("4 days in Kyoto, foodie")
    resp = client.post("/", json=payload, headers={"A2A-Version": "1.0"})
    assert resp.status_code == 200
    body = resp.json()
    assert "error" not in body or body.get("result")
    dumped = str(body)
    assert "Kyoto" in dumped or "experience" in dumped.lower() or "result" in body
