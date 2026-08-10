from __future__ import annotations

import argparse
import asyncio
import json
import time
from typing import Optional

import uvicorn
from fastapi import FastAPI, File, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.templating import Jinja2Templates

from database import init_db, load_latest_config, save_config
from engine import mock_engine
from logger import logger

app = FastAPI(title="Minimalist Mock Server")
templates = Jinja2Templates(directory="templates")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_event() -> None:
    logger.log_server_event("startup")
    try:
        init_db()
        latest_config = load_latest_config()
        if latest_config:
            success = mock_engine.load_config_from_bytes(latest_config.encode("utf-8"))
            if success:
                route_count = len(mock_engine.active_config.routes) if mock_engine.active_config else 0
                logger.info("Configuration restored", {"routes_count": route_count, "event": "config_loaded"})
            else:
                logger.error("Failed to restore saved configuration", {"event": "config_load_failed"})
        else:
            logger.info("No saved configuration found")
        logger.info("Server startup complete", {"status": "ready"})
    except Exception as exc:
        logger.error("Error during server startup", {"error": str(exc)}, exc_info=True)
        raise


@app.on_event("shutdown")
async def shutdown_event() -> None:
    logger.log_server_event("shutdown")


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    start_time = time.perf_counter()
    request_id = logger.log_request(request)
    try:
        routes = mock_engine.active_config.routes if mock_engine.active_config else []
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.log_response(request_id, 200, duration_ms=duration_ms)
        return templates.TemplateResponse("index.html", {"request": request, "routes": routes, "silent": logger.silent})
    except Exception as exc:
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.log_response(request_id, 500, {"error": str(exc)}, duration_ms=duration_ms)
        logger.error("Error rendering dashboard", {"request_id": request_id, "error": str(exc)}, exc_info=True)
        raise


@app.get("/api/logs")
async def get_logs(limit: int = 500, after_id: Optional[int] = None):
    limit = max(1, min(limit, logger.DASHBOARD_LOG_SIZE))
    logs = logger.get_dashboard_logs(limit=limit, after_id=after_id)
    return {"logs": logs, "silent": logger.silent, "count": len(logs)}


@app.get("/api/logs/export")
async def export_logs():
    logs = logger.export_dashboard_logs()
    lines = []
    for item in logs:
        line = f"{item['timestamp']} | {item['level']:<8} | {item['logger']} | {item['message']}"
        if item.get("exception"):
            line += f"\n{item['exception']}"
        lines.append(line)

    payload = "\n".join(lines) + ("\n" if lines else "")
    return Response(
        content=payload,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="mock_server_logs.txt"'},
    )


@app.post("/api/logs/clear")
async def clear_logs():
    logger.clear_dashboard_logs()
    return {"message": "Dashboard logs cleared", "count": 0}


@app.get("/api/status")
async def get_status():
    routes = mock_engine.active_config.routes if mock_engine.active_config else []
    return {"status": "ready", "silent": logger.silent, "routes": len(routes)}


@app.post("/upload-config")
async def upload_config(config_file: UploadFile = File(...)):
    start_time = time.perf_counter()
    config_name = config_file.filename or "unknown"

    class MockRequest:
        method = "POST"
        url = type("URL", (), {"path": "/upload-config"})()
        client = None
        headers = {}
        query_params = {}

    request_id = logger.log_request(MockRequest())

    try:
        contents = await config_file.read()
        logger.info("Configuration upload received", {
            "request_id": request_id,
            "config_name": config_name,
            "content_length": len(contents),
        })

        if not mock_engine.load_config_from_bytes(contents):
            duration_ms = (time.perf_counter() - start_time) * 1000
            logger.log_config_event("upload", config_name=config_name, error="Invalid JSON or schema mismatch")
            logger.log_response(request_id, 400, {"error": "Invalid JSON or schema mismatch."}, duration_ms=duration_ms)
            return JSONResponse(status_code=400, content={"error": "Invalid JSON or schema mismatch."})

        try:
            save_config(contents.decode("utf-8"))
            route_count = len(mock_engine.active_config.routes) if mock_engine.active_config else 0
            logger.log_config_event("upload", config_name=config_name, routes_count=route_count)
            duration_ms = (time.perf_counter() - start_time) * 1000
            logger.log_response(request_id, 200, {"message": "Configuration loaded successfully!"}, duration_ms=duration_ms)
            return {"message": "Configuration loaded successfully!"}
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_time) * 1000
            logger.log_config_event("upload", config_name=config_name, error=str(exc))
            logger.log_response(request_id, 500, {"error": "Failed to save config to database"}, duration_ms=duration_ms)
            logger.error("Error saving config to DB", {"request_id": request_id, "error": str(exc)}, exc_info=True)
            return JSONResponse(status_code=500, content={"error": "Failed to save configuration"})
    except Exception as exc:
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.log_response(request_id, 500, {"error": str(exc)}, duration_ms=duration_ms)
        logger.error("Error processing config upload", {"request_id": request_id, "error": str(exc)}, exc_info=True)
        return JSONResponse(status_code=500, content={"error": "Internal server error"})


@app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
async def catch_all_mock_router(request: Request, full_path: str):
    start_time = time.perf_counter()
    request_id = logger.log_request(request)

    if full_path in {"", "upload-config", "docs", "openapi.json", "redoc", "api/logs", "api/logs/export", "api/logs/clear", "api/status"}:
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.log_response(request_id, 404, {"error": "Not found"}, duration_ms=duration_ms)
        return JSONResponse(status_code=404, content={"error": "Not found"})

    body_json = None
    if request.method == "POST":
        try:
            await request.body()
            body_json = await request.json()
        except Exception:
            body_json = None

    match = mock_engine.get_route_match(f"/{full_path}", request.method, body_json)

    if match:
        logger.log_engine_event("route_match", {
            "request_id": request_id,
            "path": f"/{full_path}",
            "method": request.method,
            "status_code": match.status_code,
        })
        if match.delay > 0:
            await asyncio.sleep(match.delay)
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.log_response(request_id, match.status_code, match.response, duration_ms=duration_ms)
        return JSONResponse(status_code=match.status_code, content=match.response)

    error_response = {
        "error": "Mock Route Not Found",
        "requested_path": f"/{full_path}",
        "requested_method": request.method,
        "hint": "Check your uploaded JSON configuration to ensure this route exists.",
    }
    duration_ms = (time.perf_counter() - start_time) * 1000
    logger.log_engine_event("route_miss", {
        "request_id": request_id,
        "path": f"/{full_path}",
        "method": request.method,
    })
    logger.log_response(request_id, 404, error_response, duration_ms=duration_ms)
    return JSONResponse(status_code=404, content=error_response)


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the local mock API server")
    parser.add_argument("-s", "--silent", action="store_true", help="Disable all application logging")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    parser.add_argument("--reload", action="store_true", help="Enable Uvicorn reload")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> None:
    args = parse_args(argv)
    logger.set_silent(args.silent)
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        reload=args.reload,
        access_log=not args.silent,
        log_level="critical" if args.silent else "info",
    )


if __name__ == "__main__":
    main()
