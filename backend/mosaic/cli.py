"""`mosaic serve` runs the API; `mosaic export-demo` writes the static demo data."""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    parser = argparse.ArgumentParser(prog="mosaic", description="Mosaic research terminal. Not financial advice.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="run the API on http://localhost:8000")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    sub.add_parser("export-demo", help="write static JSON for the GitHub Pages demo", add_help=False)

    args, rest = parser.parse_known_args(argv)
    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("mosaic.api:app", host=args.host, port=args.port, reload=args.reload)
    elif args.cmd == "export-demo":
        from mosaic.export_demo import main as export_main

        export_main(rest)


if __name__ == "__main__":
    main()
