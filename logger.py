"""
Logger Module for Minimalist API Mocking Server

Provides a comprehensive logging system with:
- File logging (general and error logs)
- Console logging
- Structured log formatting
- Multiple log levels (DEBUG, INFO, WARNING, ERROR, CRITICAL)
- Request/response logging middleware
- Timestamps and contextual information
"""

import logging
import logging.handlers
import os
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, Union


class MockServerLogger:
    """
    A comprehensive logging class for the Mock Server application.
    
    Features:
    - Logs to both file and console
    - Separate error log file
    - JSON formatting for structured logs
    - Request/response logging
    - Configurable log levels
    - Automatic log rotation
    - Timestamps and contextual metadata
    """
    
    LOG_DIR = "logs"
    GENERAL_LOG_FILE = "mock_server.log"
    ERROR_LOG_FILE = "mock_server_errors.log"
    MAX_LOG_SIZE = 10 * 1024 * 1024  # 10 MB
    MAX_LOG_BACKUPS = 5
    
    def __init__(self, name: str = "mock_server", log_level: str = "INFO"):
        """
        Initialize the logger with the given name and log level.
        
        Args:
            name: Name of the logger (default: 'mock_server')
            log_level: Minimum log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        """
        self.name = name
        self.log_level = getattr(logging, log_level.upper(), logging.INFO)
        
        # Create log directory if it doesn't exist
        Path(self.LOG_DIR).mkdir(exist_ok=True)
        
        # Initialize the logger
        self._logger = self._setup_logger()
        
        # Track request IDs for correlation
        self._request_id_counter = 0
        
        self.info("Logger initialized", {"log_level": log_level, "log_dir": self.LOG_DIR})
    
    def _setup_logger(self) -> logging.Logger:
        """Setup and configure the logger with handlers."""
        logger = logging.getLogger(self.name)
        logger.setLevel(self.log_level)
        
        # Prevent propagation to root logger
        logger.propagate = False
        
        # Clear existing handlers
        logger.handlers.clear()
        
        # Create formatter for human-readable logs
        human_formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        
        # Create formatter for JSON logs
        json_formatter = JSONFormatter()
        
        # Console handler (JSON format for structured output)
        console_handler = logging.StreamHandler()
        console_handler.setLevel(self.log_level)
        console_handler.setFormatter(json_formatter)
        logger.addHandler(console_handler)
        
        # General file handler (human-readable)
        general_file_path = os.path.join(self.LOG_DIR, self.GENERAL_LOG_FILE)
        general_file_handler = logging.handlers.RotatingFileHandler(
            filename=general_file_path,
            maxBytes=self.MAX_LOG_SIZE,
            backupCount=self.MAX_LOG_BACKUPS,
            encoding="utf-8"
        )
        general_file_handler.setLevel(logging.DEBUG)  # Log everything to file
        general_file_handler.setFormatter(human_formatter)
        logger.addHandler(general_file_handler)
        
        # Error file handler (only errors and above)
        error_file_path = os.path.join(self.LOG_DIR, self.ERROR_LOG_FILE)
        error_file_handler = logging.handlers.RotatingFileHandler(
            filename=error_file_path,
            maxBytes=self.MAX_LOG_SIZE,
            backupCount=self.MAX_LOG_BACKUPS,
            encoding="utf-8"
        )
        error_file_handler.setLevel(logging.ERROR)
        error_file_handler.setFormatter(human_formatter)
        logger.addHandler(error_file_handler)
        
        return logger
    
    def _generate_request_id(self) -> str:
        """Generate a unique request ID for correlation."""
        self._request_id_counter += 1
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
        return f"req-{timestamp}-{self._request_id_counter}"
    
    def _format_message(self, message: str, context: Optional[Dict[str, Any]] = None) -> str:
        """Format log message with optional context."""
        if context:
            context_str = " | " + " ".join(f"{k}={v}" for k, v in context.items())
            return f"{message}{context_str}"
        return message
    
    def debug(self, message: str, context: Optional[Dict[str, Any]] = None):
        """Log a debug message."""
        self._logger.debug(self._format_message(message, context))
    
    def info(self, message: str, context: Optional[Dict[str, Any]] = None):
        """Log an info message."""
        self._logger.info(self._format_message(message, context))
    
    def warning(self, message: str, context: Optional[Dict[str, Any]] = None):
        """Log a warning message."""
        self._logger.warning(self._format_message(message, context))
    
    def error(self, message: str, context: Optional[Dict[str, Any]] = None, exc_info: bool = False):
        """Log an error message."""
        if exc_info:
            self._logger.error(self._format_message(message, context), exc_info=True)
        else:
            self._logger.error(self._format_message(message, context))
    
    def critical(self, message: str, context: Optional[Dict[str, Any]] = None, exc_info: bool = False):
        """Log a critical message."""
        if exc_info:
            self._logger.critical(self._format_message(message, context), exc_info=True)
        else:
            self._logger.critical(self._format_message(message, context))
    
    def log_request(self, request: Any, body: Optional[bytes] = None) -> str:
        """
        Log an incoming HTTP request.
        
        Args:
            request: The incoming request object (FastAPI/Starlette Request)
            body: Optional request body
            
        Returns:
            request_id: Unique identifier for this request
        """
        request_id = self._generate_request_id()
        
        # Extract request information
        method = request.method
        path = request.url.path
        query_params = dict(request.query_params)
        headers = dict(request.headers)
        client = request.client.host if request.client else "unknown"
        
        # Build context
        context = {
            "request_id": request_id,
            "method": method,
            "path": path,
            "query_params": query_params,
            "client": client,
            "user_agent": headers.get("user-agent", "unknown"),
            "content_type": headers.get("content-type", "unknown"),
        }
        
        # Add body if present and not too large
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
    
    def log_response(self, request_id: str, status_code: int, response_data: Any = None, 
                    duration_ms: Optional[float] = None):
        """
        Log an outgoing HTTP response.
        
        Args:
            request_id: The unique request identifier
            status_code: HTTP status code
            response_data: The response data (will be truncated if too large)
            duration_ms: Request processing time in milliseconds
        """
        context = {
            "request_id": request_id,
            "status_code": status_code,
        }
        
        if duration_ms:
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
        if status_category == 2:
            self.info(f"Response: {status_code}", context)
        elif status_category == 3:
            self.info(f"Response: {status_code} (Redirect)", context)
        elif status_category == 4:
            self.warning(f"Response: {status_code} (Client Error)", context)
        else:
            self.error(f"Response: {status_code} (Server Error)", context)
    
    def log_config_event(self, action: str, config_name: Optional[str] = None, 
                         routes_count: Optional[int] = None, error: Optional[str] = None):
        """
        Log configuration-related events.
        
        Args:
            action: The action performed (load, save, upload, clear)
            config_name: Name of the configuration file
            routes_count: Number of routes in the configuration
            error: Error message if the action failed
        """
        context = {
            "action": action,
            "config_name": config_name,
            "routes_count": routes_count,
        }
        
        if error:
            context["error"] = error
            self.error(f"Config {action} failed", context)
        else:
            self.info(f"Config {action}ed successfully", context)
    
    def log_server_event(self, event: str, details: Optional[Dict[str, Any]] = None):
        """
        Log server lifecycle events.
        
        Args:
            event: The event name (startup, shutdown, error)
            details: Additional event details
        """
        context = {"event": event}
        if details:
            context.update(details)
        
        if event == "error":
            self.error(f"Server {event}", context)
        else:
            self.info(f"Server {event}", context)
    
    def log_engine_event(self, event: str, details: Optional[Dict[str, Any]] = None):
        """
        Log engine-related events.
        
        Args:
            event: The event name (route_match, route_miss, config_loaded)
            details: Additional event details
        """
        context = {"event": event}
        if details:
            context.update(details)
        
        self.debug(f"Engine {event}", context)


class JSONFormatter(logging.Formatter):
    """
    Custom formatter that outputs log records as JSON.
    
    This is useful for:
    - Log aggregation systems
    - Parsing logs programmatically
    - Structured logging
    """
    
    def format(self, record: logging.LogRecord) -> str:
        """Format the log record as a JSON string."""
        log_data = {
            "timestamp": datetime.now().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        
        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        
        # Add extra fields
        extra_fields = {}
        for key, value in record.__dict__.items():
            if key not in (
                'name', 'msg', 'args', 'created', 'filename', 'funcName',
                'levelname', 'levelno', 'lineno', 'module', 'msecs',
                'message', 'pathname', 'process', 'processName',
                'relativeCreated', 'stack_info', 'exc_info', 'exc_text',
                'thread', 'threadName', 'getMessage'
            ):
                try:
                    # Ensure the value is JSON serializable
                    json.dumps(value)
                    extra_fields[key] = value
                except (TypeError, ValueError):
                    extra_fields[key] = str(value)
        
        log_data.update(extra_fields)
        
        return json.dumps(log_data, default=str)


# Global logger instance
logger = MockServerLogger()


# Convenience functions for direct use
def get_logger(name: Optional[str] = None) -> MockServerLogger:
    """
    Get a logger instance with an optional custom name.
    
    Args:
        name: Optional custom name for the logger
        
    Returns:
        A MockServerLogger instance
    """
    if name:
        return MockServerLogger(name)
    return logger


def debug(message: str, context: Optional[Dict[str, Any]] = None):
    """Log a debug message using the global logger."""
    logger.debug(message, context)


def info(message: str, context: Optional[Dict[str, Any]] = None):
    """Log an info message using the global logger."""
    logger.info(message, context)


def warning(message: str, context: Optional[Dict[str, Any]] = None):
    """Log a warning message using the global logger."""
    logger.warning(message, context)


def error(message: str, context: Optional[Dict[str, Any]] = None, exc_info: bool = False):
    """Log an error message using the global logger."""
    logger.error(message, context, exc_info)


def critical(message: str, context: Optional[Dict[str, Any]] = None, exc_info: bool = False):
    """Log a critical message using the global logger."""
    logger.critical(message, context, exc_info)
