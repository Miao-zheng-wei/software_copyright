from typing import Optional
from datetime import datetime, timezone, timedelta

def utc_now() -> datetime:
    """
    获取UTC时区的当前时间
    替代 datetime.now() 的时区感知版本

    Returns:
        带UTC时区信息的datetime对象
    """
    return datetime.now(timezone.utc)\

def format_datetime(dt: Optional[datetime], fmt: str = "%Y-%m-%d %H-%M-%S") -> str:
    """
    格式化时间，确保时区一致性

    Args:
        dt: 时间对象
        fmt: 格式化字符串

    Returns:
        格式化后的时间字符串
    """
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    return dt.strftime(fmt)

def to_utc(dt: datetime) -> datetime:
    """
    将时间转换为UTC时区

    Args:
        dt: 要转换的时间对象

    Returns:
        UTC时区的时间对象
    """
    if dt.tzinfo is None:
        # 如果没有时区信息，假设为UTC
        dt = dt.replace(tzinfo=timezone.utc)
    elif dt.tzinfo != timezone.utc:
        # 转换为UTC
        dt = dt.astimezone(timezone.utc)

    return dt


def get_today_str() -> str:
    """
    获取当前UTC日期的格式化字符串
    用于提示词和输出显示

    Returns:
        格式化的日期字符串，如 'Mon Jan 15, 2024'
    """
    now = utc_now()
    return f"{now:%a} {now:%b} {now.day}, {now:%Y}"