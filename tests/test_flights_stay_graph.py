from flights_stay.graph import plan_flights_stay
from flights_stay.tools import MissingApiKeyError, TravelTools
from trip_shared.llm import LLMClient
from trip_shared.models import TripRequest
from trip_shared.settings import Settings


def test_flights_stay_graph_mocked_tools():
    def duffel(origin, dest, days):
        return [
            {
                "origin": origin,
                "destination": dest,
                "carrier": "Mock Air",
                "price_usd": 640,
                "duration": "12h",
                "source": "duffel",
                "verified": True,
            }
        ]

    def otm(dest):
        return [
            {
                "name": f"{dest} Hotel Mock",
                "price_per_night_usd": 110,
                "neighborhood": "Center",
                "source": "opentripmap",
                "verified": True,
            }
        ]

    tools = TravelTools(duffel_search=duffel, otm_search=otm, use_fixtures=False)
    llm = LLMClient(stub=lambda _: "Take Mock Air, stay central.")
    req = TripRequest.from_prompt("4 days in Kyoto, foodie, mid-budget")
    proposal = plan_flights_stay(req, tools=tools, llm=llm)
    assert proposal.flights[0].carrier == "Mock Air"
    assert proposal.stays[0].name.endswith("Hotel Mock")
    assert proposal.estimated_flights_usd == 640
    assert proposal.error is None


def test_missing_duffel_key_fails_loudly_without_fixtures():
    settings = Settings(duffel_access_token="")
    tools = TravelTools(settings=settings, use_fixtures=False)
    try:
        tools.search_flights("SFO", "Kyoto", 4)
        raised = False
    except MissingApiKeyError:
        raised = True
    assert raised


def test_public_osm_flights_and_stays_for_non_kyoto_city():
    from mcp_overpass.tools import GeoPoint
    from trip_shared.models import StayOption

    class FakePlaces:
        def geocode_place(self, name: str):
            if "SFO" in name.upper() or name.upper() == "SFO":
                return GeoPoint("San Francisco", 37.62, -122.38, iata="SFO")
            return GeoPoint("Prague", 50.08, 14.43)

        def find_airports(self, lat, lon, radius_m=120000):
            if lat > 45:
                return [GeoPoint("Václav Havel Airport Prague", 50.1, 14.26, iata="PRG")]
            return [GeoPoint("San Francisco Intl", 37.62, -122.38, iata="SFO")]

        def airport_by_iata(self, iata: str):
            return GeoPoint(iata, 37.62, -122.38, iata=iata.upper())

        def find_hotels(self, lat, lon, radius_m=3000):
            return [
                StayOption(
                    name="Hotel Paris Prague",
                    price_per_night_usd=130,
                    neighborhood="Vinohrady",
                    source="overpass",
                    verified=True,
                )
            ]

    tools = TravelTools(
        settings=Settings(duffel_access_token="", live_places=True),
        places=FakePlaces(),  # type: ignore[arg-type]
        use_fixtures=None,
    )
    flights = tools.search_flights("SFO", "Prague", 4)
    assert flights[0].destination == "PRG"
    assert flights[0].source == "osm-distance"
    assert "Nishiki" not in flights[0].carrier
    stays = tools.search_stays("Prague")
    assert stays[0].name == "Hotel Paris Prague"
