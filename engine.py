import json
from models import MockConfig, RouteDefinition
from typing import Optional

class MockEngine:
    def __init__(self):
        self.active_config: Optional[MockConfig] = None
        self.route_map = {}

    def load_config_from_bytes(self, file_bytes: bytes) -> bool:
        """Parses JSON bytes and maps them for quick retrieval."""
        try:
            data = json.loads(file_bytes)
            # Pydantic validates the structure automatically
            self.active_config = MockConfig(**data)
            self._build_route_map()
            return True
        except Exception as e:
            print(f"Error parsing config: {e}")
            return False

    def _build_route_map(self):
        """Creates a fast lookup dictionary: {(path, method): RouteDefinition}"""
        self.route_map = {}
        if self.active_config:
            for route in self.active_config.routes:
                # Normalize path (ensure leading slash) and method (uppercase)
                path = route.path if route.path.startswith("/") else f"/{route.path}"
                key = (path, route.method.upper())
                self.route_map[key] = route

    def get_route_match(self, path: str, method: str) -> Optional[RouteDefinition]:
        """Finds the matching mock response for an incoming request."""
        path = path if path.startswith("/") else f"/{path}"
        return self.route_map.get((path, method.upper()))

# Singleton instance to hold our state
mock_engine = MockEngine()
