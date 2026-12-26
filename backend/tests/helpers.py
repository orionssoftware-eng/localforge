"""Helper ASGI per test senza dipendenze HTTP esterne."""

import asyncio
import json


def asgi_request(app, method, path, headers=None, body=b""):
    raw_headers = [
        (key.lower().encode("latin-1"), value.encode("latin-1"))
        for key, value in (headers or {}).items()
    ]
    clean_path, _, query = path.partition("?")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": clean_path,
        "raw_path": clean_path.encode(),
        "query_string": query.encode("latin-1"),
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("localhost", 8000),
    }
    sent = []

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(app(scope, receive, send))
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    payload = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    try:
        data = json.loads(payload.decode("utf-8")) if payload else None
    except ValueError:
        data = payload
    return status, data


def json_request(app, method, path, payload, headers=None):
    body = json.dumps(payload).encode("utf-8")
    req_headers = {
        "host": "localhost:8000",
        "content-type": "application/json",
        "content-length": str(len(body)),
    }
    req_headers.update(headers or {})
    return asgi_request(app, method, path, req_headers, body)
