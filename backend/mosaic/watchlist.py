"""Your watchlist: the physical sites tied to each ticker, for satellite imagery.

    [[site]]
    symbol = "TSLA"
    name = "Gigafactory Texas"
    lat = 30.2216
    lon = -97.6170
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Site:
    symbol: str
    name: str
    lat: float
    lon: float


def load_watchlist(path: Path) -> dict[str, list[Site]]:
    if not path.exists():
        return {}
    data = tomllib.loads(path.read_text())
    sites: dict[str, list[Site]] = {}
    for s in data.get("site", []):
        lat, lon = float(s["lat"]), float(s["lon"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"Site {s.get('name')!r} has an invalid latitude/longitude")
        site = Site(symbol=s["symbol"].upper(), name=s.get("name", s["symbol"]), lat=lat, lon=lon)
        sites.setdefault(site.symbol, []).append(site)
    return sites
