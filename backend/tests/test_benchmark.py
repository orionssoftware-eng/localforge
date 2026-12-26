"""Test del modulo Benchmark (P3) senza dipendenze esterne."""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(TESTS_DIR)
for path in (BACKEND_DIR, TESTS_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

import core.config as config
import main
import pytest
from benchmark import runner
from benchmark.hardware import get_hardware_profile
from helpers import asgi_request, json_request

pytestmark = pytest.mark.benchmark


class _FakeResponse:
    def __init__(self, data: bytes):
        self._data = data

    def __iter__(self):
        return iter(self._data.splitlines(keepends=True))

    def close(self):
        pass


class HardwareTests(unittest.TestCase):
    def test_profile_contains_expected_sections(self):
        profile = get_hardware_profile()
        self.assertIn("platform", profile)
        self.assertIn("cpu", profile)
        self.assertIn("memory", profile)
        self.assertIn("gpus", profile)
        self.assertIsInstance(profile["gpus"], list)

    def test_missing_external_probes_do_not_break(self):
        with mock.patch("benchmark.hardware.subprocess.run", side_effect=FileNotFoundError):
            profile = get_hardware_profile()
        self.assertIsInstance(profile["cpu"]["logical_cores"], int)
        self.assertEqual(profile["gpus"], [])


class BenchmarkRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = (config.DB_PATH, config.SNAPSHOTS_DIR, config.BASE_PROJECTS_DIR)
        config.DB_PATH = os.path.join(self.tmp.name, "test.db")
        config.SNAPSHOTS_DIR = os.path.join(self.tmp.name, "snapshots")
        config.BASE_PROJECTS_DIR = os.path.join(self.tmp.name, "projects")
        main.setup_database()

    def tearDown(self):
        config.DB_PATH, config.SNAPSHOTS_DIR, config.BASE_PROJECTS_DIR = self.old
        self.tmp.cleanup()

    def test_run_persists_metrics_and_hardware(self):
        events = [
            {"type": "meta", "engine": "ollama", "model": "demo"},
            {"type": "token", "content": "Risposta"},
            {
                "type": "done",
                "metrics": {"elapsed_ms": 500.0, "first_token_ms": 100.0, "eval_count": 10},
            },
        ]
        with mock.patch("benchmark.runner.get_hardware_profile", return_value={"gpus": []}), mock.patch(
            "benchmark.runner.stream_agent_events", return_value=iter(events)
        ):
            result = runner.run_benchmark("ollama", "demo", max_tokens=64)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["model"], "demo")
        self.assertEqual(result["metrics"]["tokens_per_second"], 20.0)
        self.assertEqual(result["metrics"]["tps_source"], "estimated")
        self.assertEqual(result["hardware"], {"gpus": []})

        history = runner.list_benchmark_runs()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["id"], result["id"])
        self.assertEqual(runner.delete_benchmark_runs(), 1)
        self.assertEqual(runner.list_benchmark_runs(), [])

    def test_provider_tps_is_preferred(self):
        events = [
            {"type": "meta", "engine": "ollama", "model": "demo"},
            {"type": "token", "content": "Risposta"},
            {
                "type": "done",
                "metrics": {
                    "elapsed_ms": 500.0,
                    "eval_count": 10,
                    "eval_duration_ns": 250_000_000,
                    "tokens_per_second": 40.0,
                },
            },
        ]
        with mock.patch("benchmark.runner.get_hardware_profile", return_value={}), mock.patch(
            "benchmark.runner.stream_agent_events", return_value=iter(events)
        ):
            result = runner.run_benchmark("ollama", "demo")
        self.assertEqual(result["metrics"]["tokens_per_second"], 40.0)
        self.assertEqual(result["metrics"]["tps_source"], "provider")

    def test_error_event_is_recorded(self):
        events = [{"type": "error", "error": "Modello non disponibile"}]
        with mock.patch("benchmark.runner.get_hardware_profile", return_value={}), mock.patch(
            "benchmark.runner.stream_agent_events", return_value=iter(events)
        ):
            result = runner.run_benchmark("magnitude", "missing")
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"], "Modello non disponibile")
        self.assertEqual(runner.list_benchmark_runs()[0]["status"], "error")

    def test_ndjson_stream_propagates_max_tokens(self):
        captured = {}

        def fake_urlopen(request, timeout=300):
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            lines = [
                {"message": {"content": "OK"}, "done": False},
                {
                    "message": {"content": ""},
                    "done": True,
                    "eval_count": 2,
                    "eval_duration": 100_000_000,
                },
            ]
            return _FakeResponse(("\n".join(json.dumps(x) for x in lines) + "\n").encode("utf-8"))

        with mock.patch("agents.streaming._resolve_ollama_model", return_value=("demo", None)), mock.patch(
            "benchmark.runner.get_hardware_profile", return_value={}
        ), mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            result = runner.run_benchmark("ollama", "demo", max_tokens=32)

        self.assertEqual(captured["payload"]["options"]["num_predict"], 32)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["metrics"]["tokens_per_second"], 20.0)


class BenchmarkApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = (config.DB_PATH, config.SNAPSHOTS_DIR, config.BASE_PROJECTS_DIR)
        config.DB_PATH = os.path.join(self.tmp.name, "test.db")
        config.SNAPSHOTS_DIR = os.path.join(self.tmp.name, "snapshots")
        config.BASE_PROJECTS_DIR = os.path.join(self.tmp.name, "projects")
        main.setup_database()

    def tearDown(self):
        config.DB_PATH, config.SNAPSHOTS_DIR, config.BASE_PROJECTS_DIR = self.old
        self.tmp.cleanup()

    def test_hardware_endpoint(self):
        status, data = json_request(main.app, "GET", "/api/benchmark/hardware", None)
        self.assertEqual(status, 200)
        self.assertIn("cpu", data)
        self.assertIn("memory", data)

    def test_run_list_and_clear_endpoints(self):
        events = [
            {"type": "meta", "engine": "ollama", "model": "demo"},
            {"type": "token", "content": "OK"},
            {"type": "done", "metrics": {"elapsed_ms": 250.0, "eval_count": 2}},
        ]
        with mock.patch("benchmark.runner.get_hardware_profile", return_value={}), mock.patch(
            "benchmark.runner.stream_agent_events", return_value=iter(events)
        ):
            status, data = json_request(
                main.app,
                "POST",
                "/api/benchmark/run",
                {"engine": "ollama", "model": "demo", "max_tokens": 64},
            )
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["metrics"]["eval_count"], 2)

        status, listing = json_request(main.app, "GET", "/api/benchmark/runs", None)
        self.assertEqual(status, 200)
        self.assertEqual(len(listing["runs"]), 1)

        status, cleared = asgi_request(
            main.app, "DELETE", "/api/benchmark/runs", headers={"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(cleared["deleted"], 1)

    def test_invalid_max_tokens_rejected(self):
        status, _ = json_request(
            main.app, "POST", "/api/benchmark/run", {"max_tokens": 9999}
        )
        self.assertEqual(status, 422)


if __name__ == "__main__":
    unittest.main()
