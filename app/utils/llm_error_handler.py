import textwrap
from abc import ABC, abstractmethod
from typing import Any, List

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import ValidationError

from app.core.logger import Logger

logger = Logger(__name__)


class ErrorHandler(ABC):
    @abstractmethod
    def can_handle(self, error: Exception) -> bool:
        pass

    @abstractmethod
    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        pass

    @abstractmethod
    def get_error_context(self, error: Exception, attempt: int) -> str:
        pass


class InputLengthErrorHandler(ErrorHandler):
    def can_handle(self, error: Exception) -> bool:
        error_str = str(error).lower()
        return (
            "input length" in error_str
            and "exceeds the maximum length" in error_str
            and "invalid parameter" in error_str
        )

    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        if isinstance(input_data, list) and all(
            isinstance(msg, BaseMessage) for msg in input_data
        ):
            return self._truncate_messages(input_data), False
        elif isinstance(input_data, str):
            return self._truncate_string(input_data), False
        else:
            return input_data, True

    def _truncate_messages(self, messages: List[BaseMessage]) -> List[BaseMessage]:
        if len(messages) == 1:
            return [
                type(messages[0])(content=self._truncate_string(messages[0].content))
            ]

        total_chars = sum(
            (
                len(msg.content)
                if hasattr(msg, "content") and isinstance(msg.content, str)
                else 0
            )
            for msg in messages
        )

        if total_chars <= 1000:
            return messages

        target_chars = int(total_chars * 2 / 3)
        front_chars = int(target_chars * 0.4)
        back_chars = target_chars - front_chars

        result_messages = []
        current_chars = 0

        front_messages = []
        for msg in messages:
            msg_chars = (
                len(msg.content)
                if hasattr(msg, "content") and isinstance(msg.content, str)
                else 0
            )

            if current_chars + msg_chars <= front_chars:
                front_messages.append(msg)
                current_chars += msg_chars
            else:
                remaining_chars = front_chars - current_chars
                truncated_content = self._truncate_string_to_length(
                    msg.content, remaining_chars, from_end=True
                )
                truncated_msg = type(msg)(content=truncated_content)
                front_messages.append(truncated_msg)
                break

        back_messages = []
        back_current_chars = 0
        for msg in reversed(messages):
            if msg in front_messages:
                continue

            msg_chars = (
                len(msg.content)
                if hasattr(msg, "content") and isinstance(msg.content, str)
                else 0
            )

            if back_current_chars + msg_chars <= back_chars:
                back_messages.insert(0, msg)
                back_current_chars += msg_chars
            else:
                remaining_chars = back_chars - back_current_chars
                truncated_content = self._truncate_string_to_length(
                    msg.content, remaining_chars, from_end=False
                )
                truncated_msg = type(msg)(content=truncated_content)
                back_messages.insert(0, truncated_msg)
                break

        result_messages = front_messages.copy()

        if len(result_messages) + len(back_messages) < len(messages):
            truncate_msg = HumanMessage(content="[中间内容已截断]")
            result_messages.append(truncate_msg)

        result_messages.extend(back_messages)

        logger.info(
            f"消息截断完成：原{len(messages)}条消息，截断后{len(result_messages)}条消息"
        )
        return result_messages

    def _truncate_string_to_length(
        self, text: str, max_length: int, from_end: bool = False
    ) -> str:
        if len(text) <= max_length:
            return text

        if from_end:
            truncated_text = text[: max_length - 20] + "\n\n[内容已截断]"
        else:
            truncated_text = "[内容已截断]\n\n" + text[-(max_length - 20) :]

        return truncated_text

    def _truncate_string(self, text: str) -> str:
        if len(text) <= 100:
            return text

        total_len = len(text)
        front_len = total_len // 3
        back_len = total_len // 3

        front_part = text[:front_len]
        back_part = text[-back_len:] if back_len > 0 else ""

        truncated_text = f"{front_part}\n\n[内容已截断]\n\n{back_part}"

        logger.info(
            f"输入长度超长，已截断内容。原长度: {total_len}, 截断后长度: {len(truncated_text)}"
        )
        return truncated_text

    def get_error_context(self, error: Exception, attempt: int) -> str:
        return f"输入长度超长，已自动截断内容（第{attempt}次处理）"


class RateLimitErrorHandler(ErrorHandler):
    def __init__(
        self, base_delay: float = 1.0, multiplier: float = 2.0, max_delay: float = 60.0
    ):
        self.base_delay = base_delay
        self.multiplier = multiplier
        self.max_delay = max_delay

    def can_handle(self, error: Exception) -> bool:
        error_str = str(error).lower()
        tpm_keywords = [
            "tpm",
            "rate limit",
            "exceeded",
            "toomanyrequests",
            "serveroverload"
        ]
        return any(keyword in error_str for keyword in tpm_keywords)

    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        delay = min(self.base_delay * (self.multiplier**attempt), self.max_delay)
        logger.info(f"TPM限制错误，等待 {delay:.2f} 秒后重试")
        return input_data, delay

    def get_error_context(self, error: Exception, attempt: int) -> str:
        delay = min(self.base_delay * (self.multiplier**attempt), self.max_delay)
        return f"TPM限制错误，等待 {delay:.2f} 秒后重试（第{attempt}次处理）"


class ValidationErrorHandler(ErrorHandler):
    def can_handle(self, error: Exception) -> bool:
        return isinstance(error, ValidationError)

    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        return input_data, True

    def get_error_context(self, error: Exception, attempt: int) -> str:
        error_msg = str(error)
        return textwrap.dedent(
            f"""
            # 错误上下文 (第{attempt}次重试)

            ## 错误类型: ValidationError
            ## 错误信息: {error_msg}

            ## 请确保输出格式完全符合要求的JSON结构:
            - 检查所有必需字段是否存在
            - 确保字段类型正确（字符串、数字、布尔值等）
            - 检查枚举值是否在允许的范围内
            - 确保所有字符串都使用双引号

            请重新生成符合要求的输出。
            """
        ).strip()


class ParserErrorHandler(ErrorHandler):
    def can_handle(self, error: Exception) -> bool:
        return isinstance(error, OutputParserException)

    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        return input_data, True

    def get_error_context(self, error: Exception, attempt: int) -> str:
        error_msg = str(error)
        return textwrap.dedent(
            f"""
            # 错误上下文 (第{attempt}次重试)

            ## 错误类型: OutputParserException
            ## 错误信息: {error_msg}

            ## 请确保输出是有效的JSON格式:
            - 检查引号是否正确配对
            - 避免在字符串中使用未转义的特殊字符
            - 确保没有多余的逗号或括号
            - 数字不要加引号

            请重新生成有效的JSON输出。
            """
        ).strip()


class NetworkErrorHandler(ErrorHandler):
    def can_handle(self, error: Exception) -> bool:
        error_msg = str(error).lower()
        network_keywords = [
            "connection",
            "timeout",
            "time out",
            "timed out",
            "network",
            "refused",
            "unreachable",
            "pooltimeout",
            "socket",
            "ssl",
            "certificate",
            "handshake",
            "rate limit",
            "quota",
            "api key",
            "authentication",
            "authorization",
            "stream error",
            "internal_error",
            "received from peer",
            "server error",
            "upstream",
        ]
        return any(keyword in error_msg for keyword in network_keywords)

    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        return input_data, True

    def get_error_context(self, error: Exception, attempt: int) -> str:
        error_msg = str(error)
        return textwrap.dedent(
            f"""
            # 错误上下文 (第{attempt}次重试)

            ## 错误类型: NetworkError
            ## 错误信息: {error_msg}

            网络连接出现问题，请重新尝试生成输出。
            """
        ).strip()
