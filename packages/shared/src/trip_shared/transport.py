from __future__ import annotations

from typing import Protocol

from trip_shared.models import ExperienceProposal, FlightsStayProposal, ReconciledItinerary, TripRequest


class SpecialistClient(Protocol):
    async def plan_experience(self, request: TripRequest) -> ExperienceProposal: ...
    async def plan_flights_stay(self, request: TripRequest) -> FlightsStayProposal: ...
    async def reconcile(
        self,
        request: TripRequest,
        experience: ExperienceProposal,
        flights_stay: FlightsStayProposal,
    ) -> ReconciledItinerary: ...
