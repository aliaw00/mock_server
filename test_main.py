import os
import unittest
from fastapi.testclient import TestClient

from main import app
from engine import mock_engine
import database

class TestMockServerFeatures(unittest.TestCase):
    def setUp(self):
        # Configure isolated database path for tests
        self.original_db_path = database.DB_PATH
        database.DB_PATH = "mock_server_test.db"
        if os.path.exists(database.DB_PATH):
            os.remove(database.DB_PATH)
        database.init_db()

        # Setup mock configurations
        self.config_data = {
            "routes": [
                {
                    "path": "/graphql",
                    "method": "POST",
                    "graphql_query": "query GetUser { user { id name } }",
                    "response": {"data": {"user": {"id": "1", "name": "Alice"}}}
                },
                {
                    "path": "/graphql",
                    "method": "POST",
                    "graphql_query": "mutation UpdateUser($id: ID!, $name: String!) { updateUser(id: $id, name: $name) { success } }",
                    "response": {"data": {"updateUser": {"success": True}}}
                },
                {
                    "path": "/graphql",
                    "method": "POST",
                    "response": {"error": "Fallback GraphQL Handler"}
                },
                {
                    "path": "/api/users",
                    "method": "GET",
                    "response": [{"id": 1, "name": "Alice"}]
                },
                {
                    "path": "/users/{id}",
                    "method": "GET",
                    "response": {"user_id": "matched_dynamic_user"}
                },
                {
                    "path": "/users/{id}/posts/{post_id}",
                    "method": "GET",
                    "response": {"post_id": "matched_dynamic_post"}
                }
            ]
        }
        import json
        config_bytes = json.dumps(self.config_data).encode("utf-8")
        mock_engine.load_config_from_bytes(config_bytes)
        self.client = TestClient(app)

    def tearDown(self):
        # Cleanup test database
        if os.path.exists(database.DB_PATH):
            os.remove(database.DB_PATH)
        database.DB_PATH = self.original_db_path

    def test_graphql_query_matching(self):
        payload = {"query": "query GetUser { user { id name } }"}
        response = self.client.post("/graphql", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"data": {"user": {"id": "1", "name": "Alice"}}})

        # Test query formatting normalization
        payload_diff_format = {"query": """
            query GetUser {
                user {
                    id
                    name
                }
            }
        """}
        response = self.client.post("/graphql", json=payload_diff_format)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"data": {"user": {"id": "1", "name": "Alice"}}})

    def test_graphql_mutation_matching(self):
        payload = {
            "query": "mutation UpdateUser($id: ID!, $name: String!) { updateUser(id: $id, name: $name) { success } }",
            "variables": {"id": "1", "name": "Bob"}
        }
        response = self.client.post("/graphql", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"data": {"updateUser": {"success": True}}})

    def test_graphql_fallback(self):
        payload = {"query": "query GetOtherThing { other }"}
        response = self.client.post("/graphql", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"error": "Fallback GraphQL Handler"})

    def test_rest_endpoints_continue_working(self):
        response = self.client.get("/api/users")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{"id": 1, "name": "Alice"}])

    def test_dynamic_path_parameter_matching(self):
        # Match single dynamic parameter
        response = self.client.get("/users/123")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"user_id": "matched_dynamic_user"})

        response2 = self.client.get("/users/alice")
        self.assertEqual(response2.status_code, 200)
        self.assertEqual(response2.json(), {"user_id": "matched_dynamic_user"})

        # Match multiple dynamic parameters
        response3 = self.client.get("/users/123/posts/456")
        self.assertEqual(response3.status_code, 200)
        self.assertEqual(response3.json(), {"post_id": "matched_dynamic_post"})

        # Non-matching paths
        response4 = self.client.get("/users/123/posts/456/extra")
        self.assertEqual(response4.status_code, 404)

        response5 = self.client.get("/users")
        self.assertEqual(response5.status_code, 404)

    def test_database_persistence_and_restore(self):
        config_str = '{"routes": [{"path": "/db-restore-test", "method": "GET", "response": "ok"}]}'
        database.save_config(config_str)
        
        loaded = database.load_latest_config()
        self.assertEqual(loaded, config_str)
        
        # Reset the engine state
        mock_engine.active_config = None
        mock_engine.static_routes = {}
        mock_engine.dynamic_routes = {}
        
        # Instantiate test client (triggers FastAPI startup events)
        with TestClient(app):
            match = mock_engine.get_route_match("/db-restore-test", "GET")
            self.assertIsNotNone(match)
            self.assertEqual(match.response, "ok")

if __name__ == "__main__":
    unittest.main()
