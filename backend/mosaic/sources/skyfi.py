"""SkyFi: satellite archive scenes over a site you care about (a port, a factory, a parking lot).

Mosaic never guesses locations. Sites come from your watchlist (see watchlist.example.toml).
Mosaic only searches the archive; it never places an order.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import pandas as pd

from mosaic.http import request
from mosaic.models import DataKind
from mosaic.sources.base import Source

ARCHIVES_URL = "https://app.skyfi.com/platform-api/archives"
IMAGERY_COLUMNS = ["archive_id", "captured", "provider", "constellation", "product_type", "resolution",
                   "gsd", "cloud_pct", "open_data", "price_full_scene", "thumbnail", "footprint"]


def square_aoi(lat: float, lon: float, side_km: float = 2.0) -> str:
    """A WKT square of `side_km` centred on the site."""
    half_lat = (side_km / 2) / 111.0
    half_lon = (side_km / 2) / (111.0 * max(math.cos(math.radians(lat)), 0.01))
    pts = [
        (lon - half_lon, lat - half_lat),
        (lon + half_lon, lat - half_lat),
        (lon + half_lon, lat + half_lat),
        (lon - half_lon, lat + half_lat),
        (lon - half_lon, lat - half_lat),
    ]
    return "POLYGON((" + ",".join(f"{x:.6f} {y:.6f}" for x, y in pts) + "))"


def parse_archives(payload: dict) -> pd.DataFrame:
    rows = []
    for a in payload.get("archives", []):
        thumbs = a.get("thumbnailUrls") or {}
        rows.append(
            {
                "archive_id": a.get("archiveId"),
                "captured": a.get("captureTimestamp"),
                "provider": a.get("provider"),
                "constellation": a.get("constellation"),
                "product_type": a.get("productType"),
                "resolution": a.get("resolution"),
                "gsd": a.get("gsd"),
                "cloud_pct": a.get("cloudCoveragePercent"),
                "open_data": a.get("openData"),
                "price_full_scene": a.get("priceFullScene"),
                "thumbnail": next(iter(thumbs.values()), None),
                "footprint": a.get("footprint"),
            }
        )
    df = pd.DataFrame(rows, columns=IMAGERY_COLUMNS)
    return df.sort_values("captured", ascending=False, ignore_index=True)


class SkyFiSource(Source):
    name = "skyfi"
    provides = frozenset({DataKind.IMAGERY})
    setup_hint = "Add SKYFI_API_KEY and a site for this ticker in watchlist.toml."

    @classmethod
    def enabled(cls, settings) -> bool:
        return bool(settings.skyfi_api_key)

    async def fetch(self, kind: DataKind, symbol: str, **params) -> pd.DataFrame:
        lat, lon = float(params["lat"]), float(params["lon"])
        now = datetime.now(timezone.utc)
        body = {
            "aoi": square_aoi(lat, lon, float(params.get("side_km", 2.0))),
            "fromDate": (now - timedelta(days=int(params.get("days", 365)))).strftime("%Y-%m-%dT%H:%M:%S+00:00"),
            "toDate": now.strftime("%Y-%m-%dT%H:%M:%S+00:00"),
            "maxCloudCoveragePercent": float(params.get("max_cloud", 30)),
            "pageSize": int(params.get("limit", 12)),
        }
        resp = await request(
            self.http, "POST", ARCHIVES_URL, json=body,
            headers={"X-Skyfi-Api-Key": self.settings.skyfi_api_key},
        )
        return parse_archives(resp.json())
