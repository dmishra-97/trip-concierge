from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from local_experience.graph import plan_from_prompt, plan_experience
from trip_shared.a2a_host import build_a2a_app, card_dict, health_route, make_agent_card
from trip_shared.llm import LLMClient
from trip_shared.models import TripRequest
from trip_shared.settings import get_settings


def _llm() -> LLMClient:
    return LLMClient(stub=lambda prompt: "Local food-forward walking days, no bookings.")


async def invoke(text: str) -> str:
    proposal = plan_from_prompt(text, llm=_llm())
    return proposal.model_dump_json()


async def plan_http(request: Request) -> JSONResponse:
    body = await request.json()
    prompt = body.get("prompt") or body.get("raw_prompt")
    if prompt:
        req = TripRequest.from_prompt(prompt)
    else:
        req = TripRequest.model_validate(body)
    result = plan_experience(req, llm=_llm())
    return JSONResponse(result.model_dump())


def create_app():
    settings = get_settings()
    card = make_agent_card(
        name="Local Experience Agent",
        description="Finds food and activities via Overpass/Nominatim MCP tools.",
        url=settings.local_experience_url,
        skill_id="local_experience",
        skill_name="Plan local experiences",
        examples=["4 days in Kyoto, foodie", "weekend in Lisbon, cafes"],
    )
    extra = [
        health_route(),
        Route("/plan", plan_http, methods=["POST"]),
        Route("/.well-known/agent.json", lambda r: JSONResponse(card_dict(card))),
    ]
    return build_a2a_app(card, invoke, extra_routes=extra)


app = create_app()
