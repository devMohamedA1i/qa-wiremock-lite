import asyncio
import json
import urllib.error
import urllib.request

from qa_wiremock_lite import StubServer
from qa_wiremock_lite.cli import main


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def test_stub_match_and_journal():
    async def scenario():
        server = StubServer()
        server.stub("GET", "/hello", body="world")
        server.stub("POST", "/echo", body="got it", required_headers={"x-test": "1"})
        await server.start()
        try:
            return server
        except Exception:
            await server.stop()
            raise

    async def run():
        server = await scenario()
        base = server.url
        results = {}
        for label, fn in [
            ("get", lambda: _get(f"{base}/hello")),
            ("missing", lambda: _get(f"{base}/nope")),
        ]:
            loop = asyncio.get_running_loop()
            results[label] = await loop.run_in_executor(None, fn)
        await server.stop()
        return results, server

    results, server = asyncio.run(run())
    assert results["get"] == (200, "world")
    assert results["missing"][0] == 404
    assert server.verify("GET", "/hello", times=1)
    assert len(server.journal) == 2


def test_sequence_scenario():
    async def run():
        server = StubServer()
        server.stub_sequence(
            "GET", "/flaky", [{"status": 500, "body": "boom"}, {"status": 200, "body": "ok"}]
        )
        await server.start()
        loop = asyncio.get_running_loop()
        first = await loop.run_in_executor(None, lambda: _get(f"{server.url}/flaky"))
        second = await loop.run_in_executor(None, lambda: _get(f"{server.url}/flaky"))
        await server.stop()
        return first, second

    first, second = asyncio.run(run())
    assert first == (500, "boom")
    assert second == (200, "ok")


def test_cli(capsys):
    assert main(["--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["results"][1]["status"] == 500
    assert payload["results"][2]["status"] == 200
