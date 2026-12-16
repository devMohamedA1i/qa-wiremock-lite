"""Programmable local HTTP stub server with scenarios and call journaling."""

from __future__ import annotations

import asyncio
import re


class StubServer:
    def __init__(self):
        self.mappings = []
        self.journal = []
        self.scenario_state = {}
        self.server = None

    def stub(
        self,
        method,
        url,
        body=None,
        headers=None,
        required_headers=None,
        body_contains=None,
        times=None,
    ):
        mapping = {
            "method": str(method).upper(),
            "url": url,
            "status": 200,
            "response_headers": headers or {},
            "response_body": body if body is not None else b"",
            "required_headers": {k.lower(): v for k, v in (required_headers or {}).items()},
            "body_contains": body_contains,
            "hits": 0,
            "max_hits": times,
        }
        if isinstance(mapping["response_body"], str):
            mapping["response_body"] = mapping["response_body"].encode()
        self.mappings.append(mapping)
        return mapping

    def stub_sequence(self, method, url, responses):
        """Each response: {status, body, headers?}; consumed in order."""
        mapping = self.stub(method, url)
        mapping["sequence"] = []
        for response in responses:
            body = response.get("body", "")
            if isinstance(body, str):
                body = body.encode()
            mapping["sequence"].append(
                {
                    "status": int(response.get("status", 200)),
                    "headers": response.get("headers") or {},
                    "body": body,
                }
            )
        mapping["sequence_index"] = 0
        return mapping

    async def start(self, host="127.0.0.1", port=0):
        self.server = await asyncio.start_server(self._handle, host, port)
        return self.server

    @property
    def port(self):
        if self.server is None or not self.server.sockets:
            return None
        return self.server.sockets[0].getsockname()[1]

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    async def stop(self):
        if self.server:
            self.server.close()
            await self.server.wait_closed()
            self.server = None

    def _match(self, method, path, headers, body):
        for mapping in self.mappings:
            if mapping["method"] != method:
                continue
            pattern = mapping["url"]
            matched = (
                bool(re.fullmatch(pattern, path))
                if ("*" in pattern or "^" in pattern)
                else path == pattern
            )
            if not matched:
                continue
            if any(headers.get(k) != v for k, v in mapping["required_headers"].items()):
                continue
            if (
                mapping["body_contains"] is not None
                and mapping["body_contains"].encode() not in body
            ):
                continue
            if mapping["max_hits"] is not None and mapping["hits"] >= mapping["max_hits"]:
                continue
            return mapping
        return None

    async def _handle(self, reader, writer):
        try:
            header_blob = b""
            while b"\r\n\r\n" not in header_blob:
                chunk = await reader.read(4096)
                if not chunk:
                    return
                header_blob += chunk
            head, _, rest = header_blob.partition(b"\r\n\r\n")
            lines = head.decode("iso-8859-1").split("\r\n")
            method, target, _version = lines[0].split(" ", 2)
            headers = {}
            for line in lines[1:]:
                name, _, value = line.partition(":")
                headers[name.strip().lower()] = value.strip()
            length = int(headers.get("content-length", 0) or 0)
            body = rest
            while len(body) < length:
                chunk = await reader.read(4096)
                if not chunk:
                    break
                body += chunk
            body = body[:length]
            path = target.split("?", 1)[0]
            self.journal.append(
                {"method": method, "path": path, "headers": dict(headers), "body": body}
            )
            mapping = self._match(method, path, headers, body)
            if mapping is None:
                writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 9\r\n\r\nnot stubbed")
                await writer.drain()
                return
            mapping["hits"] += 1
            if "sequence" in mapping and mapping["sequence"]:
                index = min(mapping["sequence_index"], len(mapping["sequence"]) - 1)
                response = mapping["sequence"][index]
                mapping["sequence_index"] += 1
                status = response["status"]
                resp_headers = dict(response["headers"])
                resp_body = response["body"]
            else:
                status = mapping["status"]
                resp_headers = dict(mapping["response_headers"])
                resp_body = mapping["response_body"]
            reason = {
                200: "OK",
                201: "Created",
                400: "Bad Request",
                404: "Not Found",
                500: "Internal Server Error",
            }.get(status, "OK")
            header_lines = [f"HTTP/1.1 {status} {reason}"]
            for key, value in resp_headers.items():
                header_lines.append(f"{key}: {value}")
            header_lines.append(f"Content-Length: {len(resp_body)}")
            header_lines.append("Connection: close")
            writer.write(("\r\n".join(header_lines) + "\r\n\r\n").encode() + resp_body)
            await writer.drain()
        except (OSError, ValueError):
            return
        finally:
            writer.close()

    def verify(self, method, url, times=1):
        count = sum(
            1
            for entry in self.journal
            if entry["method"] == str(method).upper()
            and (
                entry["path"] == url or bool(re.fullmatch(url, entry["path"]))
                if ("*" in url or "^" in url)
                else entry["path"] == url
            )
        )
        return count == times

    def find_requests(self, method=None, path=None):
        return [
            e
            for e in self.journal
            if (method is None or e["method"] == str(method).upper())
            and (path is None or e["path"] == path)
        ]

    def reset(self):
        self.mappings.clear()
        self.journal.clear()
