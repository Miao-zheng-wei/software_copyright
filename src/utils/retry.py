import asyncio
import functools
import time
from typing import Any, Callable, Optional, Type, Union

from src.extensions.logger import Logger

logger = Logger(__name__)


class RetryConfig:
    """重试配置类"""

    def __init__(
        self,
        max_retries: int = 3,
        initial_delay: float = 1.0,
        max_delay: float = 60.0,
        backoff_factor: float = 2.0,
        exceptions: Union[Type[Exception], tuple] = Exception,
        retry_condition: Optional[Callable[[Exception], bool]] = None,
    ):
        self.max_retries = max_retries
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.backoff_factor = backoff_factor
        self.exceptions = exceptions
        self.retry_condition = retry_condition

    @classmethod
    def from_env(cls, prefix: str = "RETRY") -> "RetryConfig":
        """从环境变量创建配置"""
        import os

        return cls(
            max_retries=int(os.getenv(f"{prefix}_MAX_RETRIES", "3")),
            initial_delay=float(os.getenv(f"{prefix}_INITIAL_DELAY", "1.0")),
            max_delay=float(os.getenv(f"{prefix}_MAX_DELAY", "60.0")),
            backoff_factor=float(os.getenv(f"{prefix}_BACKOFF_FACTOR", "2.0")),
        )


def retry(
    config: Optional[RetryConfig] = None,
    max_retries: Optional[int] = None,
    initial_delay: Optional[float] = None,
    max_delay: Optional[float] = None,
    backoff_factor: Optional[float] = None,
    exceptions: Optional[Union[Type[Exception], tuple]] = None,
    retry_condition: Optional[Callable[[Exception], bool]] = None,
):
    """
    重试装饰器

    Args:
        config: 重试配置对象
        max_retries: 最大重试次数
        initial_delay: 初始延迟时间（秒）
        max_delay: 最大延迟时间（秒）
        backoff_factor: 退避因子
        exceptions: 需要重试的异常类型
        retry_condition: 自定义重试条件函数

    Examples:
        # 使用默认配置
        @retry()
        async def my_function():
            pass

        # 使用自定义配置
        @retry(max_retries=5, initial_delay=2.0)
        async def my_function():
            pass

        # 使用配置对象
        config = RetryConfig(max_retries=3, initial_delay=1.0)
        @retry(config=config)
        async def my_function():
            pass

        # 只对特定异常重试
        @retry(exceptions=(ConnectionError, TimeoutError))
        async def my_function():
            pass

        # 使用自定义重试条件
        def should_retry(e: Exception) -> bool:
            return "PoolTimeout" in str(e) or "connection" in str(e).lower()

        @retry(retry_condition=should_retry)
        async def my_function():
            pass
    """

    def decorator(func: Callable) -> Callable:
        # 合并配置
        final_config = RetryConfig()
        if config:
            final_config = config

        # 覆盖配置参数
        if max_retries is not None:
            final_config.max_retries = max_retries
        if initial_delay is not None:
            final_config.initial_delay = initial_delay
        if max_delay is not None:
            final_config.max_delay = max_delay
        if backoff_factor is not None:
            final_config.backoff_factor = backoff_factor
        if exceptions is not None:
            final_config.exceptions = exceptions
        if retry_condition is not None:
            final_config.retry_condition = retry_condition

        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs) -> Any:
            last_exception = None
            delay = final_config.initial_delay

            for attempt in range(final_config.max_retries + 1):
                try:
                    return await func(*args, **kwargs)

                except final_config.exceptions as e:
                    last_exception = e

                    # 检查是否需要重试
                    if (
                        final_config.retry_condition
                        and not final_config.retry_condition(e)
                    ):
                        logger.debug(f"不满足重试条件: {e}")
                        raise

                    # 最后一次尝试失败，直接抛出异常
                    if attempt == final_config.max_retries:
                        logger.error(
                            f"函数 {func.__name__} 重试{final_config.max_retries}次后仍然失败: {e}"
                        )
                        raise

                    # 记录重试信息
                    logger.info(
                        f"函数 {func.__name__} 第{attempt + 1}次失败: {e}, {delay}秒后重试..."
                    )

                    # 等待后重试
                    await asyncio.sleep(delay)

                    # 计算下次延迟时间
                    delay = min(
                        delay * final_config.backoff_factor, final_config.max_delay
                    )

            # 理论上不会执行到这里
            raise last_exception

        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs) -> Any:
            last_exception = None
            delay = final_config.initial_delay

            for attempt in range(final_config.max_retries + 1):
                try:
                    return func(*args, **kwargs)

                except final_config.exceptions as e:
                    last_exception = e

                    # 检查是否需要重试
                    if (
                        final_config.retry_condition
                        and not final_config.retry_condition(e)
                    ):
                        logger.debug(f"不满足重试条件: {e}")
                        raise

                    # 最后一次尝试失败，直接抛出异常
                    if attempt == final_config.max_retries:
                        logger.error(
                            f"函数 {func.__name__} 重试{final_config.max_retries}次后仍然失败: {e}"
                        )
                        raise

                    # 记录重试信息
                    logger.info(
                        f"函数 {func.__name__} 第{attempt + 1}次失败: {e}, {delay}秒后重试..."
                    )

                    # 等待后重试
                    time.sleep(delay)

                    # 计算下次延迟时间
                    delay = min(
                        delay * final_config.backoff_factor, final_config.max_delay
                    )

            # 理论上不会执行到这里
            raise last_exception

        # 根据函数类型返回对应的包装器
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator


# 预定义的常用重试配置
class RetryPresets:
    """重试预设配置"""

    @staticmethod
    def connection_retry() -> RetryConfig:
        """连接相关重试配置"""
        return RetryConfig(
            max_retries=3,
            initial_delay=1.0,
            max_delay=30.0,
            backoff_factor=2.0,
            exceptions=(ConnectionError, TimeoutError, OSError),
        )

    @staticmethod
    def database_retry() -> RetryConfig:
        """数据库相关重试配置"""

        def db_retry_condition(e: Exception) -> bool:
            error_msg = str(e).lower()
            return any(
                keyword in error_msg
                for keyword in [
                    "pooltimeout",
                    "connection",
                    "timeout",
                    "network",
                    "refused",
                ]
            )

        return RetryConfig(
            max_retries=3,
            initial_delay=2.0,
            max_delay=60.0,
            backoff_factor=2.0,
            retry_condition=db_retry_condition,
        )

    @staticmethod
    def api_retry() -> RetryConfig:
        """API调用重试配置"""
        return RetryConfig(
            max_retries=3,
            initial_delay=0.5,
            max_delay=10.0,
            backoff_factor=2.0,
            exceptions=(ConnectionError, TimeoutError),
        )

    @staticmethod
    def file_retry() -> RetryConfig:
        """文件操作重试配置"""
        return RetryConfig(
            max_retries=2,
            initial_delay=0.1,
            max_delay=1.0,
            backoff_factor=2.0,
            exceptions=(OSError, PermissionError),
        )

    @staticmethod
    def cuda_memory_retry() -> RetryConfig:
        """CUDA内存错误重试配置"""

        def cuda_memory_retry_condition(e: Exception) -> bool:
            """检查是否是CUDA内存相关错误"""
            error_msg = str(e).lower()
            cuda_memory_keywords = [
                "cuda out of memory",
                "out of memory",
                "memory error",
                "allocation failed",
                "insufficient memory",
                "model actor is out of memory",
                "gpu memory",
                "pytorch.cuda.alloc_conf",
            ]
            return any(keyword in error_msg for keyword in cuda_memory_keywords)

        return RetryConfig(
            max_retries=5,  # CUDA内存错误可能需要更多重试次数
            initial_delay=10.0,  # 初始等待时间较长，让GPU内存释放
            max_delay=120.0,  # 最大等待2分钟
            backoff_factor=1.5,  # 较温和的退避因子
            exceptions=Exception,  # 捕获所有异常，通过retry_condition筛选
            retry_condition=cuda_memory_retry_condition,
        )
