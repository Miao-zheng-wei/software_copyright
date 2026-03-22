import random
import string
from typing import Optional


class IDGenerator:
    CHARSETS = {
        "alphanumeric": string.ascii_letters + string.digits,
        "alphanumeric_lower": string.ascii_lowercase + string.digits,
        "alphanumeric_upper": string.ascii_uppercase + string.digits,
        "letters": string.ascii_letters,
        "digits": string.digits,
        "hex": string.hexdigits.lower(),
        "base64": string.ascii_letters + string.digits + "+/",
        "url_safe": string.ascii_letters + string.digits + "-_",
    }

    def __init__(self, charset="alphanumeric", length: int = 12):
        self.charset = charset
        self.length = length
        self._validate_charset()

    def _validate_charset(self):
        if self.charset not in self.CHARSETS.keys():
            raise ValueError(
                f"无效的字符集：{self.charset}. 可用的字符集如下：{list(self.CHARSETS.keys())}"
            )

    def generate(self) -> str:
        chars = self.CHARSETS[self.charset]
        return "".join(random.choice(chars) for _ in range(self.length))

    def generate_batch(self, count: int) -> list[str]:
        return [self.generate() for _ in range(count)]

    def check_unique(self, existing_ids: set[str], max_attempts: int = 1000) -> str:
        for _ in range(max_attempts):
            new_id = self.generate()
            if new_id not in existing_ids:
                return new_id
        raise RuntimeError(f"无法在{max_attempts}次尝试内生成唯一ID")

    def set_charset(self, charset: str):
        self.charset = charset
        self._validate_charset()

    def set_length(self, length: int):
        if length <= 0:
            raise ValueError("ID长度必须大于0")
        self.length = length


default_generator = IDGenerator("alphanumeric", 12)
short_generator = IDGenerator("alphanumeric", 8)
long_generator = IDGenerator("alphanumeric", 16)
url_safe_generator = IDGenerator("url_safe", 12)
hex_generator = IDGenerator("hex", 12)


def generate_id(length: int = 12, charset: str = "alphanumeric") -> str:
    generator = IDGenerator(charset, length)
    return generator.generate()


def generate_short_id() -> str:
    return short_generator.generate()


def generate_default_id() -> str:
    return default_generator.generate()


def generate_long_id() -> str:
    return long_generator.generate()


def generate_url_safe_id() -> str:
    return url_safe_generator.generate()


def generate_hex_id() -> str:
    return hex_generator.generate()
