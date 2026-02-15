"""
工具函数
Utility Functions
"""

import uuid
from typing import List
from src.agents.copyright.state import SoftwareBasicInfo


def generate_id() -> str:
    """
    生成唯一 ID

    Returns:
        唯一 ID 字符串
    """
    return str(uuid.uuid4())[:8]


def check_completeness(info: SoftwareBasicInfo, required_fields: List[str]) -> List[str]:
    """
    检查信息完整性

    Args:
        info: 软件基本信息
        required_fields: 必填字段列表

    Returns:
        缺失字段列表
    """
    missing = []
    for field in required_fields:
        value = getattr(info, field, None)
        if value is None or value == "":
            missing.append(field)
    return missing


def load_template_file(template_path: str) -> str:
    """
    加载模板文件

    Args:
        template_path: 模板文件路径

    Returns:
        模板内容
    """
    from pathlib import Path

    template_file = Path(template_path)
    if not template_file.exists():
        raise FileNotFoundError(f"Template file not found: {template_path}")

    return template_file.read_text(encoding="utf-8")