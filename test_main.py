import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import database
from engine import MockEngine, compile_path_pattern, normalize_graphql_query, mock_engine
from logger import MockServerLogger
from main import app, logger, parse_args


class TestEngine(unittest.TestCase):
    def test_graphql_normalization(self):
        self.assertEqual(
            normalize_graphql_query("query X { user { id name } }"),
            "query X{user{id name}}",
        )

    def test_dynamic_pattern(self):
        pattern = compile_path_pattern("/users/{id}")
        self.assertIsNotNone(pattern)
        self.assertIsNotNone(pattern.match("/users/123"))
        self.assertIsNone(pattern.match("/users/123/posts"))

    def test_engine_load_and_match(self):
        engine = MockEngine()
        payload = json.dumps({
            "routes": [
                {"path": "/items", "method": "GET", "response": {"ok": True}},
                {"path": "/items/{id}", "method": "GET", "response": {"dynamic": True}},
            ]
        }).encode()
        self.assertTrue(engine.load_config_from_bytes(payload))
        self.assertEqual(engine.get_route_match("/items", "GET").response, {"ok": True})
        self.assertEqual(engine.get_route_match("/items/42", "GET").response, {"dynamic": True})
        self.assertIsNone(engine.get_route_match("/missing", "GET"))

    def test_invalid_config(self):
        engine = MockEngine()
        self.assertFalse(engine.load_config_from_bytes(b'{"bad": true}'))


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.original_db = database.DB_PATH
        self.temp_dir = tempfile.TemporaryDirectory()
        database.DB_PATH = os.path.join(self.temp_dir.name, "test.db")
        database.init_db()

    def tearDown(self):
        database.DB_PATH = self.original_db
        self.temp_dir.cleanup()

    def test_save_and_load_latest(self):
        content = '{"routes": [{"path": "/hello", "method": "GET", "response": "ok"}]}'
        database.save_config(content)
        self.assertEqual(database.load_latest_config(), content)


class TestLogger(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_cwd = os.getcwd()
        os.chdir(self.temp_dir.name)

    def tearDown(self):
        os.chdir(self.original_cwd)
        self.temp_dir.cleanup()

    def test_dashboard_stream_and_clear(self):
        log = MockServerLogger()
        log.info("hello", {"x": 1})
        records = log.get_dashboard_logs()
        self.assertTrue(records)
        self.assertEqual(records[-1]["level"], "INFO")
        self.assertIn("hello", records[-1]["message"])
        log.clear_dashboard_logs()
        self.assertEqual(log.get_dashboard_logs(), [])

    def test_silent_mode(self):
        log = MockServerLogger()
        log.set_silent(True)
        log.info("hidden")
        self.assertEqual(log.get_dashboard_logs(), [])
        self.assertTrue(log.silent)
        log.set_silent(False)
        log.info("visible")
        self.assertEqual(log.get_dashboard_logs()[-1]["message"], "visible")

    def test_response_level_mapping(self):
        log = MockServerLogger()
        log.clear_dashboard_logs()
        log.log_response("req-1", 200)
        log.log_response("req-2", 404)
        log.log_response("req-3", 500)
        levels = [record["level"] for record in log.get_dashboard_logs()]
        self.assertEqual(levels[-3:], ["INFO", "WARNING", "ERROR"])


class TestCLI(unittest.TestCase):
    def test_silent_flag(self):
        args = parse_args(["-s"])
        self.assertTrue(args.silent)

    def test_long_silent_flag(self):
        args = parse_args(["--silent", "--port", "9000"])
        self.assertTrue(args.silent)
        self.assertEqual(args.port, 9000)


class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_db = database.DB_PATH
        cls.temp_dir = tempfile.TemporaryDirectory()
        database.DB_PATH = os.path.join(cls.temp_dir.name, "api.db")

    @classmethod
    def tearDownClass(cls):
        database.DB_PATH = cls.original_db
        cls.temp_dir.cleanup()

    def setUp(self):
        logger.set_silent(False)
        logger.clear_dashboard_logs()
        mock_engine.active_config = None
        mock_engine.static_routes = {}
        mock_engine.dynamic_routes = {}
        database.init_db()
        self.client = TestClient(app)
        self.config = {
            "routes": [
                {"path": "/api/users", "method": "GET", "response": [{"id": 1}]},
                {"path": "/users/{id}", "method": "GET", "response": {"matched": True}},
                {"path": "/graphql", "method": "POST", "graphql_query": "query GetUser { user { id } }", "response": {"data": {"user": {"id": "1"}}}},
            ]
        }
        mock_engine.load_config_from_bytes(json.dumps(self.config).encode())

    def test_dashboard_contains_new_tabs(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Active Endpoints", response.text)
        self.assertIn("Logging", response.text)
        self.assertIn("Live request log", response.text)

    def test_rest_endpoint_and_log_stream(self):
        response = self.client.get("/api/users")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{"id": 1}])

        logs = self.client.get("/api/logs").json()["logs"]
        self.assertTrue(any("Incoming request: GET /api/users" in item["message"] for item in logs))
        self.assertTrue(any("Response: 200" in item["message"] for item in logs))

    def test_dynamic_route(self):
        response = self.client.get("/users/123")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"matched": True})

    def test_graphql_route(self):
        response = self.client.post("/graphql", json={"query": "query GetUser { user { id } }"})
        self.assertEqual(response.status_code, 200)

    def test_missing_route(self):
        response = self.client.get("/missing")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"], "Mock Route Not Found")

    def test_upload_config(self):
        payload = {"routes": [{"path": "/uploaded", "method": "GET", "response": {"ok": True}}]}
        response = self.client.post(
            "/upload-config",
            files={"config_file": ("config.json", json.dumps(payload).encode(), "application/json")},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(database.load_latest_config(), json.dumps(payload))

    def test_invalid_upload(self):
        response = self.client.post(
            "/upload-config",
            files={"config_file": ("bad.json", b'{"invalid": true}', "application/json")},
        )
        self.assertEqual(response.status_code, 400)

    def test_incremental_log_fetch(self):
        first = self.client.get("/api/users").status_code
        self.assertEqual(first, 200)
        all_logs = self.client.get("/api/logs?limit=500").json()["logs"]
        latest = all_logs[-1]["id"]
        self.client.get("/users/123")
        new_logs = self.client.get(f"/api/logs?after_id={latest}").json()["logs"]
        self.assertTrue(new_logs)
        self.assertTrue(all(item["id"] > latest for item in new_logs))

    def test_clear_logs(self):
        self.client.get("/api/users")
        self.assertTrue(self.client.get("/api/logs").json()["logs"])
        response = self.client.post("/api/logs/clear")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/logs").json()["logs"], [])

    def test_export_logs(self):
        self.client.get("/api/users")
        response = self.client.get("/api/logs/export")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment; filename=\"mock_server_logs.txt\"", response.headers.get("content-disposition", ""))
        self.assertIn("Incoming request", response.text)

    def test_silent_mode_api(self):
        logger.set_silent(True)
        try:
            response = self.client.get("/api/users")
            self.assertEqual(response.status_code, 200)
            logs = self.client.get("/api/logs").json()
            self.assertTrue(logs["silent"])
            self.assertEqual(logs["logs"], [])
        finally:
            logger.set_silent(False)


    def test_config_template_catalog_has_100_plus_entries(self):
        response = self.client.get("/api/configs")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertGreaterEqual(data["count"], 100)
        self.assertTrue(all(item["path"].startswith("configs/") for item in data["configs"]))

    def test_config_template_deploy(self):
        response = self.client.get("/api/configs")
        first = response.json()["configs"][0]
        deploy = self.client.post(f"/api/configs/{first['filename']}/deploy")
        self.assertEqual(deploy.status_code, 200)
        self.assertGreater(deploy.json()["routes"], 0)

    def test_config_library_download(self):
        response = self.client.get("/api/configs/download")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("content-type"), "application/zip")
        self.assertTrue(len(response.content) > 1000)

    def test_config_template_path_is_rejected_when_invalid(self):
        response = self.client.post("/api/configs/../main.py/deploy")
        self.assertEqual(response.status_code, 404)

if __name__ == "__main__":
    unittest.main(verbosity=2)