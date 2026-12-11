"""The registry routes a request for a kind of data to the sources that provide it."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone

import pandas as pd

from mosaic.cache import Cache
from mosaic.models import MERGE_KINDS, DataKind, NotFound, Result, SourceError, SourceUnavailable
from mosaic.sources.base import Source

log = logging.getLogger(__name__)

# How long each kind stays fresh in the cache, in seconds.
DEFAULT_TTL: dict[DataKind, int] = {
    DataKind.PRICES: 6 * 3600,
    DataKind.NEWS: 30 * 60,
    DataKind.OPTIONS: 30 * 60,
    DataKind.INSIDER: 12 * 3600,
    DataKind.CONGRESS: 12 * 3600,
    DataKind.EARNINGS: 24 * 3600,
    DataKind.FINANCIALS: 24 * 3600,
    DataKind.ODDS: 15 * 60,
    DataKind.IMAGERY: 24 * 3600,
    DataKind.POSITIONS: 60,
}


class Registry:
    def __init__(self, sources: list[Source], cache: Cache | None = None, ttl: dict[DataKind, int] | None = None):
        self.sources = sources
        self.cache = cache
        self.ttl = {**DEFAULT_TTL, **(ttl or {})}

    def providers(self, kind: DataKind, *, shareable_only: bool = False) -> list[Source]:
        return [
            s
            for s in self.sources
            if kind in s.provides and (s.shareable or not shareable_only)
        ]

    def describe(self) -> list[dict]:
        return [
            {"name": s.name, "provides": sorted(k.value for k in s.provides), "shareable": s.shareable}
            for s in self.sources
        ]

    async def fetch(self, kind: DataKind, symbol: str, *, shareable_only: bool = False, **params) -> Result:
        providers = self.providers(kind, shareable_only=shareable_only)
        if not providers:
            raise SourceUnavailable(kind)
        if kind in MERGE_KINDS:
            return await self._fetch_merged(kind, symbol, providers, **params)
        errors: dict[str, str] = {}
        for source in providers:
            try:
                return await self._fetch_one(source, kind, symbol, **params)
            except NotFound:
                raise
            except Exception as exc:  # try the next provider
                log.warning("%s failed for %s %s: %s", source.name, kind.value, symbol, exc)
                errors[source.name] = _short(exc)
        raise SourceError(kind, errors)

    async def _fetch_merged(self, kind: DataKind, symbol: str, providers: list[Source], **params) -> Result:
        results = await asyncio.gather(
            *(self._fetch_one(s, kind, symbol, **params) for s in providers), return_exceptions=True
        )
        ok = [r for r in results if isinstance(r, Result)]
        if not ok:
            raise SourceError(kind, {s.name: _short(r) for s, r in zip(providers, results)})
        frames = [r.data for r in ok if len(r.data)]
        data = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        return Result(
            kind=kind,
            source=", ".join(r.source for r in ok),
            fetched_at=min(r.fetched_at for r in ok),
            data=data,
            cached=all(r.cached for r in ok),
        )

    async def _fetch_one(self, source: Source, kind: DataKind, symbol: str, **params) -> Result:
        key = _cache_key(source.name, kind, symbol, params)
        ttl = self.ttl.get(kind, 900)
        if self.cache is not None:
            hit = self.cache.get(key, ttl)
            if hit is not None:
                src, fetched_at, data = hit
                return Result(kind, src, fetched_at, data, cached=True)
        data = await source.fetch(kind, symbol.upper(), **params)
        fetched_at = datetime.now(timezone.utc)
        if self.cache is not None:
            fetched_at = self.cache.put(key, source.name, data)
        return Result(kind, source.name, fetched_at, data)


def _cache_key(source: str, kind: DataKind, symbol: str, params: dict) -> str:
    return f"{source}|{kind.value}|{symbol.upper()}|{json.dumps(params, sort_keys=True, default=str)}"


def _short(exc: BaseException) -> str:
    msg = str(exc) or exc.__class__.__name__
    return msg[:200]
