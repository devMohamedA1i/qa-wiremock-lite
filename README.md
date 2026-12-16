# qa-wiremock-lite

Programmable local HTTP stub server with request matching, stateful response sequences, and a call journal for assertions. A Python package for property testing, fuzzing, and load simulation that runs locally, with a test suite designed to pass completely offline.

## Problem

Integration tests need a controllable HTTP peer. This stub server matches method/path/headers/body, plays scripted sequences (500 then 200), and journals every call.

## Quickstart

1. Install:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

2. Run the stub demo:

```bash
qa-wiremock-lite --json
```

3. Python API:

```bash
python3 -c "import asyncio; from qa_wiremock_lite import StubServer; ..."
```

## Architecture

Mappings match exact paths or regex patterns when they contain `*`/`^`, plus required-header and body-substring guards and optional hit caps. `stub_sequence` consumes scripted responses in order, holding the last. `verify` counts journal entries by method/path.

## Usage

```python
from qa_wiremock_lite import StubServer

server = StubServer()
server.stub("GET", "/hello", body="world")
await server.start()
```

CLI flags: `--json` (demo: stubbed hello, flaky sequence, one 404).

## License

Apache-2.0. See [LICENSE](LICENSE).
