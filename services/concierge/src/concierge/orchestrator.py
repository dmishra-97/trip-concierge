from __future__ import annotations

import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import httpx

from trip_shared.a2a_host import extract_a2a_text, jsonrpc_send_message_body
from trip_shared.cache import SemanticCache
from trip_shared.guardrails import ground_itinerary, reject_side_effects, refuse_plan, validate_request
from trip_shared.llm import LLMClient
from trip_shared.models import (
    AgentTraceStep,
    ExperienceProposal,
    FlightsStayProposal,
    PlanResult,
    ReconciledItinerary,
    TripRequest,
)
from trip_shared.settings import Settings, get_settings
from trip_shared.tracing import get_tracer


@dataclass
class MeshClients:
    experience: Callable[[TripRequest], Awaitable[ExperienceProposal]]
    flights_stay: Callable[[TripRequest], Awaitable[FlightsStayProposal]]
    reconcile: Callable[
        [TripRequest, ExperienceProposal, FlightsStayProposal], Awaitable[ReconciledItinerary]
    ]
    call_order: list[str] = field(default_factory=list)


class Concierge:
    def __init__(
        self,
        clients: MeshClients | None = None,
        cache: SemanticCache | None = None,
        llm: LLMClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.clients = clients
        self.cache = cache or SemanticCache()
        self.llm = llm or LLMClient(stub=lambda _: "ok")
        self.tracer = get_tracer()

    async def plan(self, prompt: str) -> PlanResult:
        refusal = reject_side_effects(prompt)
        if refusal:
            return refuse_plan(refusal)
        request = TripRequest.from_prompt(prompt)
        validate_request(request)

        with self.tracer.span("concierge.plan", destination=request.destination):
            cached, score = self.cache.get(request)
            if cached:
                cached.trace.insert(
                    0,
                    AgentTraceStep(
                        agent="cache",
                        status="hit",
                        cache_hit=True,
                        detail=f"similarity={score:.3f}",
                    ),
                )
                cached.llm_provider = self.llm.last_result.provider if self.llm.last_result else None
                return cached

            clients = self.clients or http_mesh_clients(self.settings)
            trace: list[AgentTraceStep] = []
            errors: list[str] = []
            experience: ExperienceProposal | None = None
            flights_stay: FlightsStayProposal | None = None

            t0 = time.perf_counter()
            try:
                experience = await clients.experience(request)
                trace.append(
                    AgentTraceStep(
                        agent="local_experience",
                        status="ok",
                        duration_ms=(time.perf_counter() - t0) * 1000,
                        detail=f"{len(experience.food)} food / {len(experience.activities)} activities",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"local_experience: {exc}")
                experience = ExperienceProposal(destination=request.destination)
                trace.append(
                    AgentTraceStep(
                        agent="local_experience",
                        status="error",
                        duration_ms=(time.perf_counter() - t0) * 1000,
                        detail=str(exc),
                    )
                )

            t1 = time.perf_counter()
            try:
                flights_stay = await clients.flights_stay(request)
                if flights_stay.error:
                    errors.append(flights_stay.error)
                trace.append(
                    AgentTraceStep(
                        agent="flights_stay",
                        status="error" if flights_stay.error else "ok",
                        duration_ms=(time.perf_counter() - t1) * 1000,
                        detail=flights_stay.error or f"{len(flights_stay.flights)} flights",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"flights_stay: {exc}")
                flights_stay = FlightsStayProposal(error=str(exc))
                trace.append(
                    AgentTraceStep(
                        agent="flights_stay",
                        status="error",
                        duration_ms=(time.perf_counter() - t1) * 1000,
                        detail=str(exc),
                    )
                )

            t2 = time.perf_counter()
            itinerary = await clients.reconcile(request, experience, flights_stay)
            allowed = {p.name for p in experience.food + experience.activities}
            allowed.update(s.name for s in flights_stay.stays)
            itinerary = ground_itinerary(itinerary, allowed)
            trace.append(
                AgentTraceStep(
                    agent="budget_reconciler",
                    status="ok",
                    duration_ms=(time.perf_counter() - t2) * 1000,
                    detail=itinerary.rationale[:200],
                    llm_provider=self.llm.last_result.provider if self.llm.last_result else None,
                )
            )
            result = PlanResult(
                itinerary=itinerary,
                trace=trace,
                cache_hit=False,
                llm_provider=self.llm.last_result.provider if self.llm.last_result else None,
                errors=errors,
            )
            if not errors:
                self.cache.put(request, result)
            return result


def http_mesh_clients(settings: Settings) -> MeshClients:
    timeout = settings.specialist_timeout_seconds
    order: list[str] = []

    async def experience(req: TripRequest) -> ExperienceProposal:
        order.append("local_experience")
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{settings.local_experience_url}/plan", json=req.model_dump())
            r.raise_for_status()
            return ExperienceProposal.model_validate(r.json())

    async def flights_stay(req: TripRequest) -> FlightsStayProposal:
        order.append("flights_stay")
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{settings.flights_stay_url}/plan", json=req.model_dump())
            r.raise_for_status()
            return FlightsStayProposal.model_validate(r.json())

    async def reconcile(
        req: TripRequest, exp: ExperienceProposal, fs: FlightsStayProposal
    ) -> ReconciledItinerary:
        order.append("budget_reconciler")
        payload = {
            "request": req.model_dump(),
            "experience": exp.model_dump(),
            "flights_stay": fs.model_dump(),
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{settings.budget_reconciler_url}/plan", json=payload)
            r.raise_for_status()
            return ReconciledItinerary.model_validate(r.json())

    return MeshClients(experience=experience, flights_stay=flights_stay, reconcile=reconcile, call_order=order)


async def a2a_send(base_url: str, text: str) -> str:
    async with httpx.AsyncClient(timeout=45.0) as client:
        r = await client.post(
            base_url,
            json=jsonrpc_send_message_body(text),
            headers={"A2A-Version": "1.0"},
        )
        r.raise_for_status()
        return extract_a2a_text(r.json())
