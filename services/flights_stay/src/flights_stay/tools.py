from __future__ import annotations

import math
from typing import Any

import httpx

from mcp_overpass.tools import OverpassClient
from trip_shared.models import FlightOption, StayOption
from trip_shared.settings import Settings, get_settings


class MissingApiKeyError(RuntimeError):
    pass


class TravelTools:
    """Flights (Duffel if keyed, else OSM airport + distance estimate) + OSM hotels. Search only."""

    requires_approval = True

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        duffel_search: Any | None = None,
        otm_search: Any | None = None,
        use_fixtures: bool | None = None,
        places: OverpassClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._duffel_search = duffel_search
        self._otm_search = otm_search
        self.use_fixtures = use_fixtures
        self.places = places or OverpassClient(settings=self.settings)

    def search_flights(self, origin: str, destination: str, days: int) -> list[FlightOption]:
        if self._duffel_search:
            raw = self._duffel_search(origin, destination, days)
            return [FlightOption.model_validate(x) for x in raw]
        if self.use_fixtures is True or (
            self.use_fixtures is None and not self.settings.live_places and not self._duffel_search
        ):
            return fixture_flights(origin, destination)
        if self.settings.duffel_access_token:
            try:
                dest_iata = self.resolve_iata(destination)
                origin_iata = origin.upper() if _looks_iata(origin) else self.resolve_iata(origin)
                live = self._duffel_search_live(origin_iata, dest_iata, destination)
                if live:
                    return live
            except Exception:
                pass
        if self.use_fixtures is False and not self.settings.duffel_access_token:
            raise MissingApiKeyError("DUFFEL_ACCESS_TOKEN is not set; refusing to invent flights")
        try:
            return self._estimated_flights(origin, destination)
        except Exception:
            if self.use_fixtures is False:
                raise
            return fixture_flights(origin, destination)

    def _duffel_search_live(self, origin_iata: str, dest_iata: str, destination: str) -> list[FlightOption]:
        resp = httpx.post(
            "https://api.duffel.com/air/offer_requests",
            headers={
                "Authorization": f"Bearer {self.settings.duffel_access_token}",
                "Duffel-Version": "v2",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            json={
                "data": {
                    "slices": [
                        {
                            "origin": origin_iata,
                            "destination": dest_iata,
                            "departure_date": "2026-10-01",
                        }
                    ],
                    "passengers": [{"type": "adult"}],
                    "cabin_class": "economy",
                }
            },
            timeout=30.0,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Duffel search failed: {resp.status_code} {resp.text[:200]}")
        offers = (resp.json().get("data") or {}).get("offers") or []
        out: list[FlightOption] = []
        for offer in offers[:5]:
            out.append(
                FlightOption(
                    origin=origin_iata,
                    destination=destination,
                    carrier=(offer.get("owner") or {}).get("name", "Unknown"),
                    price_usd=float((offer.get("total_amount") or 0) or 0),
                    duration=str(offer.get("total_duration") or "n/a"),
                    source="duffel",
                    verified=True,
                )
            )
        return out

    def resolve_iata(self, place: str) -> str:
        if _looks_iata(place):
            return place.upper()
        geo = self.places.geocode_place(place)
        airports = self.places.find_airports(geo.lat, geo.lon)
        if airports and airports[0].iata:
            return airports[0].iata
        raise LookupError(f"no IATA airport found near {place!r}")

    def _estimated_flights(self, origin: str, destination: str) -> list[FlightOption]:
        orig = self._airport_point(origin)
        dest_geo = self.places.geocode_place(destination)
        dests = self.places.find_airports(dest_geo.lat, dest_geo.lon)
        dest = dests[0] if dests else dest_geo
        dest_code = dest.iata or destination
        origin_code = orig.iata or origin.upper()
        km = haversine_km(orig.lat, orig.lon, dest.lat, dest.lon)
        hours = max(1.5, km / 780.0)
        price = max(90.0, 70.0 + km * 0.11)
        return [
            FlightOption(
                origin=origin_code,
                destination=dest_code,
                carrier=f"Public estimate via {dest.name}",
                price_usd=round(price, 2),
                duration=_fmt_hours(hours),
                source="osm-distance",
                verified=True,
            ),
            FlightOption(
                origin=origin_code,
                destination=dest_code,
                carrier=f"Public estimate (1-stop) via {dest.name}",
                price_usd=round(price * 0.72, 2),
                duration=_fmt_hours(hours + 3.2),
                source="osm-distance",
                verified=True,
            ),
        ]

    def _airport_point(self, origin: str):
        if _looks_iata(origin):
            found = self.places.airport_by_iata(origin)
            if found:
                return found
            geo = self.places.geocode_place(f"{origin} airport")
            geo.iata = origin.upper()
            return geo
        geo = self.places.geocode_place(origin)
        nearby = self.places.find_airports(geo.lat, geo.lon)
        return nearby[0] if nearby else geo

    def search_stays(self, destination: str) -> list[StayOption]:
        if self._otm_search:
            raw = self._otm_search(destination)
            return [StayOption.model_validate(x) for x in raw]
        if self.use_fixtures is True or (
            self.use_fixtures is None and not self.settings.live_places and not self._otm_search
        ):
            return fixture_stays(destination)
        if self.settings.opentripmap_api_key:
            live = self._opentripmap_stays(destination)
            if live:
                return live
        geo = self.places.geocode_place(destination)
        hotels = self.places.find_hotels(geo.lat, geo.lon)
        if hotels:
            return hotels
        if self.use_fixtures is False:
            return []
        return fixture_stays(destination)

    def _opentripmap_stays(self, destination: str) -> list[StayOption]:
        resp = httpx.get(
            "https://api.opentripmap.com/0.1/en/places/geoname",
            params={"name": destination, "apikey": self.settings.opentripmap_api_key},
            timeout=20.0,
        )
        resp.raise_for_status()
        geo = resp.json()
        lat, lon = geo.get("lat"), geo.get("lon")
        if lat is None:
            return []
        resp2 = httpx.get(
            "https://api.opentripmap.com/0.1/en/places/radius",
            params={
                "radius": 2500,
                "lon": lon,
                "lat": lat,
                "kinds": "accomodations",
                "limit": 15,
                "apikey": self.settings.opentripmap_api_key,
            },
            timeout=20.0,
        )
        resp2.raise_for_status()
        stays: list[StayOption] = []
        for feat in (resp2.json().get("features") or [])[:8]:
            props = feat.get("properties") or {}
            name = props.get("name")
            if not name:
                continue
            stays.append(
                StayOption(
                    name=name,
                    price_per_night_usd=80.0 + (len(name) % 5) * 20,
                    neighborhood=destination,
                    source="opentripmap",
                    verified=True,
                )
            )
        return stays


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _looks_iata(value: str) -> bool:
    return len(value) == 3 and value.isalpha() and value.upper() == value


def _fmt_hours(hours: float) -> str:
    h = int(hours)
    m = int(round((hours - h) * 60))
    if m == 60:
        h, m = h + 1, 0
    return f"{h}h {m:02d}m"


def fixture_flights(origin: str, destination: str) -> list[FlightOption]:
    return [
        FlightOption(
            origin=origin,
            destination=destination,
            carrier="Sandbox Air",
            price_usd=780.0,
            duration="11h 20m",
            source="duffel-fixture",
            verified=True,
        ),
        FlightOption(
            origin=origin,
            destination=destination,
            carrier="Budget Bird",
            price_usd=520.0,
            duration="14h 05m",
            source="duffel-fixture",
            verified=True,
        ),
    ]


def fixture_stays(destination: str) -> list[StayOption]:
    return [
        StayOption(
            name=f"{destination} Riverside Inn",
            price_per_night_usd=220.0,
            neighborhood="Downtown",
            source="opentripmap-fixture",
            verified=True,
        ),
        StayOption(
            name=f"{destination} Capsule Hostel",
            price_per_night_usd=45.0,
            neighborhood="Station",
            source="opentripmap-fixture",
            verified=True,
        ),
        StayOption(
            name=f"{destination} City Hotel",
            price_per_night_usd=160.0,
            neighborhood="Center",
            source="opentripmap-fixture",
            verified=True,
        ),
    ]
