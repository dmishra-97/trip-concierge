from local_experience.graph import plan_experience
from mcp_overpass.tools import OverpassClient
from trip_shared.llm import LLMClient
from trip_shared.models import TripRequest


def test_local_experience_graph_fake_mcp_and_llm():
    def fake_get(url, params):
        return [{"display_name": "Kyoto", "lat": "35.0", "lon": "135.0"}]

    def fake_post(url, query):
        return {
            "elements": [
                {"lat": 35.0, "lon": 135.0, "tags": {"name": "Kikunoi", "amenity": "restaurant"}},
                {"lat": 35.0, "lon": 135.0, "tags": {"name": "% Arabica", "amenity": "cafe"}},
                {"lat": 35.0, "lon": 135.0, "tags": {"name": "Fushimi Inari", "tourism": "attraction"}},
            ]
        }

    tools = OverpassClient(get_json=fake_get, post_text=fake_post)
    llm = LLMClient(stub=lambda _: "Foodie walking days around Nishiki and temples.")
    req = TripRequest.from_prompt("4 days in Kyoto, foodie, mid-budget")
    proposal = plan_experience(req, tools=tools, llm=llm)
    assert proposal.destination == "Kyoto"
    assert proposal.food
    assert proposal.activities
    assert proposal.estimated_food_usd > 0
    names = {p.name for p in proposal.food + proposal.activities}
    assert "Kikunoi" in names or "% Arabica" in names
