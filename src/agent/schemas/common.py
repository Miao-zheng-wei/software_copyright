"""Common schemas for software copyright system."""

from pydantic import BaseModel, Field


class Step(BaseModel):
    """任务步骤"""
    title: str = Field(description="步骤标题")
    description: str = Field(description="步骤描述")
    task_type: str = Field(description="任务类型")