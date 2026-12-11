"""The plug-in contract. A source is one class: declare what you provide, return tidy tables.

Rules every source follows:
- Return a pandas DataFrame with the columns documented for that kind in `mosaic.models`.
- Dates are ISO strings ("2026-12-11"); numbers are floats or ints; no index.
- Raise `NotFound` for an unknown symbol and any other exception for a failed request.
- Set `shareable = True` only if the provider's terms allow republishing the data
  (the public demo includes only shareable sources).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

import httpx
import pandas as pd

from mosaic.config import Settings
from mosaic.models import DataKind


class Source(ABC):
    name: ClassVar[str]
    provides: ClassVar[frozenset[DataKind]]
    shareable: ClassVar[bool] = False
    # Shown in the UI when this source is not set up
    setup_hint: ClassVar[str] = ""

    def __init__(self, settings: Settings, http: httpx.AsyncClient):
        self.settings = settings
        self.http = http

    @classmethod
    def enabled(cls, settings: Settings) -> bool:
        """Return False when a required key is missing."""
        return True

    @abstractmethod
    async def fetch(self, kind: DataKind, symbol: str, **params) -> pd.DataFrame:
        """Fetch one kind of data for one symbol."""
