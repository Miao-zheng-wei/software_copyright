"""
LLM错误处理器模块

提供各种错误处理策略，用于处理LLM调用过程中可能出现的各种错误
"""

import textwrap
from abc import ABC, abstractmethod
from typing import Any, List

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import ValidationError

from src.extensions.logger import Logger

logger = Logger(__name__)


class ErrorHandler(ABC):
    """错误处理策略基类"""

    @abstractmethod
    def can_handle(self, error: Exception) -> bool:
        """判断是否能处理该错误"""
        pass

    @abstractmethod
    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        """
        处理错误

        Returns:
            tuple: (处理后的输入数据, 是否消耗重试次数)
        """
        pass

    @abstractmethod
    def get_error_context(self, error: Exception, attempt: int) -> str:
        """获取错误上下文消息"""
        pass


class InputLengthErrorHandler(ErrorHandler):
    """输入长度超长错误处理器"""

    def can_handle(self, error: Exception) -> bool:
        """检查是否为输入长度超长错误"""
        error_str = str(error).lower()
        return (
            "input length" in error_str
            and "exceeds the maximum length" in error_str
            and "invalid parameter" in error_str
        )

    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        """截断输入内容，删除中间1/3，保留前1/3和后1/3"""
        if isinstance(input_data, list) and all(
            isinstance(msg, BaseMessage) for msg in input_data
        ):
            # 处理消息列表
            return self._truncate_messages(input_data), False  # 不消耗重试次数
        elif isinstance(input_data, str):
            # 处理字符串输入
            return self._truncate_string(input_data), False
        else:
            return input_data, True  # 无法处理，消耗重试次数

    def _truncate_messages(self, messages: List[BaseMessage]) -> List[BaseMessage]:
        """截断消息列表，按字数尽可能保留多的有效信息"""
        if len(messages) == 1:
            return [
                type(messages[0])(content=self._truncate_string(messages[0].content))
            ]

        # 计算所有消息的总字数
        total_chars = sum(
            (
                len(msg.content)
                if hasattr(msg, "content") and isinstance(msg.content, str)
                else 0
            )
            for msg in messages
        )

        if total_chars <= 1000:  # 总字数不多，不需要截断
            return messages

        # 目标字数：保留2/3的内容
        target_chars = int(total_chars * 2 / 3)

        # 分配字数：前40%，后60%（后面的消息通常更重要）
        front_chars = int(target_chars * 0.4)
        back_chars = target_chars - front_chars

        result_messages = []
        current_chars = 0

        # 从前向后添加消息，直到达到前40%的字数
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
                # 如果加上这条消息会超出限制，截断这条消息
                remaining_chars = front_chars - current_chars
                truncated_content = self._truncate_string_to_length(
                    msg.content, remaining_chars, from_end=True
                )
                truncated_msg = type(msg)(content=truncated_content)
                front_messages.append(truncated_msg)
                break

        # 从后向前添加消息，直到达到后60%的字数
        back_messages = []
        back_current_chars = 0
        for msg in reversed(messages):
            # 避免重复添加已经在front_messages中的消息
            if msg in front_messages:
                continue

            msg_chars = (
                len(msg.content)
                if hasattr(msg, "content") and isinstance(msg.content, str)
                else 0
            )

            if back_current_chars + msg_chars <= back_chars:
                back_messages.insert(0, msg)  # 保持原有顺序
                back_current_chars += msg_chars
            else:
                # 如果加上这条消息会超出限制，截断这条消息
                remaining_chars = back_chars - back_current_chars
                truncated_content = self._truncate_string_to_length(
                    msg.content, remaining_chars, from_end=False
                )
                truncated_msg = type(msg)(content=truncated_content)
                back_messages.insert(0, truncated_msg)
                break

        # 合并结果
        result_messages = front_messages.copy()

        # 添加截断提示（如果有消息被截断）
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
        """按指定长度截断字符串"""
        if len(text) <= max_length:
            return text

        if from_end:
            # 从末尾截断，保留开头
            truncated_text = text[: max_length - 20] + "\n\n[内容已截断]"
        else:
            # 从开头截断，保留末尾
            truncated_text = "[内容已截断]\n\n" + text[-(max_length - 20) :]

        return truncated_text

    def _truncate_string(self, text: str) -> str:
        """截断字符串，删除中间1/3内容"""
        if len(text) <= 100:  # 太短不需要截断
            return text

        # 计算前1/3和后1/3的长度
        total_len = len(text)
        front_len = total_len // 3
        back_len = total_len // 3

        # 保留前1/3和后1/3
        front_part = text[:front_len]
        back_part = text[-back_len:] if back_len > 0 else ""

        # 添加截断提示
        truncated_text = f"{front_part}\n\n[内容已截断]\n\n{back_part}"

        logger.info(
            f"输入长度超长，已截断内容。原长度: {total_len}, 截断后长度: {len(truncated_text)}"
        )
        return truncated_text

    def get_error_context(self, error: Exception, attempt: int) -> str:
        return f"输入长度超长，已自动截断内容（第{attempt}次处理）"


class RateLimitErrorHandler(ErrorHandler):
    """请求限制错误处理器"""

    def __init__(
        self, base_delay: float = 1.0, multiplier: float = 2.0, max_delay: float = 60.0
    ):
        """
        Args:
            base_delay: 基础延迟时间
            multiplier: 延迟倍数
            max_delay: 最大延迟时间
        """
        self.base_delay = base_delay
        self.multiplier = multiplier
        self.max_delay = max_delay

    def can_handle(self, error: Exception) -> bool:
        """检查是否为TPM限制错误"""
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
        """增长等待时间"""
        # 计算延迟时间：base_delay * (multiplier ^ attempt)
        delay = min(self.base_delay * (self.multiplier**attempt), self.max_delay)

        logger.info(f"TPM限制错误，等待 {delay:.2f} 秒后重试")

        # 这里不直接sleep，而是返回延迟时间，由调用者处理
        return input_data, delay

    def get_error_context(self, error: Exception, attempt: int) -> str:
        delay = min(self.base_delay * (self.multiplier**attempt), self.max_delay)
        return f"TPM限制错误，等待 {delay:.2f} 秒后重试（第{attempt}次处理）"


class ValidationErrorHandler(ErrorHandler):
    """Pydantic验证错误处理器"""

    def can_handle(self, error: Exception) -> bool:
        """检查是否为Pydantic验证错误"""
        return isinstance(error, ValidationError)

    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        """添加错误上下文"""
        return input_data, True  # 消耗重试次数

    def get_error_context(self, error: Exception, attempt: int) -> str:
        """创建Pydantic验证错误的上下文"""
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
    """JSON解析错误处理器"""

    def can_handle(self, error: Exception) -> bool:
        """检查是否为JSON解析错误"""
        return isinstance(error, OutputParserException)

    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        """添加错误上下文"""
        return input_data, True  # 消耗重试次数

    def get_error_context(self, error: Exception, attempt: int) -> str:
        """创建JSON解析错误的上下文"""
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
    """网络相关错误处理器"""

    def can_handle(self, error: Exception) -> bool:
        """检查是否为网络相关错误"""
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
        ]
        return any(keyword in error_msg for keyword in network_keywords)

    def handle_error(
        self, error: Exception, input_data: Any, attempt: int
    ) -> tuple[Any, bool]:
        """添加错误上下文"""
        return input_data, True  # 消耗重试次数

    def get_error_context(self, error: Exception, attempt: int) -> str:
        """创建网络错误的上下文"""
        error_msg = str(error)
        return textwrap.dedent(
            f"""
            # 错误上下文 (第{attempt}次重试)

            ## 错误类型: NetworkError
            ## 错误信息: {error_msg}

            网络连接出现问题，请重新尝试生成输出。
            """
        ).strip()
