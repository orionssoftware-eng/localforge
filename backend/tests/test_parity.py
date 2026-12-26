"""Test di regressione sui flussi principali dopo il refactoring modulare (P1)."""

import json
import os
import sqlite3
import subprocess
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
from helpers import asgi_request, json_request

pytestmark = pytest.mark.integration


class ParityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = (
            config.DB_PATH,
            config.SNAPSHOTS_DIR,
            config.BASE_PROJECTS_DIR,
        )
        config.DB_PATH = os.path.join(self.tmp.name, "test.db")
        config.SNAPSHOTS_DIR = os.path.join(self.tmp.name, "snapshots")
        config.BASE_PROJECTS_DIR = os.path.join(self.tmp.name, "projects")
        main.setup_database()
        self.project_dir = os.path.join(config.BASE_PROJECTS_DIR, "demo")
        os.makedirs(self.project_dir, exist_ok=True)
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

    def test_version_settings_and_agent_discovery(self):
        status, data = asgi_request(main.app, "GET", "/api/version", {"host": "localhost:8000"})
        self.assertEqual(status, 200)
        self.assertIn("version", data)

        status, data = asgi_request(main.app, "GET", "/api/settings", {"host": "localhost:8000"})
        self.assertEqual(status, 200)
        self.assertIn("language", data)

        status, data = json_request(
            main.app, "PUT", "/api/settings", {"language": "it", "default_local_ai": "ollama::qwen"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["language"], "it")
        self.assertEqual(data["default_local_ai"], "ollama::qwen")

        ollama_out = "NAME ID SIZE MODIFIED\nqwen2.5-coder:7b abc 4.7GB 2 weeks ago\n"
        magnitude_out = json.dumps(
            {"models": [{"modelId": "hf:test/model", "acquisitionState": {"_tag": "Installed"},
                         "presentation": {"displayName": "Test Model"}}]}
        )

        def fake_run(cmd, **kwargs):
            if cmd[0] == "ollama":
                return mock.Mock(returncode=0, stdout=ollama_out, stderr="")
            return mock.Mock(returncode=0, stdout=magnitude_out, stderr="")

        with mock.patch("agents.ollama.subprocess.run", side_effect=fake_run), \
             mock.patch("agents.magnitude.subprocess.run", side_effect=fake_run):
            status, data = asgi_request(main.app, "GET", "/api/agents/models", {"host": "localhost:8000"})
        self.assertEqual(status, 200)
        engines = {item["engine"]: item for item in data["agents"]}
        self.assertEqual(engines["ollama"]["models"][0]["id"], "qwen2.5-coder:7b")
        self.assertEqual(engines["magnitude"]["models"][0]["label"], "Test Model")

    def test_project_lifecycle(self):
        status, data = json_request(
            main.app,
            "POST",
            "/api/project/create",
            {"project_name": "Nuovo", "project_path": "Nuovo", "user_id": "owner"},
        )
        self.assertEqual(status, 200)
        new_id = data["id"]
        self.assertFalse(data["consent_granted"])

        status, data = json_request(
            main.app, "POST", f"/api/project/{new_id}/consent", {"user_id": "owner"}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["consent_granted"])

        status, data = asgi_request(
            main.app, "GET", f"/api/project/{new_id}/settings", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["name"], "Nuovo")

        status, data = json_request(
            main.app, "POST", f"/api/project/{new_id}/inspect-path",
            {"project_path": os.path.join(config.BASE_PROJECTS_DIR, "Nuovo")},
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["exists"])
        self.assertTrue(data["is_dir"])

        status, data = json_request(
            main.app, "PUT", f"/api/project/{new_id}/settings", {"name": "Rinominato"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["name"], "Rinominato")

        status, data = asgi_request(
            main.app, "GET", f"/api/project/{new_id}/consent_status", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["consent_granted"])

        status, data = asgi_request(
            main.app, "GET", "/api/projects", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(data["projects"]), 2)

        status, data = asgi_request(
            main.app, "DELETE", f"/api/project/{new_id}", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "Project deleted")

    def test_file_folder_crud_search_history_and_pending(self):
        p = self.pid
        status, _ = json_request(
            main.app, "POST", f"/api/project/{p}/folders/create", {"parent": "", "name": "src"}
        )
        self.assertEqual(status, 200)

        status, _ = json_request(
            main.app, "POST", f"/api/project/{p}/files/create",
            {"folder": "src", "filename": "app.py", "content": "print('hello')\n"},
        )
        self.assertEqual(status, 200)

        status, data = asgi_request(
            main.app, "GET", f"/api/project/{p}/files/src/app.py", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["content"], "print('hello')\n")

        status, data = asgi_request(
            main.app, "GET", f"/api/project/{p}/tree", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["tree"][0]["name"], "src")

        status, _ = json_request(
            main.app, "POST", f"/api/project/{p}/files/src/app.py/write", "print('v2')\n"
        )
        self.assertEqual(status, 200)
        status, _ = json_request(
            main.app, "PATCH", f"/api/project/{p}/files/src/app.py",
            {"old_string": "v2", "new_string": "v3"},
        )
        self.assertEqual(status, 200)
        with open(os.path.join(self.project_dir, "src", "app.py"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "print('v3')\n")

        status, data = asgi_request(
            main.app, "GET", f"/api/project/{p}/search?q=v3", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["content_matches"][0]["path"], "src/app.py")

        status, _ = json_request(
            main.app, "POST", f"/api/project/{p}/files/rename",
            {"path": "src/app.py", "new_name": "main.py"},
        )
        self.assertEqual(status, 200)

        status, data = asgi_request(
            main.app, "GET", f"/api/project/{p}/history", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertGreater(len(data["history"]), 0)

        # Azione in attesa: approve e reject
        conn = sqlite3.connect(config.DB_PATH)
        conn.execute(
            "INSERT INTO pending_actions (project_id, tool, filename, arguments, status, created_at) "
            "VALUES (?, 'write_file', 'src/from_agent.txt', ?, 'pending', '2026-01-01T00:00:00Z')",
            (p, json.dumps({"filename": "src/from_agent.txt", "content": "agent"})),
        )
        first_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO pending_actions (project_id, tool, filename, arguments, status, created_at) "
            "VALUES (?, 'write_file', 'src/rejected.txt', ?, 'pending', '2026-01-01T00:00:00Z')",
            (p, json.dumps({"filename": "src/rejected.txt", "content": "no"})),
        )
        second_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.commit()
        conn.close()

        status, data = asgi_request(
            main.app, "GET", f"/api/project/{p}/pending_actions", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(data["pending_actions"]), 2)

        status, data = asgi_request(
            main.app, "POST", f"/api/project/{p}/pending_actions/{first_id}/approve",
            {"host": "localhost:8000"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(os.path.isfile(os.path.join(self.project_dir, "src", "from_agent.txt")))

        status, data = asgi_request(
            main.app, "POST", f"/api/project/{p}/pending_actions/{second_id}/reject",
            {"host": "localhost:8000"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "rejected")
        self.assertFalse(os.path.isfile(os.path.join(self.project_dir, "src", "rejected.txt")))

        status, _ = json_request(
            main.app, "POST", f"/api/project/{p}/folders/delete", {"path": "src"}
        )
        self.assertEqual(status, 200)
        status, data = asgi_request(
            main.app, "GET", f"/api/project/{p}/history", {"host": "localhost:8000"}
        )
        folder_deleted = next(e for e in data["history"] if e["action"] == "folder_deleted")
        self.assertTrue(folder_deleted["can_restore"])
        status, data = asgi_request(
            main.app, "POST",
            f"/api/project/{p}/history/{folder_deleted['id']}/restore",
            {"host": "localhost:8000"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(os.path.isdir(os.path.join(self.project_dir, "src")))

        status, _ = json_request(
            main.app, "POST", f"/api/project/{p}/folders/rename",
            {"path": "src", "new_name": "lib"},
        )
        self.assertEqual(status, 200)
        status, _ = json_request(
            main.app, "POST", f"/api/project/{p}/files/delete", {"path": "lib/main.py"}
        )
        self.assertEqual(status, 200)

    def test_chat_and_clipboard_with_mocked_agent(self):
        agent_response = {
            "response": "ok",
            "actions": [],
            "pending_actions": [],
            "written_files": [],
            "engine": "ollama",
            "model": "qwen",
        }
        with open(os.path.join(self.project_dir, "readme.md"), "w", encoding="utf-8") as fh:
            fh.write("# Demo")
        with mock.patch("api.chat.call_local_agent", return_value=agent_response) as chat_mock, \
             mock.patch("input_history.clipboard.call_local_agent", return_value=agent_response) as clip_mock:
            status, data = json_request(
                main.app, "POST", f"/api/project/{self.pid}/chat",
                {"query": "spiega", "file_filenames": ["readme.md"], "engine": "ollama"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(data["response"], "ok")
            self.assertEqual(data["agent_source"], "Local")
            self.assertEqual(data["context_files"], ["readme.md"])
            self.assertIn("Contesto allegato:", chat_mock.call_args[0][0])

            status, data = json_request(
                main.app, "POST", f"/api/input/clipboard/{self.pid}", "testo copiato"
            )
            self.assertEqual(status, 200)
            self.assertEqual(data["input_source"], "Clipboard")
            self.assertEqual(clip_mock.call_args[0][0], "testo copiato")


class WebBrowseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_root = config.BROWSE_ROOT
        config.BROWSE_ROOT = os.path.join(self.tmp.name, "server_projects")
        os.makedirs(config.BROWSE_ROOT, exist_ok=True)
        os.makedirs(os.path.join(config.BROWSE_ROOT, "Alpha", "Nested"), exist_ok=True)
        with open(os.path.join(config.BROWSE_ROOT, "Alpha", "note.txt"), "w", encoding="utf-8") as fh:
            fh.write("file")

    def tearDown(self):
        config.BROWSE_ROOT = self.old_root
        self.tmp.cleanup()

    def test_list_root_and_subfolder(self):
        status, data = asgi_request(
            main.app, "GET", "/api/browse-folders", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["current"], "")
        self.assertIsNone(data["parent"])
        self.assertEqual([f["name"] for f in data["folders"]], ["Alpha"])
        self.assertEqual(data["folders"][0]["path"], "Alpha")

        status, data = asgi_request(
            main.app, "GET", "/api/browse-folders?path=Alpha", {"host": "localhost:8000"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["current"], "Alpha")
        self.assertEqual(data["parent"], "")
        self.assertEqual([f["name"] for f in data["folders"]], ["Nested"])
        self.assertEqual(data["folders"][0]["path"], "Alpha/Nested")

        # Percorso assoluto interno alla radice è accettato e normalizzato.
        status, data = asgi_request(
            main.app,
            "GET",
            "/api/browse-folders?path=" + os.path.join(config.BROWSE_ROOT, "Alpha", "Nested"),
            {"host": "localhost:8000"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["current"], "Alpha/Nested")

    def test_traversal_and_external_roots_rejected(self):
        for bad in ("../", "Alpha/../../outside", "C:\\Windows", "/etc"):
            status, _ = asgi_request(
                main.app, "GET", "/api/browse-folders?path=" + bad, {"host": "localhost:8000"}
            )
            self.assertIn(status, (400, 404), bad)

    def test_create_folder_and_validation(self):
        status, data = json_request(
            main.app, "POST", "/api/browse-folders/create", {"path": "Alpha", "name": "Beta"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["created"], "Alpha/Beta")
        self.assertTrue(os.path.isdir(os.path.join(config.BROWSE_ROOT, "Alpha", "Beta")))
        self.assertIn("Beta", [f["name"] for f in data["folders"]])

        status, _ = json_request(
            main.app, "POST", "/api/browse-folders/create", {"path": "", "name": "../Escape"}
        )
        self.assertEqual(status, 400)


class StartupImportTests(unittest.TestCase):
    def test_import_as_backend_main_from_workspace_root(self):
        """Simula `uvicorn backend.main:app` lanciato dalla root del progetto."""
        root = os.path.dirname(BACKEND_DIR)
        script = "import backend.main as m; print(len(m.app.routes))"
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertGreaterEqual(int(result.stdout.strip()), 35)


if __name__ == "__main__":
    unittest.main()
