"""MCP server exposing Overpass/Nominatim tools."""

from mcp.server.fastmcp import FastMCP

from mcp_overpass.tools import find_pois, geocode_place

mcp = FastMCP("overpass")


@mcp.tool()
def geocode_place_tool(name: str) -> dict:
    """Turn a place name into lat/lon using Nominatim."""
    return geocode_place(name)


@mcp.tool()
def find_pois_tool(lat: float, lon: float, radius_m: int = 1500) -> list[dict]:
    """Find restaurants, cafes, and tourism POIs via Overpass."""
    return find_pois(lat, lon, radius_m=radius_m)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
