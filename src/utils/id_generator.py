import random
import string
from typing import Optional

class IDGenerator:
    """
    id 标记生成器
    """
    CHARSETS = {
        "alphanumeric": string.ascii_letters + string.digits,  # 字母+数字
        "alphanumeric_lower": string.ascii_lowercase + string.digits,  # 小写字母+数字
        "alphanumeric_upper": string.ascii_uppercase + string.digits,  # 大写字母+数字
        "letters": string.ascii_letters,  # 仅字母
        "digits": string.digits,  # 仅数字
        "hex": string.hexdigits.lower(),  # 十六进制字符
        "base64": string.ascii_letters + string.digits + "+/",  # Base64字符集
        "url_safe": string.ascii_letters + string.digits + "-_",  # URL安全字符
    }

    def __init__(self, charset="alphanumeric", length: int = 12):
        """
        初始化ID生成器

        Args:
            charset: 字符集名称，默认为'alphanumeric'
            length: ID长度，默认为12
        """
        self.charset = charset
        self.length = length
        self._validate_charset()

    def _validate_charset(self):
        """验证字符集是否有效"""
        if self.charset not in self.CHARSETS.keys():
            raise  ValueError(
                f"无效的字符集：{self.charset}. 可用的字符集如下：{list(self.CHARSETS.keys())}"
            )

    def generate(self) -> str:
        """
        生成一个随机ID

        Returns:
            生成的随机字符串ID
        """
        chars = self.CHARSETS[self.charset]
        return "".join(random.choice(chars) for _ in range(self.length))

    def generate_batch(self, count: int) -> list[str]:
        """
        批量生成随机ID

        Args:
            count: 生成数量

        Returns:
            生成的ID列表
        """
        return [self.generate() for _ in range(count)]

    def check_unique(self,existing_ids: set[str], max_attempts: int = 1000) -> str:
        """
        生成唯一的随机ID

        Args:
            existing_ids: 已存在的ID集合
            max_attempts: 最大尝试次数

        Returns:
            唯一的随机ID

        Raises:
            RuntimeError: 当无法生成唯一ID时
        """
        for _ in range(max_attempts):
            new_id = self.generate()
            if new_id not in existing_ids:
                return new_id

        raise RuntimeError(f"无法在{max_attempts}次尝试内生成唯一ID")

    def set_charset(self, charset: str):
        """设置字符集"""
        self.charset = charset
        self._validate_charset()

    def set_length(self, length: int):
        """设置ID长度"""
        if length <= 0:
            raise ValueError("ID长度必须大于0")
        self.length = length

# 预配置的ID生成器实例
# 默认配置：12位小写字母+数字，适合大多数场景
default_generator = IDGenerator("alphanumeric", 12)

# 短ID配置：8位小写字母+数字，适合需要更短ID的场景
short_generator = IDGenerator("alphanumeric", 8)

# 长ID配置：16位小写字母+数字，适合需要更长ID的场景
long_generator = IDGenerator("alphanumeric", 16)

# URL安全配置：12位URL安全字符
url_safe_generator = IDGenerator("url_safe", 12)

# 十六进制配置：12位十六进制字符
hex_generator = IDGenerator("hex", 12)

def generate_id(length: int = 12, charset: str = "alphanumeric") -> str:
    """
    快速生成随机ID的便捷函数

    Args:
        length: ID长度，默认为12
        charset: 字符集名称，默认为'alphanumeric'

    Returns:
        生成的随机字符串ID
    """
    generator = IDGenerator(charset, length)
    return generator.generate()


def generate_short_id() -> str:
    """
    生成短ID（8位）

    Returns:
        8位随机字符串ID
    """
    return short_generator.generate()


def generate_default_id() -> str:
    """
    生成默认长度ID（12位）

    Returns:
        12位随机字符串ID
    """
    return default_generator.generate()


def generate_long_id() -> str:
    """
    生成长ID（16位）

    Returns:
        16位随机字符串ID
    """
    return long_generator.generate()


def generate_url_safe_id() -> str:
    """
    生成URL安全的ID

    Returns:
        URL安全的随机字符串ID
    """
    return url_safe_generator.generate()


def generate_hex_id() -> str:
    """
    生成十六进制ID

    Returns:
        十六进制随机字符串ID
    """
    return hex_generator.generate()

# 示例用法
if __name__ == "__main__":
    # 基本用法
    print("随机ID:", generate_id())
    print("默认ID:", generate_default_id())
    print("短ID:", generate_short_id())
    print("长ID:", generate_long_id())
    print("URL安全ID:", generate_url_safe_id())
    print("十六进制ID:", generate_hex_id())

    # 自定义配置
    print("自定义ID:", generate_id(10, "alphanumeric"))

    # 使用生成器类
    generator = IDGenerator("alphanumeric", 8)
    print("批量生成:", generator.generate_batch(5))

    # 生成唯一ID
    existing = {"abc12345", "def67890"}
    print("唯一ID:", generator.check_unique(existing))

