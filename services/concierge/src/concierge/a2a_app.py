from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from concierge.orchestrator import Concierge
from trip_shared.a2a_host import build_a2a_app, card_dict, health_route, make_agent_card
from trip_shared.settings import get_settings

_concierge = Concierge()


async def invoke(text: str) -> str:
    result = await _concierge.plan(text)
    return result.model_dump_json()


async def plan_http(request: Request) -> JSONResponse:
    body = await request.json()
    prompt = body.get("prompt") or body.get("raw_prompt") or ""
    result = await _concierge.plan(prompt)
    return JSONResponse(result.model_dump())


def create_app():
    settings = get_settings()
    card = make_agent_card(
        name="Trip Concierge",
        description="A2A hub that delegates to flights/stay, local experience, and budget agents.",
        url=settings.concierge_url,
        skill_id="concierge",
        skill_name="Plan a reconciled trip",
        examples=["4 days in Kyoto, foodie, mid-budget"],
    )
    extra = [
        health_route(),
        Route("/plan", plan_http, methods=["POST"]),
        Route("/.well-known/agent.json", lambda r: JSONResponse(card_dict(card))),
    ]
    return build_a2a_app(card, invoke, extra_routes=extra)


app = create_app()
