from pydantic import BaseModel, Field
from typing import Any, List, Dict, Optional

class RouteDefinition(BaseModel):
    path: str = Field(..., description="The endpoint path, e.g., /api/users")
    method: str = Field(..., description="HTTP Method: GET, POST, PUT, DELETE")
    status_code: int = Field(default=200, description="HTTP response status code")
    response: Any = Field(default={}, description="The JSON payload to return")
    delay: float = Field(default=0.0, description="Simulated network delay in seconds")
    graphql_query: Optional[str] = Field(default=None, description="Optional GraphQL query to match against incoming POST request body")

class MockConfig(BaseModel):
    routes: List[RouteDefinition]
