# Contributing to Mosaic

Thanks for helping. The two most useful contributions are **new sources** and **new signals**. Each takes one file and one test.

## Set up

```bash
pip install -e "backend[dev]"
cd backend && pytest -q                         # back end
cd frontend && npm install && npm test          # front end
MOSAIC_SAMPLE_DATA=true mosaic serve            # from the repo root, then `npm run dev` in frontend/
```

## Add a data source

A source is one class in `backend/mosaic/sources/`. It declares which kinds of data it provides and returns a tidy pandas DataFrame. The columns for each kind are listed in `backend/mosaic/models.py`.

```python
# backend/mosaic/sources/my_source.py
import pandas as pd

from mosaic.http import request
from mosaic.models import DataKind, NotFound
from mosaic.sources.base import Source


class MySource(Source):
    name = "my_source"
    provides = frozenset({DataKind.NEWS})
    shareable = False  # True only if the provider's terms allow republishing (the public demo)
    setup_hint = "Add MY_SOURCE_API_KEY (free at example.com)."

    @classmethod
    def enabled(cls, settings) -> bool:
        return bool(getattr(settings, "my_source_api_key", ""))

    async def fetch(self, kind: DataKind, symbol: str, **params) -> pd.DataFrame:
        resp = await request(self.http, "GET", "https://api.example.com/news", params={"q": symbol})
        items = resp.json()["items"]
        if not items:
            raise NotFound(symbol)  # only for an unknown symbol; an empty result is just an empty frame
        return pd.DataFrame(
            [{"published": i["date"], "title": i["headline"], "url": i["link"], "source": i["outlet"],
              "summary": "", "sentiment": None, "label": None, "relevance": None} for i in items]
        )
```

Then:

1. Add the key to `Settings` in `backend/mosaic/config.py` and to `.env.example`.
2. Add the class to `BUILTIN` in `backend/mosaic/sources/__init__.py`. Order matters: the first enabled provider of a kind answers.
3. Save a real response in `backend/tests/fixtures/` (trim it, and strip anything personal) and test the parser with `respx` the way `tests/test_sources.py` does.

Rules every source follows:

- Dates are ISO strings (`"2026-12-11"`). No index on the DataFrame.
- Raise `NotFound` for an unknown symbol; raise anything else for a failed request. The registry falls back to the next source.
- Read-only. A source never places, changes or cancels an order.

No Python at all? Any MCP server can be a source through `mcp_sources.toml`. See `mcp_sources.example.toml`.

## Add a signal

A signal is a function in `backend/mosaic/analytics/signals.py` that returns the dates its events **became public**, plus a `SignalSpec` describing it.

```python
def short_squeeze(data: dict, min_rise_pct: float = 20) -> list[str]:
    df = data[DataKind.PRICES]
    ...
    return dates  # ["2026-03-04", ...]
```

Register it in `SIGNALS` with a name, a one-sentence description, the kinds of data it needs and its parameters (with sensible min, max and default). The back-test enters at the first close after each date, so a date that is too early creates look-ahead bias. Date by disclosure, not by when something happened.

Add a test in `tests/test_backtest.py` with a small hand-built DataFrame that shows exactly when the signal fires and when it doesn't.

## Pull requests

- One source or signal per pull request.
- `pytest -q` and `npm test` pass.
- Write UI copy in plain sentence case. Never phrase anything as a recommendation to buy or sell.
