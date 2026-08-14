from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import httpx

from trip_shared.models import POI, StayOption
from trip_shared.settings import Settings, get_settings


@dataclass
class GeoPoint:
    name: str
    lat: float
    lon: float
    iata: str | None = None


class OverpassClient:
    """Nominatim + Photon + Overpass — no API keys. Used as MCP tools and in-process."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        get_json: Callable[..., Any] | None = None,
        post_text: Callable[..., Any] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._get_json = get_json
        self._post_text = post_text

    def geocode_place(self, name: str) -> GeoPoint:
        if self._get_json:
            data = self._get_json(
                self.settings.nominatim_url,
                {"q": name, "format": "json", "limit": 1},
            )
            if not data:
                raise LookupError(f"could not geocode {name!r}")
            hit = data[0]
            return GeoPoint(
                name=hit.get("display_name", name),
                lat=float(hit["lat"]),
                lon=float(hit["lon"]),
            )
        if not self.settings.live_places:
            raise LookupError(f"live places disabled; cannot geocode {name!r}")
        point = self._nominatim(name)
        if point:
            return point
        point = self._photon(name)
        if point:
            return point
        raise LookupError(f"could not geocode {name!r}")

    def _nominatim(self, name: str) -> GeoPoint | None:
        try:
            resp = httpx.get(
                self.settings.nominatim_url,
                params={"q": name, "format": "json", "limit": 1},
                headers={"User-Agent": self.settings.nominatim_user_agent},
                timeout=20.0,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return None
        if not data:
            return None
        hit = data[0]
        return GeoPoint(
            name=hit.get("display_name", name),
            lat=float(hit["lat"]),
            lon=float(hit["lon"]),
        )

    def _photon(self, name: str) -> GeoPoint | None:
        try:
            resp = httpx.get(
                self.settings.photon_url,
                params={"q": name, "limit": 1},
                headers={"User-Agent": self.settings.nominatim_user_agent},
                timeout=20.0,
            )
            resp.raise_for_status()
            feats = resp.json().get("features") or []
        except Exception:
            return None
        if not feats:
            return None
        feat = feats[0]
        coords = feat.get("geometry", {}).get("coordinates") or [None, None]
        lon, lat = coords[0], coords[1]
        if lat is None or lon is None:
            return None
        props = feat.get("properties") or {}
        label = props.get("name") or name
        return GeoPoint(name=str(label), lat=float(lat), lon=float(lon))

    def _overpass(self, query: str) -> dict[str, Any]:
        if self._post_text:
            return self._post_text(self.settings.overpass_url, query) or {}
        if not self.settings.live_places:
            return {}
        urls = [self.settings.overpass_url, *self.settings.overpass_mirrors]
        seen: set[str] = set()
        last_exc: Exception | None = None
        for url in urls:
            if not url or url in seen:
                continue
            seen.add(url)
            try:
                resp = httpx.post(
                    url,
                    content=query.encode("utf-8"),
                    headers={"Content-Type": "text/plain; charset=utf-8"},
                    timeout=12.0,
                )
                resp.raise_for_status()
                return resp.json()
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                continue
        return {}

    def find_pois(
        self,
        lat: float,
        lon: float,
        *,
        radius_m: int = 2500,
        amenities: list[str] | None = None,
    ) -> list[POI]:
        amenities = amenities or ["restaurant", "cafe", "attraction", "museum"]
        parts: list[str] = []
        for a in amenities:
            if a in {"attraction", "museum", "hotel", "guest_house", "viewpoint", "gallery"}:
                parts.append(f'node["tourism"="{a}"](around:{radius_m},{lat},{lon});')
            elif a == "tourism":
                parts.append(f'node["tourism"="attraction"](around:{radius_m},{lat},{lon});')
                parts.append(f'node["tourism"="museum"](around:{radius_m},{lat},{lon});')
            else:
                parts.append(f'node["amenity"="{a}"](around:{radius_m},{lat},{lon});')
        query = f"[out:json][timeout:10];({''.join(parts)});out body 30;"
        pois = _elements_to_pois(self._overpass(query))
        if pois:
            return pois
        return self._photon_pois(lat, lon, amenities)

    def find_hotels(self, lat: float, lon: float, *, radius_m: int = 3000) -> list[StayOption]:
        query = (
            f"[out:json][timeout:10];("
            f'node["tourism"="hotel"](around:{radius_m},{lat},{lon});'
            f'node["tourism"="hostel"](around:{radius_m},{lat},{lon});'
            f");out body 20;"
        )
        stays: list[StayOption] = []
        for el in (self._overpass(query).get("elements") or []):
            tags = el.get("tags") or {}
            name = tags.get("name")
            if not name:
                continue
            kind = tags.get("tourism") or "hotel"
            stars = tags.get("stars")
            base = 45.0 if kind == "hostel" else 90.0 if kind == "guest_house" else 140.0
            if stars and str(stars).isdigit():
                base = 70.0 + int(stars) * 40.0
            stays.append(
                StayOption(
                    name=name,
                    price_per_night_usd=base,
                    neighborhood=tags.get("addr:suburb") or tags.get("addr:city"),
                    source="overpass",
                    verified=True,
                )
            )
        return stays or self._photon_hotels(lat, lon)

    def find_airports(self, lat: float, lon: float, *, radius_m: int = 80000) -> list[GeoPoint]:
        query = (
            f'[out:json][timeout:10];node["aeroway"="aerodrome"]["iata"]'
            f"(around:{radius_m},{lat},{lon});out body 10;"
        )
        data = self._overpass(query)
        airports: list[GeoPoint] = []
        for el in data.get("elements") or []:
            tags = el.get("tags") or {}
            iata = (tags.get("iata") or "").upper()
            if len(iata) != 3:
                continue
            plat, plon = _coords(el)
            if plat is None:
                continue
            airports.append(
                GeoPoint(name=tags.get("name") or iata, lat=plat, lon=plon, iata=iata)
            )
        airports.sort(key=lambda a: (a.lat - lat) ** 2 + (a.lon - lon) ** 2)
        return airports

    def airport_by_iata(self, iata: str) -> GeoPoint | None:
        code = iata.upper()
        query = f'[out:json][timeout:20];nwr["aeroway"="aerodrome"]["iata"="{code}"];out center 3;'
        try:
            data = self._overpass(query)
        except Exception:
            return None
        for el in data.get("elements") or []:
            plat, plon = _coords(el)
            if plat is None:
                continue
            tags = el.get("tags") or {}
            return GeoPoint(
                name=tags.get("name") or code, lat=plat, lon=plon, iata=code
            )
        try:
            return self.geocode_place(f"{code} airport")
        except LookupError:
            return None

    def _photon_features(self, query: str, lat: float, lon: float, limit: int = 12) -> list[dict]:
        if self._get_json:
            return []
        if not self.settings.live_places:
            return []
        try:
            resp = httpx.get(
                self.settings.photon_url,
                params={"q": query, "lat": lat, "lon": lon, "limit": limit},
                headers={"User-Agent": self.settings.nominatim_user_agent},
                timeout=15.0,
            )
            resp.raise_for_status()
            return resp.json().get("features") or []
        except Exception:
            return []

    def _photon_pois(self, lat: float, lon: float, amenities: list[str]) -> list[POI]:
        queries = {
            "restaurant": "restaurant",
            "cafe": "cafe",
            "attraction": "attraction",
            "museum": "museum",
            "tourism": "attraction",
        }
        pois: list[POI] = []
        seen: set[str] = set()
        for amenity in amenities:
            q = queries.get(amenity, amenity)
            for feat in self._photon_features(q, lat, lon):
                props = feat.get("properties") or {}
                name = props.get("name")
                if not name or name in seen:
                    continue
                seen.add(name)
                coords = feat.get("geometry", {}).get("coordinates") or [None, None]
                kind = props.get("osm_value") or amenity
                cost = 40.0 if "restaurant" in kind else 15.0 if "cafe" in kind else 20.0
                pois.append(
                    POI(
                        name=name,
                        kind=kind,
                        lon=float(coords[0]) if coords[0] is not None else lon,
                        lat=float(coords[1]) if coords[1] is not None else lat,
                        tags=props,
                        source="photon",
                        verified=True,
                        estimated_cost_usd=cost,
                    )
                )
        return pois

    def _photon_hotels(self, lat: float, lon: float) -> list[StayOption]:
        stays: list[StayOption] = []
        for feat in self._photon_features("hotel", lat, lon):
            props = feat.get("properties") or {}
            name = props.get("name")
            if not name:
                continue
            stays.append(
                StayOption(
                    name=name,
                    price_per_night_usd=120.0,
                    neighborhood=props.get("city") or props.get("district"),
                    source="photon",
                    verified=True,
                )
            )
        return stays


def _coords(el: dict[str, Any]) -> tuple[float | None, float | None]:
    if el.get("lat") is not None:
        return float(el["lat"]), float(el["lon"])
    center = el.get("center") or {}
    if center.get("lat") is not None:
        return float(center["lat"]), float(center["lon"])
    return None, None


def _elements_to_pois(data: dict[str, Any]) -> list[POI]:
    pois: list[POI] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        name = tags.get("name")
        if not name:
            continue
        kind = tags.get("amenity") or tags.get("tourism") or "poi"
        lat, lon = _coords(el)
        cost = 40.0 if kind == "restaurant" else 15.0 if kind == "cafe" else 20.0
        pois.append(
            POI(
                name=name,
                kind=kind,
                lat=lat,
                lon=lon,
                tags=tags,
                source="overpass",
                verified=True,
                estimated_cost_usd=cost,
            )
        )
    return pois


_default = OverpassClient()


def geocode_place(name: str) -> dict[str, Any]:
    point = _default.geocode_place(name)
    return {"name": point.name, "lat": point.lat, "lon": point.lon, "iata": point.iata}


def find_pois(lat: float, lon: float, radius_m: int = 2500) -> list[dict[str, Any]]:
    return [p.model_dump() for p in _default.find_pois(lat, lon, radius_m=radius_m)]
