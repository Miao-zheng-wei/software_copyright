"""
软著生成配置
Copyright Generation Configuration
"""

from typing import Any
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field


class CopyrightConfiguration(BaseModel):
    """软著生成配置"""

    # 模型配置
    coordinator_model: str = Field(default="fast", description="协调器模型")
    prd_model: str = Field(default="reasoning", description="PRD 生成模型")
    plan_model: str = Field(default="reasoning", description="计划生成模型")
    user_manual_model: str = Field(default="writer", description="用户手册生成模型")
    code_doc_model: str = Field(default="writer", description="代码手册生成模型")
    tech_spec_model: str = Field(default="writer", description="技术规格生成模型")

    # 信息收集配置
    required_fields: list[str] = Field(
        default=[
            "software_name",
            "version",
            "development_unit",
            "developer",
            "completion_date"
        ],
        description="必填字段"
    )

    # 模板配置
    default_template: str = Field(default="standard", description="默认模板")
    custom_templates_dir: str = Field(default="./templates", description="自定义模板目录")

    @classmethod
    def from_runnable_config(cls, config: RunnableConfig) -> "CopyrightConfiguration":
        """从 RunnableConfig 创建配置实例"""
        configurable = config.get("configurable", {})
        return cls(**configurable)