"""Unit tests stay offline; set LIVE_PLACES=1 to hit Nominatim/Overpass/Photon."""

import os

os.environ["LIVE_PLACES"] = "0"
