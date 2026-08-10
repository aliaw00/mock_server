"""Local structured logger with an in-memory dashboard log stream."""

from __future__ import annotations

import json
import logging
import logging.handlers
import os
import threading
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


class DashboardLogHandler(logging.Handler):
    """Keep recent structured log records in memory for the local dashboard."""

    def __init__(self, max_entries: int = 1000) -> None:
        super().__init__()
        self.max_entries = max_entries
        self._records: deque[dict[str, Any]] = deque(maxlen=max_entries)
        self._lock = threading.Lock()
        self._next_id = 1

    def emit(self, record: logging.LogRecord) -> None:
        try:
            item: dict[str, Any] = {
                "id": self._next_id,
                "timestamp": datetime.fromtimestamp(record.created).isoformat(timespec="seconds"),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
            }
            if record.exc_info:
                item["exception"] = self.format(record)

            with self._lock:
                item["id"] = self._next_id
                self._next_id += 1
                self._records.append(item)
        except Exception:
            self.handleError(record)

    def get_records(self, limit: int = 500, after_id: Optional[int] = None) -> list[dict[str, Any]]:
        with self._lock:
            records = list(self._records)

        if after_id is not None:
            records = [record for record in records if record["id"] > after_id]
        return records[-max(1, min(limit, self.max_entries)) :]

    def clear(self) -> None:
        with self._lock:
            self._records.clear()

    def snapshot(self) -> list[dict[str, Any]]:
        return self.get_records(self.max_entries)


class MockServerLogger:
    """Application logger with console, rotating files, and dashboard stream."""

    LOG_DIR = "logs"
    GENERAL_LOG_FILE = "mock_server.log"
    ERROR_LOG_FILE = "mock_server_errors.log"
    MAX_LOG_SIZE = 10 * 1024 * 1024
    MAX_LOG_BACKUPS = 5
    DASHBOARD_LOG_SIZE = 1000

    def __init__(self, name: str = "mock_server", log_level: str = "INFO") -> None:
        self.name = name
        self.log_level = getattr(logging, log_level.upper(), logging.INFO)
        self._silent = False
        self._dashboard_handler = DashboardLogHandler(self.DASHBOARD_LOG_SIZE)
        self._logger = self._setup_logger()

        # Do not emit a startup record until the application is actually running.
        self.info("Logger initialized", {"log_level": log_level, "log_dir": self.LOG_DIR})

    def _setup_logger(self) -> logging.Logger:
        logger = logging.getLogger(self.name)
        logger.setLevel(self.log_level)
        logger.propagate = False

        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass

        human_formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        json_formatter = JSONFormatter()
        console_handler = logging.StreamHandler()
        console_handler.setLevel(self.log_level)
        console_handler.setFormatter(json_formatter)
        logger.addHandler(console_handler)

        Path(self.LOG_DIR).mkdir(exist_ok=True)
        general_file_handler = logging.handlers.RotatingFileHandler(
            filename=os.path.join(self.LOG_DIR, self.GENERAL_LOG_FILE),
            maxBytes=self.MAX_LOG_SIZE,
            backupCount=self.MAX_LOG_BACKUPS,
            encoding="utf-8",
        )
        general_file_handler.setLevel(logging.DEBUG)
        general_file_handler.setFormatter(human_formatter)
        logger.addHandler(general_file_handler)

        error_file_handler = logging.handlers.RotatingFileHandler(
            filename=os.path.join(self.LOG_DIR, self.ERROR_LOG_FILE),
            maxBytes=self.MAX_LOG_SIZE,
            backupCount=self.MAX_LOG_BACKUPS,
            encoding="utf-8",
        )
        error_file_handler.setLevel(logging.ERROR)
        error_file_handler.setFormatter(human_formatter)
        logger.addHandler(error_file_handler)

        self._dashboard_handler.setLevel(logging.DEBUG)
        self._dashboard_handler.setFormatter(human_formatter)
        logger.addHandler(self._dashboard_handler)

        return logger

    @property
    def silent(self) -> bool:
        return self._silent

    def set_silent(self, enabled: bool) -> None:
        """Enable/disable all application logging without changing code paths."""
        self._silent = bool(enabled)
        self._logger.disabled = self._silent
        if self._silent:
            self._dashboard_handler.clear()

    def clear_dashboard_logs(self) -> None:
        self._dashboard_handler.clear()

    def get_dashboard_logs(self, limit: int = 500, after_id: Optional[int] = None) -> list[dict[str, Any]]:
        if self._silent:
            return []
        return self._dashboard_handler.get_records(limit=limit, after_id=after_id)

    def export_dashboard_logs(self) -> list[dict[str, Any]]:
        return self.get_dashboard_logs(self.DASHBOARD_LOG_SIZE)

    def _generate_request_id(self) -> str:
        counter = getattr(self, "_request_id_counter", 0) + 1
        self._request_id_counter = counter
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
        return f"req-{timestamp}-{counter}"

    @staticmethod
    def _format_message(message: str, context: Optional[Dict[str, Any]] = None) -> str:
        if context:
            context_str = " | " + " ".join(f"{k}={v}" for k, v in context.items())
            return f"{message}{context_str}"
        return message

    def debug(self, message: str, context: Optional[Dict[str, Any]] = None) -> None:
        self._logger.debug(self._format_message(message, context))

    def info(self, message: str, context: Optional[Dict[str, Any]] = None) -> None:
        self._logger.info(self._format_message(message, context))

    def warning(self, message: str, context: Optional[Dict[str, Any]] = None) -> None:
        self._logger.warning(self._format_message(message, context))

    def error(
        self,
        message: str,
        context: Optional[Dict[str, Any]] = None,
        exc_info: bool = False,
    ) -> None:
        self._logger.error(self._format_message(message, context), exc_info=exc_info)

    def critical(
        self,
        message: str,
        context: Optional[Dict[str, Any]] = None,
        exc_info: bool = False,
    ) -> None:
        self._logger.critical(self._format_message(message, context), exc_info=exc_info)

    def log_request(self, request: Any, body: Optional[bytes] = None) -> str:
        request_id = self._generate_request_id()
        method = request.method
        path = request.url.path
        query_params = dict(request.query_params)
        headers = dict(request.headers)
        client = request.client.host if request.client else "unknown"

        context: Dict[str, Any] = {
            "request_id": request_id,
            "method": method,
            "path": path,
            "query_params": query_params,
            "client": client,
            "user_agent": headers.get("user-agent", "unknown"),
            "content_type": headers.get("content-type", "unknown"),
        }

        if body:
            try:
                body_str = body.decode("utf-8")
                if len(body_str) > 1000:
                    body_str = body_str[:1000] + "... [truncated]"
                context["body"] = body_str
            except Exception:
                context["body"] = "<binary data>"

        self.info(f"Incoming request: {method} {path}", context)
        return request_id

    def log_response(
        self,
        request_id: str,
        status_code: int,
        response_data: Any = None,
        duration_ms: Optional[float] = None,
    ) -> None:
        context: Dict[str, Any] = {
            "request_id": request_id,
            "status_code": status_code,
        }
        if duration_ms is not None:
            context["duration_ms"] = round(duration_ms, 2)

        if response_data is not None:
            try:
                response_str = json.dumps(response_data) if not isinstance(response_data, str) else response_data
                if len(response_str) > 1000:
                    response_str = response_str[:1000] + "... [truncated]"
                context["response"] = response_str
            except Exception:
                context["response"] = "<unable to serialize>"

        status_category = status_code // 100
        if status_category in (2, 3):
            message = f"Response: {status_code}" + (" (Redirect)" if status_category == 3 else "")
            self.info(message, context)
        elif status_category == 4:
            self.warning(f"Response: {status_code} (Client Error)", context)
        else:
            self.error(f"Response: {status_code} (Server Error)", context)

    def log_config_event(
        self,
        action: str,
        config_name: Optional[str] = None,
        routes_count: Optional[int] = None,
        error: Optional[str] = None,
    ) -> None:
        context: Dict[str, Any] = {
            "action": action,
            "config_name": config_name,
            "routes_count": routes_count,
        }
        if error:
            context["error"] = error
            self.error(f"Config {action} failed", context)
        else:
            self.info(f"Config {action}ed successfully", context)

    def log_server_event(self, event: str, details: Optional[Dict[str, Any]] = None) -> None:
        context = {"event": event}
        if details:
            context.update(details)
        if event == "error":
            self.error(f"Server {event}", context)
        else:
            self.info(f"Server {event}", context)

    def log_engine_event(self, event: str, details: Optional[Dict[str, Any]] = None) -> None:
        context = {"event": event}
        if details:
            context.update(details)
        self.debug(f"Engine {event}", context)


class JSONFormatter(logging.Formatter):
    """Format records as compact JSON for the terminal."""

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(timespec="seconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        extra_fields: Dict[str, Any] = {}
        standard_fields = {
            "name", "msg", "args", "created", "filename", "funcName", "levelname", "levelno",
            "lineno", "module", "msecs", "message", "pathname", "process", "processName",
            "relativeCreated", "stack_info", "exc_info", "exc_text", "thread", "threadName",
            "taskName", "getMessage",
        }
        for key, value in record.__dict__.items():
            if key in standard_fields:
                continue
            try:
                json.dumps(value)
                extra_fields[key] = value
            except (TypeError, ValueError):
                extra_fields[key] = str(value)

        log_data.update(extra_fields)
        return json.dumps(log_data, default=str)


logger = MockServerLogger()


def get_logger(name: Optional[str] = None) -> MockServerLogger:
    return MockServerLogger(name) if name else logger


def debug(message: str, context: Optional[Dict[str, Any]] = None) -> None:
    logger.debug(message, context)


def info(message: str, context: Optional[Dict[str, Any]] = None) -> None:
    logger.info(message, context)


def warning(message: str, context: Optional[Dict[str, Any]] = None) -> None:
    logger.warning(message, context)


def error(message: str, context: Optional[Dict[str, Any]] = None, exc_info: bool = False) -> None:
    logger.error(message, context, exc_info)


def critical(message: str, context: Optional[Dict[str, Any]] = None, exc_info: bool = False) -> None:
    logger.critical(message, context, exc_info)
