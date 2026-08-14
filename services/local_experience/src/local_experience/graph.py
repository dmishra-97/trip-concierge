from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from mcp_overpass.tools import OverpassClient
from trip_shared.llm import LLMClient
from trip_shared.models import ExperienceProposal, ItineraryProposal, POI, TripRequest


class ExperienceState(TypedDict, total=False):
    request: TripRequest
    lat: float
    lon: float
    pois: list[POI]
    proposal: ExperienceProposal


def _pick(pois: list[POI], kinds: set[str], limit: int) -> list[POI]:
    picked = [p for p in pois if p.kind in kinds]
    if not picked:
        picked = pois[:]
    return picked[:limit]


def build_experience_graph(
    tools: OverpassClient | None = None,
    llm: LLMClient | None = None,
):
    tools = tools or OverpassClient()
    llm = llm or LLMClient()

    def geocode(state: ExperienceState) -> dict[str, Any]:
        req = state["request"]
        try:
            point = tools.geocode_place(req.destination)
            return {"lat": point.lat, "lon": point.lon}
        except LookupError:
            return {"lat": None, "lon": None}

    def fetch_pois(state: ExperienceState) -> dict[str, Any]:
        if state.get("lat") is None or state.get("lon") is None:
            return {"pois": []}
        amenities = ["restaurant", "cafe", "tourism"]
        pois = tools.find_pois(state["lat"], state["lon"], amenities=amenities)
        return {"pois": pois}

    def draft(state: ExperienceState) -> dict[str, Any]:
        req = state["request"]
        pois = state.get("pois") or []
        food_kinds = {"restaurant", "cafe"} if req.vibe == "foodie" else {"restaurant", "cafe"}
        food_n = min(req.days * 2, 8) if req.vibe == "foodie" else min(req.days, 4)
        food = _pick(pois, food_kinds, food_n)
        activities = _pick([p for p in pois if p not in food], {"attraction", "museum", "tourism"}, req.days)
        if not food and not activities:
            food = [
                POI(
                    name=f"{req.destination} Market Stall",
                    kind="restaurant",
                    source="heuristic",
                    verified=False,
                    estimated_cost_usd=25,
                )
            ]
        food_cost = sum(p.estimated_cost_usd or 25 for p in food)
        act_cost = sum(p.estimated_cost_usd or 20 for p in activities)
        notes = f"{req.vibe} plan for {req.days} days in {req.destination}"
        if llm is not None:
            try:
                notes = llm.complete(
                    f"One sentence itinerary vibe for {req.model_dump_json()} "
                    f"food={[p.name for p in food]} activities={[p.name for p in activities]}",
                    purpose="local_experience",
                )
            except Exception:
                pass
        proposal = ExperienceProposal(
            destination=req.destination,
            food=food,
            activities=activities,
            estimated_food_usd=food_cost,
            estimated_activities_usd=act_cost,
            notes=notes,
        )
        return {"proposal": proposal}

    graph = StateGraph(ExperienceState)
    graph.add_node("geocode", geocode)
    graph.add_node("fetch_pois", fetch_pois)
    graph.add_node("draft", draft)
    graph.add_edge(START, "geocode")
    graph.add_edge("geocode", "fetch_pois")
    graph.add_edge("fetch_pois", "draft")
    graph.add_edge("draft", END)
    return graph.compile()


def plan_experience(
    request: TripRequest,
    tools: OverpassClient | None = None,
    llm: LLMClient | None = None,
) -> ExperienceProposal:
    app = build_experience_graph(tools=tools, llm=llm)
    result = app.invoke({"request": request})
    return result["proposal"]


def plan_from_prompt(prompt: str, **kwargs: Any) -> ItineraryProposal:
    request = TripRequest.from_prompt(prompt)
    exp = plan_experience(request, **kwargs)
    return ItineraryProposal(kind="experience", experience=exp, notes=exp.notes)
