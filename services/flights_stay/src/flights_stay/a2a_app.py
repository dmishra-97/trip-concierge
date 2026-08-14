from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from flights_stay.graph import plan_flights_stay
from trip_shared.a2a_host import build_a2a_app, card_dict, health_route, make_agent_card
from trip_shared.llm import LLMClient
from trip_shared.models import TripRequest
from trip_shared.settings import get_settings


def _llm() -> LLMClient:
    return LLMClient(stub=lambda _: "Cheaper overnight flight, mid-range stay near food streets.")


async def invoke(text: str) -> str:
    req = TripRequest.from_prompt(text)
    return plan_flights_stay(req, llm=_llm()).model_dump_json()


async def plan_http(request: Request) -> JSONResponse:
    body = await request.json()
    req = TripRequest.from_prompt(body.get("prompt", "")) if body.get("prompt") else TripRequest.model_validate(body)
    return JSONResponse(plan_flights_stay(req, llm=_llm()).model_dump())


def create_app():
    settings = get_settings()
    card = make_agent_card(
        name="Flights and Stay Agent",
        description="Searches flights (Duffel test/fixtures) and stays (OpenTripMap). Never books.",
        url=settings.flights_stay_url,
        skill_id="flights_stay",
        skill_name="Search flights and stays",
        examples=["4 days in Kyoto from SFO", "flights to Paris mid-budget"],
    )
    extra = [
        health_route(),
        Route("/plan", plan_http, methods=["POST"]),
        Route("/.well-known/agent.json", lambda r: JSONResponse(card_dict(card))),
    ]
    return build_a2a_app(card, invoke, extra_routes=extra)


app = create_app()
