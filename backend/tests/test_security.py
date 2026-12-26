"""Test di sicurezza di base (P0) senza dipendenze esterne."""

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

import core.config as config
import main
import pytest
import security
from helpers import asgi_request

pytestmark = pytest.mark.security


class SecurityHelpersTests(unittest.TestCase):
    def test_secret_roundtrip(self):
        secret = "sk-test-1234567890abcdef"
        stored = security.encrypt_secret(secret)
        if os.name == "nt" and stored.startswith(security.DPAPI_PREFIX):
            self.assertNotIn(secret, stored)
            self.assertEqual(security.decrypt_secret(stored), secret)
        else:
            self.assertEqual(stored, secret)
            self.assertEqual(security.decrypt_secret(stored), secret)

    def test_legacy_plaintext_secret(self):
        self.assertEqual(security.decrypt_secret("legacy-key"), "legacy-key")

    def test_corrupted_dpapi_blob_returns_empty(self):
        self.assertEqual(security.decrypt_secret(security.DPAPI_PREFIX + "!!!non-base64!!!"), "")


class LocalAccessMiddlewareTests(unittest.TestCase):
    def test_unknown_host_is_rejected(self):
        status, data = asgi_request(
            main.app, "GET", "/api/version", {"host": "evil.example:8000"}
        )
        self.assertEqual(status, 403)
        self.assertIn("Host", data["detail"])

    def test_unknown_origin_is_rejected(self):
        status, data = asgi_request(
            main.app,
            "GET",
            "/api/version",
            {"host": "localhost:8000", "origin": "https://evil.example"},
        )
        self.assertEqual(status, 403)
        self.assertIn("Origine", data["detail"])

    def test_local_origin_is_allowed(self):
        status, data = asgi_request(
            main.app,
            "GET",
            "/api/version",
            {"host": "localhost:8000", "origin": "http://localhost:8000"},
        )
        self.assertEqual(status, 200)
        self.assertIn("version", data)

    def test_auth_token_enforcement(self):
        with mock.patch.dict(os.environ, {"LOCALFORGE_AUTH_TOKEN": "segreto"}):
            status, _ = asgi_request(main.app, "GET", "/api/version", {"host": "localhost:8000"})
            self.assertEqual(status, 401)

            status, _ = asgi_request(
                main.app,
                "GET",
                "/api/version",
                {"host": "localhost:8000", "x-localforge-token": "sbagliato"},
            )
            self.assertEqual(status, 401)

            status, _ = asgi_request(
                main.app,
                "GET",
                "/api/version",
                {"host": "localhost:8000", "x-localforge-token": "segreto"},
            )
            self.assertEqual(status, 200)

            status, _ = asgi_request(
                main.app,
                "GET",
                "/api/version",
                {"host": "localhost:8000", "authorization": "Bearer segreto"},
            )
            self.assertEqual(status, 200)


class CloudKeyAtRestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = config.DB_PATH
        self.old_snaps = config.SNAPSHOTS_DIR
        config.DB_PATH = os.path.join(self.tmp.name, "test.db")
        config.SNAPSHOTS_DIR = os.path.join(self.tmp.name, "snapshots")
        main.setup_database()

    def tearDown(self):
        config.DB_PATH = self.old_db
        config.SNAPSHOTS_DIR = self.old_snaps
        self.tmp.cleanup()

    def test_api_key_encrypted_in_db_and_masked_in_response(self):
        secret = "sk-cloud-abc123456789"
        body = json.dumps(
            {
                "name": "TestCloud",
                "base_url": "https://api.example.com/v1",
                "model": "test-model",
                "api_key": secret,
            }
        ).encode("utf-8")
        status, data = asgi_request(
            main.app,
            "POST",
            "/api/settings/cloud-ais",
            {
                "host": "localhost:8000",
                "content-type": "application/json",
                "content-length": str(len(body)),
            },
            body,
        )
        self.assertEqual(status, 200)
        self.assertNotEqual(data["cloud_ai"]["api_key_masked"], secret)
        self.assertNotIn("api_key", data["cloud_ai"])

        conn = sqlite3.connect(config.DB_PATH)
        stored = conn.execute("SELECT api_key FROM cloud_ais WHERE id = ?", (data["cloud_ai"]["id"],)).fetchone()[0]
        conn.close()
        if os.name == "nt":
            self.assertTrue(stored.startswith(security.DPAPI_PREFIX))
        self.assertNotEqual(stored, secret)
        self.assertEqual(security.decrypt_secret(stored), secret)

        # Aggiornamento senza nuova chiave deve conservare la chiave decifrata.
        update_body = json.dumps({"name": "TestCloud2"}).encode("utf-8")
        status, updated = asgi_request(
            main.app,
            "PUT",
            f"/api/settings/cloud-ais/{data['cloud_ai']['id']}",
            {
                "host": "localhost:8000",
                "content-type": "application/json",
                "content-length": str(len(update_body)),
            },
            update_body,
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["cloud_ai"]["name"], "TestCloud2")
        conn = sqlite3.connect(config.DB_PATH)
        stored2 = conn.execute("SELECT api_key FROM cloud_ais WHERE id = ?", (data["cloud_ai"]["id"],)).fetchone()[0]
        conn.close()
        self.assertEqual(security.decrypt_secret(stored2), secret)


class UploadLimitsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = config.DB_PATH
        self.old_snaps = config.SNAPSHOTS_DIR
        self.old_limit = config.MAX_UPLOAD_BYTES
        config.DB_PATH = os.path.join(self.tmp.name, "test.db")
        config.SNAPSHOTS_DIR = os.path.join(self.tmp.name, "snapshots")
        config.MAX_UPLOAD_BYTES = 64
        main.setup_database()
        conn = sqlite3.connect(config.DB_PATH)
        conn.execute(
            "INSERT INTO projects (name, project_path, user_id, consent_granted) VALUES (?, ?, ?, 1)",
            ("P", self.tmp.name, "owner"),
        )
        conn.commit()
        self.pid = conn.execute("SELECT id FROM projects").fetchone()[0]
        conn.close()

    def tearDown(self):
        config.DB_PATH = self.old_db
        config.SNAPSHOTS_DIR = self.old_snaps
        config.MAX_UPLOAD_BYTES = self.old_limit
        self.tmp.cleanup()

    def _upload(self, content: bytes):
        boundary = "----localforge-test"
        head = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="note.txt"\r\n'
            "Content-Type: text/plain\r\n\r\n"
        ).encode("latin-1")
        tail = f"\r\n--{boundary}--\r\n".encode("latin-1")
        body = head + content + tail
        return asgi_request(
            main.app,
            "POST",
            f"/api/input/attach/{self.pid}",
            {
                "host": "localhost:8000",
                "content-type": f"multipart/form-data; boundary={boundary}",
                "content-length": str(len(body)),
            },
            body,
        )

    def test_text_upload_allowed(self):
        status, data = self._upload(b"hello localforge")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "Success")
        with open(os.path.join(self.tmp.name, "note.txt"), "rb") as fh:
            self.assertEqual(fh.read(), b"hello localforge")

    def test_oversized_upload_rejected(self):
        status, _ = self._upload(b"x" * 100)
        self.assertEqual(status, 413)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "note.txt")))

    def test_binary_upload_rejected(self):
        status, _ = self._upload(b"abc\x00def")
        self.assertEqual(status, 400)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "note.txt")))


class ConsentAndHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = config.DB_PATH
        self.old_snaps = config.SNAPSHOTS_DIR
        self.old_history_limit = config.MAX_HISTORY_PER_PROJECT
        config.DB_PATH = os.path.join(self.tmp.name, "test.db")
        config.SNAPSHOTS_DIR = os.path.join(self.tmp.name, "snapshots")
        config.MAX_HISTORY_PER_PROJECT = 3
        main.setup_database()

    def tearDown(self):
        config.DB_PATH = self.old_db
        config.SNAPSHOTS_DIR = self.old_snaps
        config.MAX_HISTORY_PER_PROJECT = self.old_history_limit
        self.tmp.cleanup()

    def test_consent_requires_matching_user_id_when_provided(self):
        conn = sqlite3.connect(config.DB_PATH)
        conn.execute(
            "INSERT INTO projects (name, project_path, user_id, consent_granted) VALUES (?, ?, ?, 0)",
            ("P", os.path.join(self.tmp.name, "p"), "owner-1"),
        )
        conn.commit()
        pid = conn.execute("SELECT id FROM projects").fetchone()[0]
        conn.close()

        body = json.dumps({"user_id": "intruso"}).encode("utf-8")
        status, _ = asgi_request(
            main.app,
            "POST",
            f"/api/project/{pid}/consent",
            {
                "host": "localhost:8000",
                "content-type": "application/json",
                "content-length": str(len(body)),
            },
            body,
        )
        self.assertEqual(status, 403)

        body = json.dumps({"user_id": "owner-1"}).encode("utf-8")
        status, data = asgi_request(
            main.app,
            "POST",
            f"/api/project/{pid}/consent",
            {
                "host": "localhost:8000",
                "content-type": "application/json",
                "content-length": str(len(body)),
            },
            body,
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["consent_granted"])

    def test_history_retention_prunes_old_entries(self):
        for index in range(6):
            main.record_file_history(1, "modified", f"file_{index}.txt")
        conn = sqlite3.connect(config.DB_PATH)
        rows = conn.execute("SELECT path FROM file_history ORDER BY id ASC").fetchall()
        conn.close()
        self.assertEqual(len(rows), 3)
        self.assertEqual([r[0] for r in rows], ["file_3.txt", "file_4.txt", "file_5.txt"])


if __name__ == "__main__":
    unittest.main()
