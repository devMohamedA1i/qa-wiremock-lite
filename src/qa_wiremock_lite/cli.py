"""CLI for qa-wiremock-lite."""

from __future__ import annotations

import argparse
import asyncio
import json
import urllib.request

from . import __version__
from .core import StubServer


def _fetch(url, path):
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return {"path": path, "status": response.status, "body": response.read().decode()}
    except urllib.error.HTTPError as exc:
        return {"path": path, "status": exc.code, "body": exc.read().decode()}


def build_parser():
    p = argparse.ArgumentParser(
        prog="qa-wiremock-lite", description="Demo stub server matching and journaling."
    )
    p.add_argument("--json", action="store_true")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)

    async def run():
        server = StubServer()
        server.stub("GET", "/hello", body="world", headers={"Content-Type": "text/plain"})
        server.stub_sequence(
            "GET", "/flaky", [{"status": 500, "body": "boom"}, {"status": 200, "body": "ok"}]
        )
        await server.start()
        try:
            results = []
            for path in ("/hello", "/flaky", "/flaky", "/missing"):
                results.append(await asyncio.to_thread(_fetch, f"{server.url}{path}", path))
            return {
                "results": results,
                "journal": [{"method": j["method"], "path": j["path"]} for j in server.journal],
            }
        finally:
            await server.stop()

    result = asyncio.run(run())
    print(json.dumps(result, indent=2) if args.json else f"requests={len(result['journal'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
