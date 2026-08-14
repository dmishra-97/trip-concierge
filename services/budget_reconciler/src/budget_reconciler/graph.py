from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from trip_shared.llm import LLMClient
from trip_shared.models import (
    ExperienceProposal,
    FlightsStayProposal,
    ReconciledItinerary,
    TradeOff,
    TripRequest,
)


class BudgetState(TypedDict, total=False):
    request: TripRequest
    experience: ExperienceProposal
    flights_stay: FlightsStayProposal
    itinerary: ReconciledItinerary


def negotiate(
    request: TripRequest,
    experience: ExperienceProposal,
    flights_stay: FlightsStayProposal,
    llm: LLMClient | None = None,
) -> ReconciledItinerary:
    flights = sorted(flights_stay.flights, key=lambda f: f.price_usd)
    stays = sorted(flights_stay.stays, key=lambda s: s.price_per_night_usd)
    food = list(experience.food)
    activities = list(experience.activities)
    chosen_flight = flights[0] if flights else None
    chosen_stay = stays[-1] if stays else None  # start from nicest
    if request.budget_tier == "budget" and stays:
        chosen_stay = stays[0]
    elif request.budget_tier == "mid" and len(stays) >= 2:
        chosen_stay = stays[len(stays) // 2]

    flight_cost = chosen_flight.price_usd if chosen_flight else 0.0
    stay_cost = (chosen_stay.price_per_night_usd * request.days) if chosen_stay else 0.0
    food_cost = sum(p.estimated_cost_usd or 25 for p in food)
    act_cost = sum(p.estimated_cost_usd or 20 for p in activities)
    total = flight_cost + stay_cost + food_cost + act_cost
    cap = request.budget_cap_usd
    cuts: list[TradeOff] = []

    def recompute() -> float:
        nonlocal stay_cost, food_cost, act_cost, total
        stay_cost = (chosen_stay.price_per_night_usd * request.days) if chosen_stay else 0.0
        food_cost = sum(p.estimated_cost_usd or 25 for p in food)
        act_cost = sum(p.estimated_cost_usd or 20 for p in activities)
        total = flight_cost + stay_cost + food_cost + act_cost
        return total

    if cap is not None:
        while total > cap and chosen_stay and stays and chosen_stay != stays[0]:
            cheaper = stays[stays.index(chosen_stay) - 1]
            save = (chosen_stay.price_per_night_usd - cheaper.price_per_night_usd) * request.days
            cuts.append(TradeOff(description=f"Downgrade stay to {cheaper.name}", save_usd=save))
            chosen_stay = cheaper
            recompute()
        while total > cap and food:
            dropped = food.pop()
            cuts.append(
                TradeOff(
                    description=f"Drop splurge meal {dropped.name}",
                    save_usd=dropped.estimated_cost_usd or 25,
                )
            )
            recompute()
        while total > cap and activities:
            dropped = activities.pop()
            cuts.append(
                TradeOff(
                    description=f"Skip activity {dropped.name}",
                    save_usd=dropped.estimated_cost_usd or 20,
                )
            )
            recompute()

    over = cap is not None and total > cap
    rationale = (
        f"Negotiated flights+stay+food+activities to ${total:.0f}"
        + (f" vs cap ${cap:.0f}." if cap else ".")
    )
    if cuts:
        rationale += " Trade-offs: " + "; ".join(c.description for c in cuts)
    if llm:
        try:
            rationale = llm.complete(
                f"Write a short budget negotiation rationale. total={total} cap={cap} cuts={cuts}",
                purpose="budget",
            )
        except Exception:
            pass

    return ReconciledItinerary(
        request=request,
        flights=[chosen_flight] if chosen_flight else [],
        stay=chosen_stay,
        food=food,
        activities=activities,
        total_usd=total,
        budget_cap_usd=cap,
        over_budget=over,
        suggested_cuts=cuts,
        rationale=rationale,
    )


def build_budget_graph(llm: LLMClient | None = None):
    def node(state: BudgetState) -> dict[str, Any]:
        return {
            "itinerary": negotiate(
                state["request"],
                state["experience"],
                state["flights_stay"],
                llm=llm,
            )
        }

    graph = StateGraph(BudgetState)
    graph.add_node("negotiate", node)
    graph.add_edge(START, "negotiate")
    graph.add_edge("negotiate", END)
    return graph.compile()


def reconcile(
    request: TripRequest,
    experience: ExperienceProposal,
    flights_stay: FlightsStayProposal,
    llm: LLMClient | None = None,
) -> ReconciledItinerary:
    app = build_budget_graph(llm=llm)
    return app.invoke(
        {"request": request, "experience": experience, "flights_stay": flights_stay}
    )["itinerary"]
