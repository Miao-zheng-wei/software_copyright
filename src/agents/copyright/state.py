"""
软著生成状态定义
Copyright Generation State Definitions
"""

from typing import Annotated, Any, Optional, List, Dict
from langgraph.graph import MessagesState, add_messages
from pydantic import BaseModel, Field
import uuid


class SoftwareBasicInfo(BaseModel):
    """软件基本信息"""
    software_name: str = Field(description="软件名称")
    version: str = Field(default="1.0", description="版本号")
    development_unit: str = Field(description="开发单位")
    developer: str = Field(description="开发者")
    completion_date: str = Field(description="完成日期")
    copyright_owner: Optional[str] = Field(default=None, description="著作权人")
    software_purpose: Optional[str] = Field(default="", description="软件用途")
    target_users: Optional[List[str]] = Field(default_factory=list, description="目标用户")
    core_features: Optional[List[str]] = Field(default_factory=list, description="核心功能")


class PRD(BaseModel):
    """产品需求文档 - 作为后续生成的行动指导"""
    # 基本信息
    software_name: str = Field(description="软件名称")
    version: str = Field(description="版本号")
    purpose: str = Field(description="软件目的")

    # 功能描述（供各智能体使用）
    core_features: List[str] = Field(description="核心功能列表")
    feature_details: List[Dict] = Field(description="功能详情")
    target_users: List[str] = Field(description="目标用户")

    # 技术信息（供代码手册使用）
    technical_stack: List[str] = Field(description="技术栈")
    architecture: str = Field(description="系统架构")

    # 约束条件
    constraints: List[str] = Field(default_factory=list, description="约束条件")


class Task(BaseModel):
    """任务定义"""
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8], description="任务ID")
    agent_type: str = Field(description="智能体类型: user_manual | code_doc | tech_spec")
    title: str = Field(description="任务标题")
    description: str = Field(description="任务描述")


class TasksList(BaseModel):
    """任务列表"""
    tasks: List[Task] = Field(description="任务列表")


class UserFeedback(BaseModel):
    """用户反馈"""
    action: str = Field(description="操作类型: CONFIRM | EDIT")
    data: Dict = Field(default_factory=dict, description="操作数据")


class CopyrightState(MessagesState):
    """软著生成主状态（继承 MessagesState）"""

    # Coordinator 输出
    collected_info: Dict = Field(default_factory=dict, description="收集到的完整信息")
    info_complete: bool = False

    # Planner 输出
    prd: Optional[PRD] = None
    tasks: List[Task] = Field(default_factory=list)

    # 智能体结果
    task_results: Dict[str, str] = Field(default_factory=dict)

    # 最终文档
    final_document: Optional[str] = None

    # 语言设置
    language: str = "zh_CN"