from fastapi import FastAPI, Request, UploadFile, File, Form
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import time

from engine import mock_engine
from database import init_db, load_latest_config, save_config
from logger import logger, get_logger

app = FastAPI(title="Minimalist Mock Server")
templates = Jinja2Templates(directory="templates")

# Add CORS middleware for better API usability
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logger.info("FastAPI application created", {"title": "Minimalist Mock Server"})


@app.on_event("startup")
async def startup_event():
    """Initializes the database and loads the last saved config on startup."""
    logger.info("Server starting up", {"event": "startup"})
    
    try:
        init_db()
        logger.info("Database initialized successfully")
        
        latest_config = load_latest_config()
        if latest_config:
            success = mock_engine.load_config_from_bytes(latest_config.encode("utf-8"))
            if success:
                route_count = len(mock_engine.active_config.routes) if mock_engine.active_config else 0
                logger.info("Configuration loaded from database", {
                    "routes_count": route_count,
                    "event": "config_loaded"
                })
            else:
                logger.error("Failed to load configuration from database", {"event": "config_load_failed"})
        else:
            logger.info("No saved configuration found in database")
            
        logger.info("Server startup complete", {"status": "ready"})
    except Exception as e:
        logger.error("Error during server startup", {"error": str(e)}, exc_info=True)
        raise


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on server shutdown."""
    logger.info("Server shutting down", {"event": "shutdown"})


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Renders the management dashboard."""
    start_time = time.time()
    request_id = logger.log_request(request)
    
    try:
        routes = mock_engine.active_config.routes if mock_engine.active_config else []
        duration_ms = (time.time() - start_time) * 1000
        logger.log_response(request_id, 200, duration_ms=duration_ms)
        return templates.TemplateResponse("index.html", {"request": request, "routes": routes})
    except Exception as e:
        duration_ms = (time.time() - start_time) * 1000
        logger.log_response(request_id, 500, {"error": str(e)}, duration_ms=duration_ms)
        logger.error("Error rendering dashboard", {"request_id": request_id, "error": str(e)}, exc_info=True)
        raise


@app.post("/upload-config")
async def upload_config(config_file: UploadFile = File(...)):
    """Handles the JSON upload and updates the engine."""
    start_time = time.time()
    
    # Create a mock request for logging
    class MockRequest:
        def __init__(self, method, path):
            self.method = method
            self.url = type('obj', (object,), {'path': path})()
            self.client = None
            self.headers = {}
            self.query_params = {}
    
    request_id = logger.log_request(MockRequest("POST", "/upload-config"))
    
    try:
        contents = await config_file.read()
        config_name = config_file.filename or "unknown"
        
        logger.info("Configuration upload received", {
            "request_id": request_id,
            "config_name": config_name,
            "content_length": len(contents)
        })
        
        success = mock_engine.load_config_from_bytes(contents)
        
        if success:
            try:
                save_config(contents.decode("utf-8"))
                route_count = len(mock_engine.active_config.routes) if mock_engine.active_config else 0
                
                duration_ms = (time.time() - start_time) * 1000
                logger.log_config_event("upload", config_name=config_name, routes_count=route_count)
                logger.log_response(request_id, 200, {"message": "Configuration loaded successfully!"}, duration_ms=duration_ms)
                
                return {"message": "Configuration loaded successfully!"}
            except Exception as e:
                duration_ms = (time.time() - start_time) * 1000
                logger.log_config_event("upload", config_name=config_name, error=str(e))
                logger.log_response(request_id, 500, {"error": "Failed to save config to database"}, duration_ms=duration_ms)
                logger.error("Error saving config to DB", {"request_id": request_id, "error": str(e)}, exc_info=True)
                return JSONResponse(status_code=500, content={"error": "Failed to save configuration"})
        else:
            duration_ms = (time.time() - start_time) * 1000
            logger.log_config_event("upload", config_name=config_name, error="Invalid JSON or schema mismatch")
            logger.log_response(request_id, 400, {"error": "Invalid JSON or schema mismatch."}, duration_ms=duration_ms)
            logger.warning("Invalid configuration uploaded", {"request_id": request_id, "config_name": config_name})
            return JSONResponse(status_code=400, content={"error": "Invalid JSON or schema mismatch."})
    except Exception as e:
        duration_ms = (time.time() - start_time) * 1000
        logger.log_response(request_id, 500, {"error": str(e)}, duration_ms=duration_ms)
        logger.error("Error processing config upload", {"request_id": request_id, "error": str(e)}, exc_info=True)
        return JSONResponse(status_code=500, content={"error": "Internal server error"})


@app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
async def catch_all_mock_router(request: Request, full_path: str):
    """
    The Core Engine Router. 
    It intercepts every request and checks if we have a mock defined for it.
    """
    start_time = time.time()
    request_id = logger.log_request(request)
    
    # Prevent catching our own dashboard and API endpoints
    if full_path in ["", "upload-config", "docs", "openapi.json"]:
        duration_ms = (time.time() - start_time) * 1000
        logger.log_response(request_id, 404, {"error": "Not found"}, duration_ms=duration_ms)
        logger.warning("Request to internal endpoint", {
            "request_id": request_id,
            "path": full_path,
            "method": request.method
        })
        return JSONResponse(status_code=404, content={"error": "Not found"})

    # Extract JSON body if POST request for GraphQL checking
    body_json = None
    body_bytes = None
    if request.method == "POST":
        try:
            body_bytes = await request.body()
            body_json = await request.json()
        except Exception:
            pass

    # Check the engine for a match
    match = mock_engine.get_route_match(f"/{full_path}", request.method, body_json)
    
    if match:
        # Log route match
        logger.log_engine_event("route_match", {
            "request_id": request_id,
            "path": f"/{full_path}",
            "method": request.method,
            "status_code": match.status_code
        })
        
        # Simulate network latency if configured
        if match.delay > 0:
            await asyncio.sleep(match.delay)
            
        duration_ms = (time.time() - start_time) * 1000
        logger.log_response(request_id, match.status_code, match.response, duration_ms=duration_ms)
        
        return JSONResponse(status_code=match.status_code, content=match.response)
    
    # If no mock is defined, return a helpful error
    duration_ms = (time.time() - start_time) * 1000
    error_response = {
        "error": "Mock Route Not Found",
        "requested_path": f"/{full_path}",
        "requested_method": request.method,
        "hint": "Check your uploaded JSON configuration to ensure this route exists."
    }
    
    logger.log_engine_event("route_miss", {
        "request_id": request_id,
        "path": f"/{full_path}",
        "method": request.method
    })
    logger.log_response(request_id, 404, error_response, duration_ms=duration_ms)
    logger.warning("No mock route found", {
        "request_id": request_id,
        "path": f"/{full_path}",
        "method": request.method
    })
    
    return JSONResponse(status_code=404, content=error_response)
