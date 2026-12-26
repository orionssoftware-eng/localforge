"""Test dello streaming SSE (P2) senza dipendenze HTTP esterne."""

import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(TESTS_DIR)
for path in (BACKEND_DIR, TESTS_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

import core.config as config
import main
import pytest
from agents import streaming
from helpers import asgi_request, json_request

pytestmark = pytest.mark.streaming


class _FakeResponse(io.BytesIO):
    def close(self):
        super().close()


def _ndjson_response(lines):
    return _FakeResponse(("\n".join(json.dumps(item) for item in lines) + "\n").encode("utf-8"))


def _sse_response(lines):
    encoded = [line if isinstance(line, str) else json.dumps(line) for line in lines]
    return _FakeResponse(
        ("\n".join(f"data: {line}" for line in encoded) + "\n\ndata: [DONE]\n\n").encode("utf-8")
    )


class OllamaStreamingTests(unittest.TestCase):
    def test_ndjson_is_parsed_into_token_and_done_events(self):
        ndjson = [
            {"message": {"role": "assistant", "content": "Ciao "}, "done": False},
            {"message": {"role": "assistant", "content": "mondo"}, "done": False},
            {
                "message": {"role": "assistant", "content": ""},
                "done": True,
                "eval_count": 10,
                "eval_duration": 500_000_000,
                "total_duration": 800_000_000,
            },
        ]
        with mock.patch("urllib.request.urlopen", return_value=_ndjson_response(ndjson)):
            events = list(streaming.iter_ollama_stream([{"role": "user", "content": "hi"}], "demo"))

        self.assertEqual([e["type"] for e in events], ["token", "token", "done"])
        self.assertEqual(events[0]["content"] + events[1]["content"], "Ciao mondo")
        self.assertEqual(events[2]["metrics"]["eval_count"], 10)
        self.assertEqual(events[2]["metrics"]["tokens_per_second"], 20.0)

    def test_connection_error_emits_error_event_without_unbound_variable(self):
        with mock.patch(
            "urllib.request.urlopen", side_effect=urllib.error.URLError("connection refused")
        ):
            events = list(streaming.iter_ollama_stream([{"role": "user", "content": "hi"}], "demo"))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "error")
        self.assertIn("connection refused", events[0]["error"])


class OpenAICompatibleStreamingTests(unittest.TestCase):
    def test_sse_delta_chunks(self):
        chunks = [
            {"choices": [{"delta": {"content": "Primo "}}]},
            {"choices": [{"delta": {"content": "token"}}]},
            {"choices": [{"delta": {}}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}},
        ]
        req = mock.Mock()
        with mock.patch("urllib.request.urlopen", return_value=_sse_response(chunks)):
            events = list(streaming._iter_openai_compat_stream(req))

        self.assertEqual([e["type"] for e in events], ["token", "token", "done"])
        self.assertEqual(events[0]["content"] + events[1]["content"], "Primo token")
        self.assertEqual(events[2]["metrics"]["eval_count"], 2)

    def test_stream_unsupported_falls_back_to_non_streaming(self):
        error = urllib.error.HTTPError(
            "http://localhost", 400, "Bad Request", {}, io.BytesIO(b'{"error": "stream unsupported"}')
        )
        with mock.patch("urllib.request.urlopen", side_effect=error), mock.patch(
            "agents.streaming._magnitude_chat",
            return_value={"content": "Risposta completa"},
        ):
            events = list(streaming.iter_magnitude_stream([{"role": "user", "content": "hi"}], "demo"))
        self.assertEqual([e["type"] for e in events], ["token", "done"])
        self.assertEqual(events[0]["content"], "Risposta completa")
        self.assertTrue(events[1]["metrics"]["fallback"])


class StreamAgentEventsTests(unittest.TestCase):
    def test_meta_tokens_and_timing_metrics(self):
        ndjson = [
            {"message": {"role": "assistant", "content": "Risposta"}, "done": False},
            {
                "message": {"role": "assistant", "content": ""},
                "done": True,
                "eval_count": 4,
                "eval_duration": 200_000_000,
            },
        ]
        with mock.patch("agents.streaming._resolve_ollama_model", return_value=("demo-model", None)), mock.patch(
            "urllib.request.urlopen", return_value=_ndjson_response(ndjson)
        ):
            events = list(streaming.stream_agent_events("Ciao", engine="ollama", model="demo-model"))

        self.assertEqual(events[0]["type"], "meta")
        self.assertEqual(events[0]["model"], "demo-model")
        self.assertEqual(events[1]["content"], "Risposta")
        self.assertEqual(events[-1]["type"], "done")
        self.assertIn("elapsed_ms", events[-1]["metrics"])
        self.assertIn("first_token_ms", events[-1]["metrics"])
        self.assertEqual(events[-1]["metrics"]["tokens_per_second"], 20.0)

    def test_unsupported_engine_emits_error(self):
        events = list(streaming.stream_agent_events("Ciao", engine="unknown"))
        self.assertEqual(events[0]["type"], "error")
        self.assertIn("non supportato", events[0]["error"])


class ChatStreamEndpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = (config.DB_PATH, config.SNAPSHOTS_DIR, config.BASE_PROJECTS_DIR)
        config.DB_PATH = os.path.join(self.tmp.name, "test.db")
        config.SNAPSHOTS_DIR = os.path.join(self.tmp.name, "snapshots")
        config.BASE_PROJECTS_DIR = os.path.join(self.tmp.name, "projects")
        main.setup_database()
        self.project_dir = os.path.join(config.BASE_PROJECTS_DIR, "demo")
        os.makedirs(self.project_dir, exist_ok=True)
        with open(os.path.join(self.project_dir, "note.md"), "w", encoding="utf-8") as f:
            f.write("Contenuto allegato")
        conn = sqlite3.connect(config.DB_PATH)
        conn.execute(
            "INSERT INTO projects (name, project_path, user_id, consent_granted) VALUES (?, ?, ?, 1)",
            ("Demo", self.project_dir, "owner"),
        )
        conn.commit()
        self.pid = conn.execute("SELECT id FROM projects").fetchone()[0]
        conn.close()

    def tearDown(self):
        config.DB_PATH, config.SNAPSHOTS_DIR, config.BASE_PROJECTS_DIR = self.old
        self.tmp.cleanup()

    def test_endpoint_streams_valid_sse_frames_with_attachment_context(self):
        ndjson = [
            {"message": {"role": "assistant", "content": "Ok"}, "done": True, "eval_count": 1, "eval_duration": 100_000_000},
        ]
        captured = {}

        def fake_urlopen(request, timeout=300):
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            return _ndjson_response(ndjson)

        with mock.patch("agents.streaming._resolve_ollama_model", return_value=("demo", None)), mock.patch(
            "urllib.request.urlopen", side_effect=fake_urlopen
        ):
            status, payload = asgi_request(
                main.app,
                "POST",
                f"/api/project/{self.pid}/chat/stream",
                body=json.dumps(
                    {"query": "Riassumi", "file_filenames": ["note.md"], "engine": "ollama", "model": "demo"}
                ).encode("utf-8"),
                headers={"host": "localhost:8000", "content-type": "application/json"},
            )

        self.assertEqual(status, 200)
        self.assertIsInstance(payload, bytes)
        frames = [
            json.loads(line[5:].strip())
            for line in payload.decode("utf-8").splitlines()
            if line.startswith("data: ")
        ]
        self.assertEqual(frames[0]["type"], "meta")
        self.assertEqual(frames[1]["content"], "Ok")
        self.assertEqual(frames[2]["type"], "done")
        self.assertIn("Contenuto allegato", captured["payload"]["messages"][0]["content"])
        self.assertTrue(captured["payload"]["stream"])

    def test_endpoint_rejects_missing_consent(self):
        conn = sqlite3.connect(config.DB_PATH)
        conn.execute("UPDATE projects SET consent_granted = 0 WHERE id = ?", (self.pid,))
        conn.commit()
        conn.close()
        status, _ = json_request(
            main.app,
            "POST",
            f"/api/project/{self.pid}/chat/stream",
            {"query": "Ciao"},
        )
        self.assertIn(status, (400, 403))


if __name__ == "__main__":
    unittest.main()
