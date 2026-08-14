from __future__ import annotations

import re

from pydantic import BaseModel, Field

_STOPWORDS = {
    "a",
    "an",
    "the",
    "in",
    "to",
    "for",
    "from",
    "of",
    "on",
    "at",
    "and",
    "with",
    "around",
    "days",
    "day",
    "nights",
    "night",
    "trip",
    "itinerary",
    "plan",
    "please",
    "weekend",
    "foodie",
    "food",
    "mid",
    "budget",
    "luxury",
    "cheap",
    "splurge",
    "focused",
    "spend",
    "lasting",
    "long",
    "range",
    "mid-budget",
    "me",
    "my",
    "us",
    "we",
    "four",
    "five",
    "three",
    "two",
    "one",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
}

_ORIGIN_IATA = re.compile(r"\bfrom\s+([A-Za-z]{3})\b")
_ORIGIN_CITY = re.compile(r"\bfrom\s+([A-Za-z][A-Za-z\s\-']+?)(?=\s+to\b|\s+in\b|,|$)", re.I)
_IN_TO = re.compile(
    r"\b(?:in|to)\s+([A-Za-z][A-Za-z\s\-']+?)(?=\s*,|\s+\d|\s+(?:foodie|food|mid-budget|mid|budget|luxury|cheap|days?|day|trip|from)\b|$)",
    re.I,
)


def extract_destination(prompt: str) -> str:
    """Pull a city/region name out of free text. Never defaults to a specific city."""
    text = prompt.strip()
    match = _IN_TO.search(text)
    if match:
        dest = _clean_place(match.group(1))
        if dest:
            return dest
    caps = re.findall(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\b", text)
    for candidate in caps:
        if candidate.lower() in _STOPWORDS or candidate in {"Plan", "Please"}:
            continue
        if len(candidate) == 3 and candidate.isupper():
            continue
        return candidate
    leftover = [
        tok
        for tok in re.findall(r"[A-Za-z][A-Za-z\-']*", text)
        if tok.lower() not in _STOPWORDS and not (len(tok) == 3 and tok.isupper())
    ]
    if leftover:
        return " ".join(leftover).title()
    return ""


def extract_origin(prompt: str, default: str = "SFO") -> str:
    text = prompt.strip()
    m = _ORIGIN_IATA.search(text)
    if m and m.group(1).lower() not in _STOPWORDS:
        return m.group(1).upper()
    m = _ORIGIN_CITY.search(text)
    if m:
        place = _clean_place(m.group(1))
        if place:
            return place
    return default


def _clean_place(raw: str) -> str:
    words = [w for w in re.split(r"\s+", raw.strip(" ,.")) if w and w.lower() not in _STOPWORDS]
    return " ".join(words).title() if words else ""


class TripRequest(BaseModel):
    destination: str
    days: int = Field(ge=1, le=30)
    vibe: str = "general"
    budget_tier: str = "mid"
    budget_cap_usd: float | None = None
    origin: str | None = "SFO"
    raw_prompt: str = ""

    @classmethod
    def from_prompt(cls, prompt: str) -> TripRequest:
        """Best-effort parse of a free-text trip request."""
        text = prompt.strip()
        lower = text.lower()
        days = 4
        for token in lower.replace(",", " ").split():
            if token.isdigit() and 1 <= int(token) <= 30:
                days = int(token)
                break
        vibe = "general"
        if "foodie" in lower or "food" in lower:
            vibe = "foodie"
        budget_tier = "mid"
        cap = 2500.0
        if "luxury" in lower or "splurge" in lower:
            budget_tier = "luxury"
            cap = 8000.0
        elif "mid" in lower:
            budget_tier = "mid"
            cap = 2500.0
        elif "cheap" in lower or "budget" in lower:
            budget_tier = "budget"
            cap = 1200.0
        destination = extract_destination(text) or "Unknown"
        origin = extract_origin(text)
        return cls(
            destination=destination,
            days=days,
            vibe=vibe,
            budget_tier=budget_tier,
            budget_cap_usd=cap,
            origin=origin,
            raw_prompt=text,
        )


class POI(BaseModel):
    name: str
    kind: str
    lat: float | None = None
    lon: float | None = None
    tags: dict = Field(default_factory=dict)
    source: str = "overpass"
    verified: bool = True
    estimated_cost_usd: float | None = None


class FlightOption(BaseModel):
    origin: str
    destination: str
    carrier: str
    price_usd: float
    duration: str
    source: str = "duffel"
    verified: bool = True


class StayOption(BaseModel):
    name: str
    price_per_night_usd: float
    neighborhood: str | None = None
    source: str = "opentripmap"
    verified: bool = True


class ExperienceProposal(BaseModel):
    destination: str
    food: list[POI] = Field(default_factory=list)
    activities: list[POI] = Field(default_factory=list)
    estimated_food_usd: float = 0.0
    estimated_activities_usd: float = 0.0
    notes: str = ""


class FlightsStayProposal(BaseModel):
    flights: list[FlightOption] = Field(default_factory=list)
    stays: list[StayOption] = Field(default_factory=list)
    estimated_flights_usd: float = 0.0
    estimated_stay_usd: float = 0.0
    notes: str = ""
    error: str | None = None


class ItineraryProposal(BaseModel):
    """Union-shaped proposal used by specialist agents and tests."""

    kind: str
    experience: ExperienceProposal | None = None
    flights_stay: FlightsStayProposal | None = None
    notes: str = ""


class TradeOff(BaseModel):
    description: str
    save_usd: float


class ReconciledItinerary(BaseModel):
    request: TripRequest
    flights: list[FlightOption] = Field(default_factory=list)
    stay: StayOption | None = None
    food: list[POI] = Field(default_factory=list)
    activities: list[POI] = Field(default_factory=list)
    total_usd: float = 0.0
    budget_cap_usd: float | None = None
    over_budget: bool = False
    suggested_cuts: list[TradeOff] = Field(default_factory=list)
    rationale: str = ""
    unverified_items: list[str] = Field(default_factory=list)


class AgentTraceStep(BaseModel):
    agent: str
    task_id: str | None = None
    duration_ms: float = 0.0
    status: str = "ok"
    cache_hit: bool = False
    llm_provider: str | None = None
    detail: str = ""


class PlanResult(BaseModel):
    itinerary: ReconciledItinerary | None = None
    trace: list[AgentTraceStep] = Field(default_factory=list)
    cache_hit: bool = False
    llm_provider: str | None = None
    errors: list[str] = Field(default_factory=list)
    refused: bool = False
    refusal_reason: str | None = None
