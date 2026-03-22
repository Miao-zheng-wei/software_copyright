import inspect
import logging
import logging.handlers
import os
import sys
from datetime import datetime
from typing import Optional
from colorama import Fore, Style, init

try:
    import zoneinfo
    HAS_ZONEINFO = True
except ImportError:
    HAS_ZONEINFO = False

init(autoreset=True)


class ColorFormatter(logging.Formatter):
    COLORS = {
        "DEBUG": Fore.CYAN,
        "INFO": Fore.GREEN,
        "WARNING": Fore.YELLOW,
        "ERROR": Fore.RED,
        "CRITICAL": Fore.MAGENTA
    }

    def __init__(self, datefmt=None, timezone=None):
        super().__init__(datefmt=datefmt)
        self.timezone = timezone
        if timezone and HAS_ZONEINFO:
            try:
                self.tz = zoneinfo.ZoneInfo(timezone)
            except Exception:
                self.tz = None
        else:
            self.tz = None

    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created)
        if self.tz:
            dt = dt.astimezone(self.tz)
        if datefmt:
            return dt.strftime(datefmt)
        else:
            return dt.strftime("%Y-%m-%d %H:%M:%S")

    def format(self, record):
        color = self.COLORS.get(record.levelname, Fore.WHITE)
        caller_frame = self._get_caller_frame()
        if caller_frame:
            filename = caller_frame.filename.split("/")[-1].split("\\")[-1]
            lineno = caller_frame.lineno
            funcname = caller_frame.function
        else:
            filename = record.filename
            lineno = record.lineno
            funcname = record.funcName
        timestamp = self.formatTime(record, self.datefmt)
        level_name = record.levelname
        module_name = record.name
        message = record.getMessage()
        formatted_entry = (
            f"{Fore.BLUE}{timestamp}{Style.RESET_ALL} "
            f"{color}{level_name}{Style.RESET_ALL} "
            f"{Fore.WHITE}[{module_name}:{lineno}]{Style.RESET_ALL} "
            f"{message}"
        )
        if record.exc_info:
            formatted_entry += "\n" + self.formatException(record.exc_info)
        elif record.exc_text:
            formatted_entry += "\n" + record.exc_text
        return formatted_entry

    def _get_caller_frame(self):
        try:
            for frame_info in inspect.stack():
                frame = frame_info.frame
                if (
                    frame.f_globals.get("__name__", "").startswith("logging")
                    or "logger.py" in frame_info.filename
                    or "colorama" in frame_info.filename
                ):
                    continue
                return frame_info
        except Exception:
            pass
        return None


class LoggerManager:
    def __init__(self):
        self._root_logger: Optional[logging.Logger] = None
        self._module_loggers: dict = {}
        self._is_configured = False

    def _get_log_file_path(self) -> str:
        timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        return f"logs/{timestamp}.log"

    def setup_root_logging(self, level: str = "INFO", log_file: Optional[str] = None):
        if self._is_configured:
            return
        log_level_str = level
        log_file_path = log_file or self._get_log_file_path()
        level_map = {
            "DEBUG": logging.DEBUG,
            "INFO": logging.INFO,
            "WARNING": logging.WARNING,
            "ERROR": logging.ERROR,
            "CRITICAL": logging.CRITICAL,
        }
        log_level = level_map.get(log_level_str.upper(), logging.INFO)
        self._root_logger = logging.getLogger()
        self._root_logger.setLevel(log_level)
        self._suppress_third_party_logs()
        if not self._root_logger.handlers:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(log_level)
            date_format = "%Y-%m-%d %H:%M:%S"
            console_formatter = ColorFormatter(
                datefmt=date_format,
                timezone=None
            )
            console_handler.setFormatter(console_formatter)
            self._root_logger.addHandler(console_handler)
            if log_file_path:
                try:
                    log_dir = os.path.dirname(log_file_path)
                    if log_dir and not os.path.exists(log_dir):
                        os.makedirs(log_dir, exist_ok=True)
                    file_handler = self._create_file_handler(log_file_path, log_level)
                    self._root_logger.addHandler(file_handler)
                except Exception as e:
                    print(f"无法创建日志文件 {log_file_path}: {e}")
        self._is_configured = True

    def _suppress_third_party_logs(self):
        third_party_loggers = [
            "httpx",
            "httpcore",
            "urllib3",
            "requests",
            "asyncio",
            "aiohttp",
            "openai",
            "anthropic",
            "langchain",
            "langgraph",
            "langsmith",
            "sqlalchemy.engine",
            "sqlalchemy.pool",
            "alembic",
            "uvicorn",
            "uvicorn.access",
            "uvicorn.error",
            "fastapi",
        ]
        for logger_name in third_party_loggers:
            logging.getLogger(logger_name).setLevel(logging.WARNING)

    def _create_file_handler(self, log_file_path: str, log_level: int) -> logging.Handler:
        file_formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler = logging.handlers.RotatingFileHandler(
            log_file_path,
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        handler.setLevel(log_level)
        handler.setFormatter(file_formatter)
        return handler

    def get_logger(self, name: str = None) -> logging.Logger:
        if not self._is_configured:
            self.setup_root_logging()
        if name is None:
            return self._root_logger
        if name not in self._module_loggers:
            module_logger = logging.getLogger(name)
            module_logger.handlers = []
            module_logger.propagate = True
            self._module_loggers[name] = module_logger
        return self._module_loggers[name]


class Logger:
    def __init__(self, name: str = None):
        self._logger = logger_manager.get_logger(name)

    def info(self, message: str, *args, **kwargs):
        self._logger.info(message, *args, **kwargs)

    def warning(self, message: str, *args, **kwargs):
        self._logger.warning(message, *args, **kwargs)

    def error(self, message: str, *args, **kwargs):
        self._logger.error(message, *args, **kwargs)

    def debug(self, message: str, *args, **kwargs):
        self._logger.debug(message, *args, **kwargs)

    def critical(self, message: str, *args, **kwargs):
        self._logger.critical(message, *args, **kwargs)

    def exception(self, message: str, *args, **kwargs):
        self._logger.exception(message, *args, **kwargs)


logger_manager = LoggerManager()


def get_logger(name: str = None) -> logging.Logger:
    return logger_manager.get_logger(name)
