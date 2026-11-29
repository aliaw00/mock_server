"""Performance and concurrency tests for the Mock API server."""

import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from fastapi.testclient import TestClient

from engine import MockEngine
from main import app, mock_engine


class TestConcurrentRequests:
    def setup_method(self):
        self.client = TestClient(app)
        payload = {
            "routes": [
                {"path": "/api/users", "method": "GET", "response": {"ok": True}},
                {
                    "path": "/api/users/{id}",
                    "method": "GET",
                    "response": {"dynamic": True},
                    "delay": 0.01,
                },
                {
                    "path": "/graphql",
                    "method": "POST",
                    "graphql_query": "query GetProduct { product { id name price } }",
                    "response": {"data": {"product": {"id": "1"}}},
                },
                {
                    "path": "/api/health",
                    "method": "GET",
                    "response": {"status": "ok"},
                },
            ]
        }
        mock_engine.load_config_from_bytes(json.dumps(payload).encode())

    def test_concurrent_static_route_requests(self):
        n = 100
        with ThreadPoolExecutor(max_workers=20) as executor:
            futures = [executor.submit(self.client.get, "/api/users") for _ in range(n)]
            results = [f.result() for f in as_completed(futures)]
        assert len(results) == n
        assert all(r.status_code == 200 for r in results)
        assert all(r.json() == {"ok": True} for r in results)

    def test_concurrent_dynamic_route_requests(self):
        n = 100
        with ThreadPoolExecutor(max_workers=20) as executor:
            futures = [
                executor.submit(self.client.get, f"/api/users/{i}") for i in range(n)
            ]
            results = [f.result() for f in as_completed(futures)]
        assert len(results) == n
        assert all(r.status_code == 200 for r in results)
        assert all(r.json() == {"dynamic": True} for r in results)

    def test_concurrent_graphql_requests(self):
        body = {"query": "query GetProduct { product { id name price } }"}
        n = 50
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [
                executor.submit(self.client.post, "/graphql", json=body) for _ in range(n)
            ]
            results = [f.result() for f in as_completed(futures)]
        assert len(results) == n
        assert all(r.status_code == 200 for r in results)
        assert all(r.json() == {"data": {"product": {"id": "1"}}} for r in results)

    def test_concurrent_mixed_methods(self):
        n = 60
        with ThreadPoolExecutor(max_workers=15) as executor:
            futures = []
            for i in range(n):
                if i % 2 == 0:
                    futures.append(executor.submit(self.client.get, "/api/health"))
                else:
                    futures.append(
                        executor.submit(
                            self.client.post,
                            "/graphql",
                            json={"query": "query GetProduct { product { id name price } }"},
                        )
                    )
            results = [f.result() for f in as_completed(futures)]
        assert len(results) == n
        assert all(r.status_code == 200 for r in results)

    def test_concurrent_404_handling(self):
        n = 50
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [
                executor.submit(self.client.get, f"/api/missing/{i}") for i in range(n)
            ]
            results = [f.result() for f in as_completed(futures)]
        assert len(results) == n
        assert all(r.status_code == 404 for r in results)


class TestLatencyAndThroughput:
    def setup_method(self):
        self.client = TestClient(app)
        payload = {
            "routes": [
                {"path": "/api/fast", "method": "GET", "response": {"fast": True}},
                {
                    "path": "/api/slow",
                    "method": "GET",
                    "response": {"slow": True},
                    "delay": 0.05,
                },
            ]
        }
        mock_engine.load_config_from_bytes(json.dumps(payload).encode())

    def measure_latency(self, n: int = 100) -> list[float]:
        latencies = []
        for _ in range(n):
            start = time.perf_counter()
            self.client.get("/api/fast")
            elapsed = (time.perf_counter() - start) * 1000
            latencies.append(elapsed)
        return latencies

    def test_fast_endpoint_latency(self):
        latencies = self.measure_latency(100)
        avg = statistics.mean(latencies)
        p99 = sorted(latencies)[int(0.99 * len(latencies))]
        assert avg < 10.0, f"Average latency too high: {avg:.2f}ms"
        assert p99 < 50.0, f"P99 latency too high: {p99:.2f}ms"

    def test_delayed_endpoint_respects_delay(self):
        start = time.perf_counter()
        response = self.client.get("/api/slow")
        elapsed = (time.perf_counter() - start) * 1000
        assert response.status_code == 200
        assert response.json() == {"slow": True}
        assert elapsed >= 50.0, f"Delay not respected: {elapsed:.2f}ms"

    def test_throughput(self):
        n = 200
        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=20) as executor:
            futures = [executor.submit(self.client.get, "/api/fast") for _ in range(n)]
            [f.result() for f in as_completed(futures)]
        elapsed = time.perf_counter() - start
        rps = n / elapsed
        assert rps > 100, f"Throughput too low: {rps:.1f} req/s"


class TestDeterministicBehavior:
    def setup_method(self):
        self.client = TestClient(app)
        payload = {
            "routes": [
                {"path": "/api/deterministic", "method": "GET", "response": {"value": 42}},
            ]
        }
        mock_engine.load_config_from_bytes(json.dumps(payload).encode())

    def test_deterministic_response_under_load(self):
        n = 50
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [
                executor.submit(self.client.get, "/api/deterministic") for _ in range(n)
            ]
            results = [f.result() for f in as_completed(futures)]
        assert all(r.status_code == 200 for r in results)
        assert all(r.json() == {"value": 42} for r in results)