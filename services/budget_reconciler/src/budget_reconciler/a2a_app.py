from __future__ import annotations

import json

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from budget_reconciler.graph import reconcile
from trip_shared.a2a_host import build_a2a_app, card_dict, health_route, make_agent_card
from trip_shared.models import ExperienceProposal, FlightsStayProposal, TripRequest
from trip_shared.settings import get_settings


async def invoke(text: str) -> str:
    payload = json.loads(text)
    req = TripRequest.model_validate(payload["request"])
    exp = ExperienceProposal.model_validate(payload["experience"])
    fs = FlightsStayProposal.model_validate(payload["flights_stay"])
    return reconcile(req, exp, fs).model_dump_json()


async def plan_http(request: Request) -> JSONResponse:
    body = await request.json()
    req = TripRequest.model_validate(body["request"])
    exp = ExperienceProposal.model_validate(body["experience"])
    fs = FlightsStayProposal.model_validate(body["flights_stay"])
    return JSONResponse(reconcile(req, exp, fs).model_dump())


def create_app():
    settings = get_settings()
    card = make_agent_card(
        name="Budget Reconciler Agent",
        description="Negotiates trade-offs across flight/stay and local-experience proposals.",
        url=settings.budget_reconciler_url,
        skill_id="budget_reconciler",
        skill_name="Reconcile trip budget",
        examples=["reconcile Kyoto mid-budget proposals"],
    )
    extra = [
        health_route(),
        Route("/plan", plan_http, methods=["POST"]),
        Route("/.well-known/agent.json", lambda r: JSONResponse(card_dict(card))),
    ]
    return build_a2a_app(card, invoke, extra_routes=extra)


app = create_app()
