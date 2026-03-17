import asyncio
import textwrap
from typing import Any, List, Optional

from langchain_core.messages import BaseMessage, HumanMessage
from langchain_core.runnables import Runnable

from app.backend.utils.llm_error_handler import (
    ErrorHandler,
    InputLengthErrorHandler,
    NetworkErrorHandler,
    ParserErrorHandler,
    RateLimitErrorHandler,
    ValidationErrorHandler,
)
from app.backend.core.logger import Logger

logger = Logger(__name__)


class RetryableRunnable(Runnable):
    def __init__(
        self,
        runnable: Runnable,
        max_retries: int = 3,
        retry_delay: float = 1.0,
        error_handlers: Optional[List[ErrorHandler]] = None,
        add_error_context: bool = True,
        **kwargs
    ):
        super().__init__()
        self.runnable = runnable
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.add_error_context = add_error_context

        if error_handlers is None:
            self.error_handlers = self._get_default_error_handlers()
        else:
            self.error_handlers = error_handlers

    def _get_default_error_handlers(self) -> List[ErrorHandler]:
        handlers = [
            InputLengthErrorHandler(),
            RateLimitErrorHandler(),
            ValidationErrorHandler(),
            ParserErrorHandler(),
            NetworkErrorHandler(),
        ]
        return handlers

    def _find_error_handler(self, error: Exception) -> Optional[ErrorHandler]:
        for handler in self.error_handlers:
            if handler.can_handle(error):
                return handler
        return None

    def _should_retry(self, error: Exception) -> bool:
        handler = self._find_error_handler(error)
        return handler is not None

    def _create_error_context(self, error: Exception, attempt: int) -> str:
        handler = self._find_error_handler(error)
        if handler:
            return handler.get_error_context(error, attempt)
        else:
            error_type = type(error).__name__
            error_msg = str(error)
            return textwrap.dedent(
                f"""
                # 错误上下文 (第{attempt}次重试)

                ## 错误类型: {error_type}
                ## 错误信息: {error_msg}

                请重新尝试生成输出。
                """
            ).strip()

    def _add_error_context_to_messages(self, messages: List[BaseMessage], error: Exception, attempt: int) -> List[BaseMessage]:
        if not self.add_error_context:
            return messages

        error_context = self._create_error_context(error, attempt)
        context_message = HumanMessage(content=error_context)
        return messages + [context_message]

    async def ainvoke(self, input: Any, **kwargs) -> Any:
        last_exception = None
        current_input = input
        remaining_retries = self.max_retries

        for attempt in range(self.max_retries + 1):
            try:
                if (
                    attempt > 0
                    and last_exception
                    and isinstance(current_input, list)
                    and all(isinstance(msg, BaseMessage) for msg in current_input)
                ):
                    current_input = self._add_error_context_to_messages(
                        current_input, last_exception, attempt
                    )

                result = await self.runnable.ainvoke(current_input, **kwargs)

                if attempt > 0:
                    logger.info(f"RetryableRunnable在第{attempt + 1}次尝试后成功")

                return result

            except Exception as e:
                last_exception = e

                handler = self._find_error_handler(e)
                if not handler:
                    logger.error(
                        f"RetryableRunnable调用失败，没有找到合适的错误处理器: {e}"
                    )
                    raise
                logger.error(
                    f"RetryableRunnable第{attempt + 1}次调用失败，找到合适的错误处理器: {handler}"
                )

                processed_input, consumes_retry = handler.handle_error(
                    e, current_input, attempt
                )

                current_input = processed_input

                if consumes_retry:
                    remaining_retries -= 1
                elif not consumes_retry:
                    logger.warning(
                        f"RetryableRunnable第{attempt + 1}次失败: {e}, 立即重试..."
                    )
                    continue
                elif isinstance(consumes_retry, (int, float)):
                    delay = consumes_retry
                    logger.warning(
                        f"RetryableRunnable第{attempt + 1}次失败: {e}, {delay}秒后重试..."
                    )
                    await asyncio.sleep(delay)
                    continue

                if remaining_retries <= 0:
                    logger.error(f"RetryableRunnable重试{self.max_retries}次后仍然失败: {e}")
                    raise

                logger.warning(f"RetryableRunnable第{attempt + 1}次失败: {e}, {self.retry_delay}秒后重试...")
                await asyncio.sleep(self.retry_delay)

        raise last_exception

    def invoke(self, input: Any, **kwargs) -> Any:
        import asyncio

        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        return loop.run_until_complete(self.ainvoke(input, **kwargs))

    async def astream(self, input: Any, **kwargs):
        last_exception = None
        current_input = input
        remaining_retries = self.max_retries

        for attempt in range(self.max_retries + 1):
            try:
                if (
                    attempt > 0
                    and last_exception
                    and isinstance(current_input, list)
                    and all(isinstance(msg, BaseMessage) for msg in current_input)
                ):
                    current_input = self._add_error_context_to_messages(
                        current_input, last_exception, attempt
                    )

                async for chunk in self.runnable.astream(current_input, **kwargs):
                    yield chunk

                if attempt > 0:
                    logger.info(f"RetryableRunnable astream在第{attempt + 1}次尝试后成功")

                return

            except Exception as e:
                last_exception = e

                handler = self._find_error_handler(e)
                if not handler:
                    logger.debug(
                        f"RetryableRunnable astream调用失败，没有找到合适的错误处理器: {e}"
                    )
                    raise

                processed_input, consumes_retry = handler.handle_error(
                    e, current_input, attempt
                )

                current_input = processed_input

                if consumes_retry:
                    remaining_retries -= 1
                elif isinstance(consumes_retry, (int, float)):
                    delay = consumes_retry
                    logger.warning(
                        f"RetryableRunnable astream第{attempt + 1}次失败: {e}, {delay}秒后重试..."
                    )
                    await asyncio.sleep(delay)
                    continue
                elif not consumes_retry:
                    logger.warning(
                        f"RetryableRunnable astream第{attempt + 1}次失败: {e}, 立即重试..."
                    )
                    continue

                if remaining_retries <= 0:
                    logger.error(f"RetryableRunnable astream重试{self.max_retries}次后仍然失败: {e}")
                    raise

                logger.warning(f"RetryableRunnable astream第{attempt + 1}次失败: {e}, {self.retry_delay}秒后重试...")
                await asyncio.sleep(self.retry_delay)

        raise last_exception

    def stream(self, input: Any, **kwargs):
        import asyncio

        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        return asyncio.run(self.astream(input, **kwargs))


def retryable_runnable(
    runnable: Runnable,
    max_retries: int = 3,
    retry_delay: float = 1.0,
    error_handlers: Optional[List[ErrorHandler]] = None,
    **kwargs,
) -> RetryableRunnable:
    return RetryableRunnable(
        runnable=runnable,
        max_retries=max_retries,
        retry_delay=retry_delay,
        error_handlers=error_handlers,
        **kwargs,
    )
