from typing import Annotated, Dict, TypedDict, List, Optional
from langchain_core.messages import BaseMessage
from langgraph.graph import add_messages
from pydantic import BaseModel, Field


class ImageDefinition(BaseModel):
    id: str = Field(..., description="图片占位符ID，如 {IMG_1}")
    description: str = Field(..., description="该标记位置对应的截图内容描述")


class HtmlPlanStep(BaseModel):
    step: str = Field(..., description="该步骤的区块/功能名称")
    description: str = Field(..., description="诩述该步骤的画面内容、交互功能和数据要求")
    skeleton: str = Field(..., description="该步骤对应的 HTML 骨架代码，包含 div id/class 和注释占位符")


class HtmlPlan(BaseModel):
    title: str = Field(..., description="原型项目标题")
    design_system: str = Field(..., description="风格规范：colors、font、spacing、component风格简述")
    global_skeleton: str = Field(..., description="全局 HTML 骨架，包含 head/body外框及每个步骤的占位符 <!-- STEP_N_CONTENT -->")
    steps: List[HtmlPlanStep] = Field(..., description="每个独立应填充的功能区块")


class ManualStructuredOutput(BaseModel):
    manual_content: str = Field(..., description="包含 {IMG_n} 占位符的完整 Markdown 使用说明书文本")
    image_definitions: List[ImageDefinition] = Field(..., description="说明书中所有图片占位符及其对应描述的列表")


class ManualInputState(TypedDict):
    prd_content: str
    messages: Annotated[list[BaseMessage], add_messages]


class ManualOutputState(TypedDict):
    manual_content: str
    img_description: str
    img_descriptions: list[str]
    static_html: str
    manual_final: str
    uploaded_images: Dict[str, str]
    html_plan: Optional[dict]   # 存储 HtmlPlan 的 JSON 序列化结果
    html_file_id: str


class ManualState(ManualInputState, ManualOutputState):
    manual_edit_feedback: str = ""
