import json
import re
from models import MockConfig, RouteDefinition
from typing import Optional, Dict, List

from logger import logger

def normalize_graphql_query(query: str) -> str:
    """Removes comments and normalizes whitespaces/special characters in a GraphQL query to allow matching."""
    # Remove # comments
    query = re.sub(r'#.*', '', query)
    # Collapse whitespaces
    query = re.sub(r'\s+', ' ', query).strip()
    # Remove spaces around braces, colons, parentheses, and commas
    query = re.sub(r'\s*([{}():,])\s*', r'\1', query)
    return query

def compile_path_pattern(path_pattern: str) -> Optional[re.Pattern]:
    """Converts a path pattern like /users/{id} to a compiled regex pattern."""
    path = path_pattern if path_pattern.startswith("/") else f"/{path_pattern}"
    
    # Match path parameters: {var_name}
    param_pattern = re.compile(r'\{[a-zA-Z_][a-zA-Z0-9_]*\}')
    if not param_pattern.search(path):
        return None
        
    parts = param_pattern.split(path)
    placeholders = param_pattern.findall(path)
    escaped_parts = [re.escape(part) for part in parts]
    
    regex_str = "^"
    for i in range(len(placeholders)):
        regex_str += escaped_parts[i] + r"([^/]+)"
    regex_str += escaped_parts[-1] + "$"
    return re.compile(regex_str)

class MockEngine:
    def __init__(self):
        self.active_config: Optional[MockConfig] = None
        self.static_routes: Dict[tuple, List[RouteDefinition]] = {}
        # Maps HTTP method -> List[(compiled_regex, RouteDefinition)]
        self.dynamic_routes: Dict[str, List[tuple]] = {}

    def load_config_from_bytes(self, file_bytes: bytes) -> bool:
        """Parses JSON bytes and maps them for quick retrieval."""
        try:
            logger.info("Loading configuration from bytes", {"content_length": len(file_bytes)})
            data = json.loads(file_bytes)
            # Pydantic validates the structure automatically
            self.active_config = MockConfig(**data)
            self._build_route_map()
            
            route_count = len(self.active_config.routes)
            logger.info("Configuration loaded successfully", {
                "routes_count": route_count,
                "static_routes": len(self.static_routes),
                "dynamic_routes": len(self.dynamic_routes)
            })
            return True
        except Exception as e:
            logger.error("Error parsing configuration", {"error": str(e)}, exc_info=True)
            return False

    def _build_route_map(self):
        """Creates lookup maps for static and dynamic paths."""
        self.static_routes = {}
        self.dynamic_routes = {}
        if self.active_config:
            for route in self.active_config.routes:
                # Normalize path (ensure leading slash) and method (uppercase)
                path = route.path if route.path.startswith("/") else f"/{route.path}"
                method = route.method.upper()
                
                regex_pattern = compile_path_pattern(path)
                if regex_pattern:
                    if method not in self.dynamic_routes:
                        self.dynamic_routes[method] = []
                    self.dynamic_routes[method].append((regex_pattern, route))
                else:
                    key = (path, method)
                    if key not in self.static_routes:
                        self.static_routes[key] = []
                    self.static_routes[key].append(route)
            
            # Sort static routes so specific matchers (like graphql_query) are evaluated first
            for key in self.static_routes:
                self.static_routes[key].sort(key=lambda r: (r.graphql_query is None))
                
            # Sort dynamic routes similarly
            for method in self.dynamic_routes:
                self.dynamic_routes[method].sort(key=lambda item: (item[1].graphql_query is None))

    def get_route_match(self, path: str, method: str, body: Optional[dict] = None) -> Optional[RouteDefinition]:
        """Finds the matching mock response for an incoming request."""
        original_path = path
        path = path if path.startswith("/") else f"/{path}"
        method = method.upper()
        
        logger.debug("Looking for route match", {
            "path": original_path,
            "method": method,
            "body_present": body is not None
        })
        
        # 1. Try static routes first
        routes = self.static_routes.get((path, method), [])
        matched_route = self._find_matching_route_from_list(routes, body)
        if matched_route:
            logger.debug("Found static route match", {
                "path": path,
                "method": method,
                "status_code": matched_route.status_code
            })
            return matched_route
            
        # 2. Try dynamic/regex routes if static didn't match
        dynamic_list = self.dynamic_routes.get(method, [])
        for regex_pattern, route in dynamic_list:
            if regex_pattern.match(path):
                if self._check_route_criteria(route, body):
                    logger.debug("Found dynamic route match", {
                        "path": path,
                        "method": method,
                        "pattern": regex_pattern.pattern,
                        "status_code": route.status_code
                    })
                    return route
        
        logger.debug("No route match found", {
            "path": path,
            "method": method
        })
        return None

    def _find_matching_route_from_list(self, routes: List[RouteDefinition], body: Optional[dict]) -> Optional[RouteDefinition]:
        for route in routes:
            if self._check_route_criteria(route, body):
                return route
        return None

    def _check_route_criteria(self, route: RouteDefinition, body: Optional[dict]) -> bool:
        if route.graphql_query:
            if not body or not isinstance(body, dict) or "query" not in body:
                return False
            incoming_query = body.get("query")
            if not isinstance(incoming_query, str):
                return False
            return normalize_graphql_query(incoming_query) == normalize_graphql_query(route.graphql_query)
        return True

# Singleton instance to hold our state
mock_engine = MockEngine()
