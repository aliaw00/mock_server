from fastapi import FastAPI, Request, UploadFile, File, Form
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
import asyncio

from engine import mock_engine
from database import init_db, load_latest_config, save_config

app = FastAPI(title="Minimalist Mock Server")
templates = Jinja2Templates(directory="templates")

@app.on_event("startup")
async def startup_event():
    """Initializes the database and loads the last saved config on startup."""
    init_db()
    latest_config = load_latest_config()
    if latest_config:
        mock_engine.load_config_from_bytes(latest_config.encode("utf-8"))

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Renders the management dashboard."""
    routes = mock_engine.active_config.routes if mock_engine.active_config else []
    return templates.TemplateResponse("index.html", {"request": request, "routes": routes})

@app.post("/upload-config")
async def upload_config(config_file: UploadFile = File(...)):
    """Handles the JSON upload and updates the engine."""
    contents = await config_file.read()
    success = mock_engine.load_config_from_bytes(contents)
    
    if success:
        try:
            save_config(contents.decode("utf-8"))
        except Exception as e:
            print(f"Error saving config to DB: {e}")
        return {"message": "Configuration loaded successfully!"}
    return JSONResponse(status_code=400, content={"error": "Invalid JSON or schema mismatch."})

@app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
async def catch_all_mock_router(request: Request, full_path: str):
    """
    The Core Engine Router. 
    It intercepts every request and checks if we have a mock defined for it.
    """
    # Prevent catching our own dashboard and API endpoints
    if full_path in ["", "upload-config", "docs", "openapi.json"]:
        return JSONResponse(status_code=404, content={"error": "Not found"})

    # Extract JSON body if POST request for GraphQL checking
    body_json = None
    if request.method == "POST":
        try:
            body_json = await request.json()
        except Exception:
            pass

    # Check the engine for a match
    match = mock_engine.get_route_match(f"/{full_path}", request.method, body_json)
    
    if match:
        # Simulate network latency if configured
        if match.delay > 0:
            await asyncio.sleep(match.delay)
            
        return JSONResponse(status_code=match.status_code, content=match.response)
    
    # If no mock is defined, return a helpful error
    return JSONResponse(
        status_code=404, 
        content={
            "error": "Mock Route Not Found",
            "requested_path": f"/{full_path}",
            "requested_method": request.method,
            "hint": "Check your uploaded JSON configuration to ensure this route exists."
        }
    )
