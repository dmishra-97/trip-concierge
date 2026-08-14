from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from flights_stay.tools import MissingApiKeyError, TravelTools
from trip_shared.llm import LLMClient
from trip_shared.models import FlightsStayProposal, TripRequest


class FSState(TypedDict, total=False):
    request: TripRequest
    proposal: FlightsStayProposal


def build_flights_stay_graph(tools: TravelTools | None = None, llm: LLMClient | None = None):
    tools = tools or TravelTools()
    llm = llm or LLMClient(stub=lambda _: "Prefer the cheaper flight unless duration is extreme.")

    def search(state: FSState) -> dict[str, Any]:
        req = state["request"]
        origin = req.origin or "SFO"
        try:
            flights = tools.search_flights(origin, req.destination, req.days)
        except MissingApiKeyError as exc:
            return {
                "proposal": FlightsStayProposal(
                    error=str(exc),
                    notes="Refusing to hallucinate flights without Duffel credentials or fixtures.",
                )
            }
        stays = tools.search_stays(req.destination)
        flight_cost = min((f.price_usd for f in flights), default=0.0)
        stay_cost = min((s.price_per_night_usd for s in stays), default=0.0) * req.days
        notes = "Search-only: never books or pays."
        try:
            notes = llm.complete(
                f"One sentence stay/flight tradeoff for {req.destination}: "
                f"flights={[f.carrier for f in flights]} stays={[s.name for s in stays]}",
                purpose="flights_stay",
            )
        except Exception:
            pass
        return {
            "proposal": FlightsStayProposal(
                flights=flights,
                stays=stays,
                estimated_flights_usd=flight_cost,
                estimated_stay_usd=stay_cost,
                notes=notes,
            )
        }

    graph = StateGraph(FSState)
    graph.add_node("search", search)
    graph.add_edge(START, "search")
    graph.add_edge("search", END)
    return graph.compile()


def plan_flights_stay(
    request: TripRequest,
    tools: TravelTools | None = None,
    llm: LLMClient | None = None,
) -> FlightsStayProposal:
    app = build_flights_stay_graph(tools=tools, llm=llm)
    return app.invoke({"request": request})["proposal"]
