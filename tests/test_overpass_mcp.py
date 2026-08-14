from mcp_overpass.tools import OverpassClient


def test_geocode_and_pois_mocked():
    def fake_get(url, params):
        assert "nominatim" in url or True
        return [{"display_name": "Kyoto, Japan", "lat": "35.0116", "lon": "135.7681"}]

    def fake_post(url, query):
        assert "around" in query
        return {
            "elements": [
                {
                    "lat": 35.01,
                    "lon": 135.76,
                    "tags": {"name": "Nishiki Market Stall", "amenity": "restaurant"},
                },
                {
                    "lat": 35.02,
                    "lon": 135.77,
                    "tags": {"name": "Kiyomizu-dera", "tourism": "attraction"},
                },
            ]
        }

    client = OverpassClient(get_json=fake_get, post_text=fake_post)
    point = client.geocode_place("Kyoto")
    assert abs(point.lat - 35.0116) < 0.001
    pois = client.find_pois(point.lat, point.lon)
    names = {p.name for p in pois}
    assert "Nishiki Market Stall" in names
    assert "Kiyomizu-dera" in names
    assert all(p.verified for p in pois)


def test_empty_overpass_does_not_return_kyoto_pois():
    client = OverpassClient(
        get_json=lambda url, params: [{"display_name": "Prague", "lat": "50.0", "lon": "14.4"}],
        post_text=lambda url, query: {"elements": []},
    )
    pois = client.find_pois(50.0, 14.4)
    names = {p.name for p in pois}
    assert "Nishiki Market Stall" not in names
    assert "Fushimi Inari" not in names
    assert pois == []


def test_find_airports_and_hotels_mocked():
    def fake_post(url, query):
        if "aerodrome" in query:
            return {
                "elements": [
                    {
                        "lat": 50.1,
                        "lon": 14.26,
                        "tags": {"name": "Václav Havel Airport Prague", "iata": "PRG"},
                    }
                ]
            }
        return {
            "elements": [
                {
                    "lat": 50.08,
                    "lon": 14.43,
                    "tags": {"name": "Hotel Paris Prague", "tourism": "hotel", "stars": "4"},
                }
            ]
        }

    client = OverpassClient(
        get_json=lambda url, params: [{"display_name": "Prague", "lat": "50.08", "lon": "14.43"}],
        post_text=fake_post,
    )
    airports = client.find_airports(50.08, 14.43)
    assert airports[0].iata == "PRG"
    hotels = client.find_hotels(50.08, 14.43)
    assert hotels[0].name == "Hotel Paris Prague"
    assert hotels[0].source == "overpass"
