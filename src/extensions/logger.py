import inspect
import logging
import logging.handlers
import os
import sys
from datetime import datetime
from typing import Optional
from colorama import Fore, Style, init

# Handle timezone support if available
# python 3.9+ is available
try:
    import zoneinfo
    HAS_ZONEINFO = True
except ImportError:
    HAS_ZONEINFO = False


init(autoreset=True)

class ColorFormatter(logging.Formatter):
    """
    自定义彩色日志格式化
    """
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
        # 获取级别对应的颜色
        color = self.COLORS.get(record.levelname, Fore.WHITE)

        # 获取真实的调用信息
        caller_frame = self._get_caller_frame()
        if caller_frame:
            filename = caller_frame.filename.split("/")[-1].split("\\")[
                -1
            ]  # 只取文件名
            lineno = caller_frame.lineno
            funcname = caller_frame.function
        else:
            filename = record.filename
            lineno = record.lineno
            funcname = record.funcName

        # 重新格式化日志条目，使用更美观的布局
        timestamp = self.formatTime(record, self.datefmt)
        level_name = record.levelname
        module_name = record.name
        message = record.getMessage()

        # 构建新的格式：时间 | 级别 | 模块:行号 | 消息
        formatted_entry = (
            f"{Fore.BLUE}{timestamp}{Style.RESET_ALL} "
            f"{color}{level_name}{Style.RESET_ALL} "
            f"{Fore.WHITE}[{module_name}:{lineno}]{Style.RESET_ALL} "
            f"{message}"
        )

        # 处理异常信息
        if record.exc_info:
            # 如果有异常信息，添加堆栈跟踪
            formatted_entry += "\n" + self.formatException(record.exc_info)
        elif record.exc_text:
            # 如果有异常文本，直接添加
            formatted_entry += "\n" + record.exc_text

        return formatted_entry

    def _get_caller_frame(self):
        """获取调用日志方法的真实帧信息"""
        try:
            # 遍历调用栈，找到第一个不在logging模块中的调用
            for frame_info in inspect.stack():
                frame = frame_info.frame
                # 跳过logging相关的模块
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
    """Logger 管理器，支持分层 logger 和统一配置"""

    def __init__(self):
        self._root_logger: Optional[logging.Logger] = None
        self._module_loggers: dict = {}
        self._is_configured = False

    def _get_log_file_path(self) -> str:
        """Generate default log file path with timestamp"""
        # Generate default log file path with timestamp
        timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        return f"logs/{timestamp}.log"

    def setup_root_logging(self, level: str = "INFO", log_file: Optional[str] = None):
        """设置根日志配置"""
        if self._is_configured:
            return

        # 使用传入参数或默认值
        log_level_str = level
        log_file_path = log_file or self._get_log_file_path()

        # 设置日志级别
        level_map = {
            "DEBUG": logging.DEBUG,
            "INFO": logging.INFO,
            "WARNING": logging.WARNING,
            "ERROR": logging.ERROR,
            "CRITICAL": logging.CRITICAL,
        }

        log_level = level_map.get(log_level_str.upper(), logging.INFO)

        # 创建根 logger
        self._root_logger = logging.getLogger()
        self._root_logger.setLevel(log_level)

        # 禁用第三方库的详细日志
        self._suppress_third_party_logs()

        # 避免重复添加 handler
        if not self._root_logger.handlers:
            # 创建控制台 handler
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(log_level)

            # 使用自定义的彩色格式化器
            date_format = "%Y-%m-%d %H:%M:%S"
            console_formatter = ColorFormatter(
                datefmt=date_format,
                timezone=None
            )
            console_handler.setFormatter(console_formatter)

            # 添加 handler
            self._root_logger.addHandler(console_handler)

            # 如果指定了日志文件，添加文件 handler
            if log_file_path:
                try:
                    # 创建日志目录
                    log_dir = os.path.dirname(log_file_path)
                    if log_dir and not os.path.exists(log_dir):
                        os.makedirs(log_dir, exist_ok=True)

                    # 根据滚动策略创建不同的handler
                    file_handler = self._create_file_handler(log_file_path, log_level)
                    self._root_logger.addHandler(file_handler)
                except Exception as e:
                    print(f"无法创建日志文件 {log_file_path}: {e}")

        self._is_configured = True

    def _suppress_third_party_logs(self):
        """禁用第三方库的详细日志输出"""
        # 常见的第三方库日志名称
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

        # 将这些库的日志级别设置为 WARNING
        for logger_name in third_party_loggers:
            logging.getLogger(logger_name).setLevel(logging.WARNING)

    def _create_file_handler(
            self, log_file_path: str, log_level: int
    ) -> logging.Handler:
        """创建文件handler，支持按大小滚动

        Args:
            log_file_path: 日志文件路径
            log_level: 日志级别

        Returns:
            配置好的文件handler
        """
        # 创建文件formatter
        file_formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        # 按文件大小滚动（默认）
        handler = logging.handlers.RotatingFileHandler(
            log_file_path,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5,
            encoding="utf-8",
        )

        handler.setLevel(log_level)
        handler.setFormatter(file_formatter)
        return handler

    def get_logger(self, name: str = None) -> logging.Logger:
        """获取 logger 实例

        Args:
            name: logger 名称，如果为 None 则返回根 logger

        Returns:
            Logger 实例
        """
        if not self._is_configured:
            self.setup_root_logging()

        if name is None:
            return self._root_logger

        # 创建模块级 logger
        if name not in self._module_loggers:
            module_logger = logging.getLogger(name)

            # 模块级 logger 继承根 logger 的配置
            module_logger.handlers = []  # 避免重复输出
            module_logger.propagate = True  # 向上传播到根 logger
            self._module_loggers[name] = module_logger

        return self._module_loggers[name]


class Logger:
    """便捷的日志记录器，封装常用的日志方法"""

    def __init__(self, name: str = None):
        self._logger = logger_manager.get_logger(name)

    def info(self, message: str, *args, **kwargs):
        """记录 INFO 级别日志"""
        self._logger.info(message, *args, **kwargs)

    def warning(self, message: str, *args, **kwargs):
        """记录 WARNING 级别日志"""
        self._logger.warning(message, *args, **kwargs)

    def error(self, message: str, *args, **kwargs):
        """记录 ERROR 级别日志"""
        self._logger.error(message, *args, **kwargs)

    def debug(self, message: str, *args, **kwargs):
        """记录 DEBUG 级别日志"""
        self._logger.debug(message, *args, **kwargs)

    def critical(self, message: str, *args, **kwargs):
        """记录 CRITICAL 级别日志"""
        self._logger.critical(message, *args, **kwargs)

    def exception(self, message: str, *args, **kwargs):
        """记录异常日志（包含堆栈信息）"""
        self._logger.exception(message, *args, **kwargs)


# 全局 logger 管理器实例
logger_manager = LoggerManager()


# 便捷函数 - 向后兼容
def get_logger(name: str = None) -> logging.Logger:
    """获取 logger 实例（向后兼容）"""
    return logger_manager.get_logger(name)


# 便捷的日志函数 - 使用根 logger
def log_info(message: str, *args, **kwargs):
    """记录 INFO 级别日志"""
    logger_manager.get_logger().info(message, *args, **kwargs)


def log_warning(message: str, *args, **kwargs):
    """记录 WARNING 级别日志"""
    logger_manager.get_logger().warning(message, *args, **kwargs)


def log_error(message: str, *args, **kwargs):
    """记录 ERROR 级别日志"""
    logger_manager.get_logger().error(message, *args, **kwargs)


def log_debug(message: str, *args, **kwargs):
    """记录 DEBUG 级别日志"""
    logger_manager.get_logger().debug(message, *args, **kwargs)


def log_critical(message: str, *args, **kwargs):
    """记录 CRITICAL 级别日志"""
    logger_manager.get_logger().critical(message, *args, **kwargs)