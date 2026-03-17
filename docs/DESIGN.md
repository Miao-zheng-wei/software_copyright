# 软著生成助手项目设计文档

## 一、项目概述

### 1.1 项目背景

本项目旨在构建一个基于 LangGraph 的智能软著（软件著作权）申请文档生成助手，自动化完成从需求收集到最终材料整理的全流程。系统通过多阶段工作流，生成符合中国《计算机软件著作权登记办法》要求的申请表、使用说明书和代码手册。

### 1.2 设计目标

- **自动化文档生成**：通过 LLM 驱动的多阶段工作流，自动生成完整的软著申请材料
- **流程规范化**：严格遵循软著申请的文档格式规范（字数、结构、技术要求等）
- **用户交互友好**：提供清晰的分步确认和反馈机制
- **可扩展架构**：基于 LangGraph 的模块化设计，支持后续功能扩展

### 1.3 技术栈

| 类别 | 技术选型 |
|------|---------|
| 工作流引擎 | LangGraph (StateGraph + Command) |
| LLM 集成 | LangChain + langchain-dev-utils (多模型支持) |
| 配置管理 | Pydantic Settings + YAML |
| 模板引擎 | Jinja2 |
| 日志系统 | 自定义 Logger |
| 状态管理 | TypedDict + MessagesState |
| 文档处理 | python-docx |

---

## 二、架构设计

### 2.1 整体架构

```
┌─────────────────────────────────────────────────────────────────┐
│                      用户交互层                                 │
│              (WebSocket / HTTP API)                             │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                   软著生成 Agent (LangGraph)                  │
├─────────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌─────────────┐                                            │
│  │ Coordinator │◀───── 多轮对话收集完整信息 (2-3次)            │
│  │   Node      │                                            │
│  └─────┬───────┘                                            │
│        │ 信息完整？                                            │
│        │ 是                                                    │
│        ▼                                                      │
│  handoff_to_planner()                                          │
│        │                                                      │
│        ▼                                                      │
│  ┌──────────────────┐                                        │
│  │   PRD Subgraph  │                                        │
│  │  ┌─────────────┐ │                                        │
│  │  │  PRD Gen    │ │                                        │
│  │  └──────┬──────┘ │                                        │
│  │         │        │                                        │
│  │         ▼        │                                        │
│  │  ┌─────────────┐ │                                        │
│  │  │ PRD Feedback │ │ ◀─── 用户确认/修改循环               │
│  │  └─────────────┘ │                                        │
│  └────────┬─────────┘                                        │
│           │                                                  │
│           ▼                                                  │
│  ┌──────────────────┐                                        │
│  │  Manual Subgraph│ ────── 使用说明书生成                  │
│  │  ┌─────────────┐ │                                        │
│  │  │Manual Gen   │ │                                        │
│  │  └──────┬──────┘ │                                        │
│  │         │        │                                        │
│  │         ▼        │                                        │
│  │  ┌─────────────┐ │                                        │
│  │  │Manual Feedbk │ │ ◀─── 用户确认/修改循环               │
│  │  └─────────────┘ │                                        │
│  │         │        │                                        │
│  │         ▼        │                                        │
│  │  ┌─────────────┐ │                                        │
│  │  │Img Desc Gen │ │                                        │
│  │  └──────┬──────┘ │                                        │
│  │         │        │                                        │
│  │         ▼        │                                        │
│  │  ┌─────────────┐ │                                        │
│  │  │HTML Gen     │ │                                        │
│  │  └─────────────┘ │                                        │
│  └────────┬─────────┘                                        │
│           │                                                  │
│           ▼                                                  │
│  ┌──────────────────┐                                        │
│  │   Code Subgraph │ ────── 代码文档生成                    │
│  │  ┌─────────────┐ │                                        │
│  │  │  Code Gen   │ │                                        │
│  │  └──────┬──────┘ │                                        │
│  │         │        │                                        │
│  │         ▼        │                                        │
│  │  ┌─────────────┐ │                                        │
│  │  │ Code Feedbk │ │ ◀─── 用户确认/修改循环               │
│  │  └─────────────┘ │                                        │
│  │         │        │                                        │
│  │         ▼        │                                        │
│  │  ┌─────────────┐ │                                        │
│  │  │Readme Gen  │ │                                        │
│  │  └─────────────┘ │                                        │
│  └────────┬─────────┘                                        │
│           │                                                  │
│           ▼                                                  │
│  ┌──────────────────┐                                        │
│  │ Archive Subgraph │ ────── 材料整理                      │
│  │  ┌─────────────┐ │                                        │
│  │  │ App Form    │ │                                        │
│  │  └─────────────┘ │                                        │
│  │  ┌─────────────┐ │                                        │
│  │  │ Code Manual  │ │                                        │
│  │  └─────────────┘ │                                        │
│  │  ┌─────────────┐ │                                        │
│  │  │ Use Manual  │ │                                        │
│  │  └─────────────┘ │                                        │
│  └────────┬─────────┘                                        │
│           │                                                  │
│           ▼                                                  │
│  ┌─────────────┐                                            │
│  │     END     │                                            │
│  └─────────────┘                                            │
│                                                               │
└─────────────────────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                      基础服务层                               │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐                │
│  │LLM Provider│ │Template  │ │  Logger  │                │
│  └──────────┘  └──────────┘  └──────────┘                │
│  ┌────────────────────┐                                    │
│  │ DocTemplate Loader │ ──── Word模板处理                  │
│  └────────────────────┘                                    │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 工作流程

#### 阶段1：意图确认（Coordinator - 多轮对话）

```
用户输入第1次
    ↓
Coordinator 分析 → 信息不完整 → 提问收集信息 (MSG_CHUNK)
    ↓
用户输入第2次
    ↓
Coordinator 分析 → 信息不完整 → 继续提问
    ↓
...
    ↓
用户输入第N次
    ↓
Coordinator 分析 → 信息完整 → 调用 handoff_to_planner 工具
    ↓
进入 PRD 生成阶段
```

**必需收集的信息**：
- 软件全称（必须以软件/系统/平台/APP结尾）
- 版本号（通常为 V1.0）
- 项目功能
- 主要的源码语言
- 软件分类（小程序/手机App/Web应用/桌面软件）
- 项目功能描述

**推荐收集的信息**：
- 技术栈细节
- 特殊要求
- 行业背景

**最多收集次数**：3次，超过3次默认剩余的信息是"全都要"

#### 阶段2：PRD生成与确认

```
software_requirement → prd_generate → PRD初稿
                                     ↓
                              prd_human_feedback → 用户确认/修改
                                     ↓
                              (循环) prd_generate → 直到用户确认为最终版
                                                           ↓
                                                     PRD确认（最终稿）
```

#### 阶段3：使用说明书生成

```
PRD确认 → manual_generate → 生成 manual.md（含[IMAGE_MASK]）
                                    ↓
                             manual_human_feedback → 用户确认/修改
                                    ↓
                             (循环) manual_generate → 直到用户确认
                                                         ↓
                                            manual_html_generate → static-example.html
                                                         ↓
                                            用户打开HTML预览是否满足要求
                                                         ↓
                                      用户确认满足 → manual_img_upload_node
                                                         ↓
                                      正则替换[IMAGE_MASK] → 最终manual.md
```

**生成内容**：
- `manual.md` - 使用说明书正文（4000-5000字，含 [IMAGE_MASK] 标记）
  - 需求分析
  - 技术背景（700-800字）
  - 功能模块（含 [IMAGE_MASK] 标记）
- `static-example.html` - 静态样例网页（用户可打开预览）
- `manual_final.md` - 最终版使用说明书（[IMAGE_MASK] 被用户上传的图片替换）

**生成方式**：
1. manual_generate：生成 manual.md（含 [IMAGE_MASK] 标记）
2. manual_human_feedback：用户确认/修改循环
3. manual_html_generate：根据图片描述生成静态网页，供用户预览
4. manual_img_upload_node：弹出图片上传表单
   - 表单组成：IMG1：上传图片按钮，IMG2：上传图片按钮...
   - 用户上传对应的截图图片
5. 使用正则替换 [IMAGE_MASK] 标记为实际的图片引用，生成最终 manual.md

**格式规范**：
- 使用三个固定主标题：一、需求分析；二、技术背景；三、功能模块
- 技术背景使用具体技术名（700~800字）
- 在一个功能模块存在多个子功能时必须划分子模块章节
- 避免使用"我们""您"等人称代词
- 文段式叙述，使用严谨且书面化的语言
- [IMAGE_MASK] 标记必须独占一行

#### 阶段4：代码文档生成

```
plan → 代码框架规划
                                              ↓
                                     code_plan_feedback → 用户确认框架
                                              ↓
                                     code_generate → 生成完整源代码（3000行+）
                                              ↓
                                     code_human_feedback → 用户确认/修改
                                              ↓
                                     (循环) code_generate → 直到用户确认
                                                         ↓
                                            code_manual_generate → 生成代码手册
                                                         ↓
                                            进入 Archive 阶段
```

**生成方式**：
1. **code_plan** - 生成项目框架和功能分块计划
   - 模块物理划分清单（目录结构、文件命名、职责划分）
   - 前后端技术栈
   - 数据库模型设计
   - 核心功能实现规划

2. **code_plan_feedback** - 用户确认框架
   - 接受：进入代码生成
   - 修改：重新规划
   - 取消：结束

3. **code_generate** - 按照确认的 plan 生成完整源代码
   - 前后端分离，3000行+，比例50:50
   - 数据库驱动架构
   - 完整的 CRUD 操作

4. **code_manual_generate** - 根据完整项目代码截取内容生成代码手册
   - 提取前端代码生成 `frontend-code.md`
   - 提取后端代码生成 `backend-code.md`
   - 生成 `README.md`

**生成内容**：
- 完整源代码（按模块物理划分清单保存）
- `frontend-code.md` - 前端代码文档
- `backend-code.md` - 后端代码文档
- `README.md` - 项目说明文档

#### 阶段5：材料整理

```
PRD + Manual + Code → archive_node → 生成最终材料
                                             ↓
                                   填写申请表（python-docx）
                                             ↓
                                   复制代码手册模板
                                             ↓
                                   复制使用手册模板
                                             ↓
                                   保存到 materials/ 目录
```

**生成材料**：
- `[软著名+V1.0+申请表].docx` - 软著申请表
- `[软著名+V1.0+代码手册模板].docx` - 代码手册模板
- `[软著名+V1.0+使用手册模板].docx` - 使用手册模板

### 2.3 状态管理架构

#### 主状态 (State)
```python
class State(MessagesState):
    # 消息管理（继承自MessagesState）
    coordinator_messages: Annotated[List[AnyMessage], add_messages]

    # 软著流程核心数据
    software_requirement: str          # 软件需求描述（完整）
    prd_content: Optional[str]         # 生成的PRD内容

    # 使用说明书数据
    manual_content: Optional[str]       # 使用说明书内容
    img_description: Optional[str]      # 图片描述
    static_html: Optional[str]         # 静态网页内容

    # 代码文档数据
    code_content: Optional[Dict]       # 代码内容
    readme_content: Optional[str]       # README内容

    # 最终材料
    application_form: Optional[str]     # 申请表路径
    code_manual: Optional[str]         # 代码手册路径
    use_manual: Optional[str]          # 使用手册路径
```

#### 子图状态设计

**PRD子图状态**：
```python
class PrdInputState(TypedDict):
    software_requirement: str
    messages: Annotated[list[BaseMessage], add_messages]

class PrdOutputState(TypedDict):
    prd_content: str

class PrdState(PrdInputState, PrdOutputState):
    prd_edit_feedback: str = ""
```

**Manual子图状态**：
```python
class ManualInputState(TypedDict):
    prd_content: str
    messages: Annotated[list[BaseMessage], add_messages]

class ManualOutputState(TypedDict):
    manual_content: str          # 使用说明书内容（含 [IMAGE_MASK]）
    static_html: str            # 静态网页内容
    uploaded_images: Dict[str, str]  # 用户上传的图片 {IMG1: "path/to/img1.png", ...}
    manual_final: str          # 最终版 manual.md（图片已替换）

class ManualState(ManualInputState, ManualOutputState):
    manual_edit_feedback: str = ""
```

**Code子图状态**：
```python
class CodeInputState(TypedDict):
    prd_content: str
    static_html: str  # 从Manual子图获取的前端静态代码
    messages: Annotated[list[BaseMessage], add_messages]

class CodeOutputState(TypedDict):
    code_plan: Dict             # 代码框架计划
    code_content: Dict          # 完整源代码
    readme_content: str         # README内容
    frontend_code: str          # 前端代码文档内容
    backend_code: str           # 后端代码文档内容

class CodeState(CodeInputState, CodeOutputState):
    code_edit_feedback: str = ""
```

**Archive子图状态**：
```python
class ArchiveInputState(TypedDict):
    prd_content: str
    manual_content: str
    img_description: str
    code_content: Dict
    readme_content: str

class ArchiveOutputState(TypedDict):
    application_form: str
    code_manual: str
    use_manual: str

class ArchiveState(ArchiveInputState, ArchiveOutputState):
    pass
```

### 2.4 路由控制（Command 模式）

#### Coordinator 节点路由

```python
async def coordinator_node(
    state: State, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["prd_generate", "__end__"]]:
    # 获取配置
    configurable = Configuration.from_runnable_config(config)
    llm = get_llm(configurable.coordinator_model).bind_tools([handoff_to_planner])

    # 构建对话上下文
    invoke_messages = apply_prompt_template("coordinator", coordinator_state, configurable)

    # 调用LLM
    response = await llm.ainvoke(invoke_messages)

    # 检查是否调用了 handoff_to_planner 工具
    if response.tool_calls:
        for tool_call in response.tool_calls:
            if tool_call["name"] == "handoff_to_planner":
                software_requirement = tool_call["args"].get("software_requirement", "")
                # 信息完整，进入PRD生成
                return Command(
                    update={"software_requirement": software_requirement},
                    goto="prd_generate"
                )

    # 没有调用工具，说明信息不完整，继续收集
    if content := response.content:
        writer({
            "event": EventType.MSG_CHUNK,
            "data": {"msg_id": generate_id(), "content": content},
        })
        return Command(goto="__end__")
```

#### PRD 反馈节点路由

```python
def prd_human_feedback_node(state: PrdState) -> Command:
    feedback = json.loads(interrupt("请确认PRD").content)
    action = feedback.get("action")

    if action == ResumeAction.ACCEPT:
        # 用户确认，进入Manual子图
        return Command(goto="manual_generate")
    elif action == ResumeAction.EDIT:
        return Command(
            update={"prd_edit_feedback": feedback.get("content")},
            goto="prd_generate"
        )
    elif action == ResumeAction.END:
        return Command(goto="__end__")
```

#### Manual 子图内路由

```python
async def manual_generate_node(
    state: ManualState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["manual_human_feedback"]]:
    # 生成使用说明书（含 [IMAGE_MASK]）
    manual_content = await generate_manual(state, config)

    return Command(
        update={"manual_content": manual_content},
        goto="manual_human_feedback"
    )

def manual_human_feedback_node(state: ManualState) -> Command:
    feedback = json.loads(interrupt("请确认使用说明书").content)
    action = feedback.get("action")

    if action == ResumeAction.ACCEPT:
        # 用户确认，生成静态网页
        return Command(goto="manual_html_generate")
    elif action == ResumeAction.EDIT:
        return Command(
            update={"manual_edit_feedback": feedback.get("content")},
            goto="manual_generate"
        )
    elif action == ResumeAction.END:
        return Command(goto="__end__")

async def manual_html_generate_node(
    state: ManualState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["manual_img_upload"]]:
    # 生成静态网页（用户可打开预览是否满足要求）
    static_html = await generate_static_html(state, config)

    # 发送静态网页供用户预览
    writer({
        "event": EventType.FILE,
        "data": {
            "msg_id": generate_id(),
            "content": static_html,
            "filename": "static-example.html",
        },
    })

    return Command(
        update={"static_html": static_html},
        goto="manual_img_upload"
    )

def manual_img_upload_node(state: ManualState) -> Command:
    # 等待用户上传图片（弹出表单：IMG1上传按钮，IMG2上传按钮...）
    upload_data = json.loads(interrupt("请上传功能截图图片").content)

    # uploaded_images 格式: {"IMG1": "path/to/img1.png", "IMG2": "path/to/img2.png", ...}
    uploaded_images = upload_data.get("images", {})

    # 正则替换 [IMAGE_MASK] 为实际图片引用
    manual_final = replace_image_masks(
        state.get("manual_content", ""),
        uploaded_images
    )

    # 保存最终版 manual.md
    save_manual(manual_final)

    return Command(
        update={
            "uploaded_images": uploaded_images,
            "manual_final": manual_final
        },
        goto="code_generate"  # 进入Code子图
    )

def replace_image_masks(manual_content: str, images: Dict[str, str]) -> str:
    """使用正则替换 [IMAGE_MASK] 为实际图片引用"""
    import re

    # 按顺序替换 [IMAGE_MASK]
    img_keys = sorted(images.keys())
    result = manual_content

    for i, key in enumerate(img_keys):
        # 查找第 i 个 [IMAGE_MASK] 标记
        pattern = r'\[IMAGE_MASK\]'
        matches = list(re.finditer(pattern, result))
        if i < len(matches):
            # 替换为图片 markdown 引用
            result = result[:matches[i].start()] + \
                     f'![{key}]({images[key]})' + \
                     result[matches[i].end():]

    return result
```

#### Code 子图内路由

```python
async def code_plan_node(
    state: CodeState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["code_plan_feedback"]]:
    # 生成代码框架计划
    code_plan = await generate_code_plan(state, config)

    # 发送计划供用户确认
    writer({
        "event": EventType.MSG_FORM,
        "data": {
            "msg_id": generate_id(),
            "content": code_plan,
            "type": "CodePlan",
        },
    })

    return Command(
        update={"code_plan": code_plan},
        goto="code_plan_feedback"
    )

def code_plan_feedback_node(state: CodeState) -> Command:
    feedback = json.loads(interrupt("请确认代码框架计划").content)
    action = feedback.get("action")

    if action == ResumeAction.ACCEPT:
        # 用户确认框架，生成完整代码
        return Command(goto="code_generate")
    elif action == ResumeAction.EDIT:
        return Command(
            update={"code_edit_feedback": feedback.get("content")},
            goto="code_plan"  # 重新规划
        )
    elif action == ResumeAction.END:
        return Command(goto="__end__")

async def code_generate_node(
    state: CodeState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["code_human_feedback"]]:
    # 按照确认的 plan 生成完整源代码（3000行+）
    code_content = await generate_code(state, config)

    # 保存完整源代码文件
    save_code_files(code_content, state.get("code_plan", {}))

    return Command(
        update={"code_content": code_content},
        goto="code_human_feedback"
    )

def code_human_feedback_node(state: CodeState) -> Command:
    feedback = json.loads(interrupt("请确认代码文档").content)
    action = feedback.get("action")

    if action == ResumeAction.ACCEPT:
        # 用户确认，生成代码手册
        return Command(goto="code_manual_generate")
    elif action == ResumeAction.EDIT:
        return Command(
            update={"code_edit_feedback": feedback.get("content")},
            goto="code_generate"
        )
    elif action == ResumeAction.END:
        return Command(goto="__end__")

async def code_manual_generate_node(
    state: CodeState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["archive_node"]]:
    # 根据完整项目代码截取内容生成代码手册
    frontend_code = extract_frontend_code(state.get("code_content", {}))
    backend_code = extract_backend_code(state.get("code_content", {}))
    readme_content = generate_readme(state.get("code_plan", {}))

    # 保存代码手册文档
    save_code_manuals(frontend_code, backend_code, readme_content)

    return Command(
        update={
            "frontend_code": frontend_code,
            "backend_code": backend_code,
            "readme_content": readme_content
        },
        goto="archive_node"  # 进入Archive子图
    )
```

#### Archive 子图内路由

```python
async def archive_node(
    state: ArchiveState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["__end__"]]:
    # 1. 填写申请表
    application_form = await fill_application_form(state, config)

    # 2. 复制代码手册模板
    code_manual = await copy_code_manual_template(state, config)

    # 3. 复制使用手册模板
    use_manual = await copy_use_manual_template(state, config)

    return Command(
        update={
            "application_form": application_form,
            "code_manual": code_manual,
            "use_manual": use_manual
        },
        goto="__end__"
    )
```

---

## 三、核心模块设计

### 3.1 模块结构

```
src/
├── agent/                    # 核心代理模块
│   ├── state.py             # 主状态定义
│   ├── nodes.py             # Coordinator节点
│   ├── config.py            # Agent配置类
│   ├── prd/               # PRD子图
│   │   ├── __init__.py
│   │   ├── state.py
│   │   └── nodes.py
│   ├── manual/             # 使用说明书子图
│   │   ├── __init__.py
│   │   ├── state.py
│   │   └── nodes.py
│   ├── code/               # 代码文档子图
│   │   ├── __init__.py
│   │   ├── state.py
│   │   └── nodes.py
│   ├── archive/            # 材料整理子图
│   │   ├── __init__.py
│   │   ├── state.py
│   │   └── nodes.py
│   ├── prompt/             # Prompt模板
│   │   ├── coordinator.md
│   │   ├── prd.md
│   │   ├── manual.md
│   │   ├── code.md
│   │   └── archive.md
│   └── schemas/           # 数据模型
│       ├── common.py
│       └── enums.py
├── config/                # 配置管理
│   ├── __init__.py
│   ├── app_config.py
│   └── extensions.py
├── extensions/            # 扩展服务
│   ├── logger.py
│   └── doc_template.py   # 文档模板处理
├── models/               # 模型服务
│   ├── llm_provider.py
│   └── model_loader.py
├── test/                 # 测试模块
│   ├── test_coordinator.py
│   ├── test_manual.py
│   └── test_code.py
└── utils/                # 工具类
    ├── datetime_utils.py
    ├── id_generator.py
    ├── llm_error_handler.py
    ├── retry.py
    └── docx_helper.py    # Word文档辅助函数
```

### 3.2 配置系统（Configuration）

```python
class Configuration(BaseSettings):
    # 模型配置
    coordinator_model: str = "fast"
    prd_model: str = "fast"
    manual_model: str = "fast"
    code_model: str = "fast"
    archive_model: str = "fast"

    # 路径配置
    output_base_dir: Path = Field(default=Path("./output"))
    template_dir: Path = Field(default=Path("./templates"))
    asset_dir: Path = Field(default=Path("./.claude/skills/software-copyright-design/asserts"))
```

### 3.3 文档模板处理

```python
class DocTemplateLoader:
    """加载和处理Word模板"""

    def __init__(self, template_dir: Path):
        self.template_dir = template_dir

    def load_template(self, template_name: str) -> Document:
        """加载Word模板"""
        template_path = self.template_dir / template_name
        return Document(str(template_path))

    def fill_application_form(
        self,
        template: Document,
        software_info: Dict
    ) -> Document:
        """填写申请表"""
        # 填写各项字段
        for paragraph in template.paragraphs:
            if "{{软件全称}}" in paragraph.text:
                paragraph.text = paragraph.text.replace(
                    "{{软件全称}}", software_info.get("name")
                )
            # ... 其他字段

        # 设置字体为宋体8号
        for paragraph in template.paragraphs:
            for run in paragraph.runs:
                run.font.name = '宋体'
                run.font.size = Pt(8)

        return template

    def save_document(self, document: Document, output_path: Path):
        """保存文档"""
        document.save(str(output_path))
```

---

## 四、数据流设计

### 4.1 事件流（StreamWriter）

```python
class EventType(str, Enum):
    MSG_CHUNK = "msg_chunk"
    MSG_USER = "msg_user"
    MSG_FORM = "msg_form"
    MSG_STEP = "msg_step"
    MSG_ERROR = "msg_error"
    FILE = "file"
    SESSION_STATUS = "session_status"
```

### 4.2 用户反馈流（ResumeAction）

```python
class ResumeAction(str, Enum):
    ACCEPT = "accept"
    EDIT = "edit"
    END = "end"
```

---

## 五、与软著生成 Skill 的映射

### 5.1 流程阶段映射

| Skill Step | LangGraph 实现 | 核心节点 | 说明 |
|-----------|---------------|----------|------|
| step1: confirm-intent | Coordinator Node | coordinator_node | 2-3轮对话收集完整信息 |
| step2: generate-prd | PRD Subgraph | prd_generate + prd_human_feedback | 生成PRD并确认 |
| step3: generate-manual | Manual Subgraph | manual_generate + manual_human_feedback + img_generate + html_generate | 生成使用说明书 |
| step4: generate-code | Code Subgraph | code_generate + code_human_feedback + readme_generate | 生成代码文档 |
| step5: documents-archive | Archive Subgraph | archive_node | 填写申请表，整理材料 |

### 5.2 文档生成映射

```python
# 生成的文件结构
[项目名-版本号]/
├── prepare/
│   └── prepare.md        # 意图确认信息
├── prd/
│   └── prd.md           # 产品需求文档
├── manual/
│   ├── manual.md         # 使用说明书（4000-5000字）
│   ├── imgdescription.md # 图片描述
│   └── static-example.html
├── code/
│   ├── (完整源代码)       # 3000行+
│   ├── frontend-code.md
│   ├── backend-code.md
│   └── README.md
└── materials/
    ├── [软著名+V1.0+申请表].docx
    ├── [软著名+V1.0+代码手册模板].docx
    └── [软著名+V1.0+使用手册模板].docx
```

---

## 六、与 DeepResearch 设计思路的借鉴

### 6.1 借鉴的设计模式

| DeepResearch 特性 | 软著助手应用 |
|------------------|-------------|
| Coordinator 路由判断 | 多轮对话收集完整信息后handoff |
| 子图状态隔离 | 各子图使用独立的 State |
| Command 路由模式 | 清晰的 goto 路由控制 |
| 事件驱动流 | 统一的 EventType 和 Writer 机制 |
| 配置分层管理 | 不同阶段使用不同模型 |
| Jinja2 模板引擎 | Prompt 模板化渲染 |

### 6.2 差异化设计

| 方面 | DeepResearch | 软著助手 |
|------|--------------|----------|
| 执行模式 | 并行研究（Send API） | 串行执行（用户交互密集） |
| 中断使用 | human_feedback 确认计划 | 多阶段用户确认 |
| 文件生成 | PDF 报告 | 多格式（MD, HTML, DOCX） |
| 流程控制 | 研究循环补充 | 确认循环修改 |
| 任务分发 | Planner + Send API | 顺序执行各子图 |

---

## 七、待实现功能规划

### 7.1 短期目标（当前进度）

- [x] Coordinator 路由节点
- [x] PRD 生成子图
- [x] 配置系统
- [x] LLM 提供者
- [x] Prompt 模板引擎
- [x] 事件流机制

### 7.2 中期目标

- [ ] Manual 子图实现
  - 使用说明书生成（4000-5000字）
  - 图片描述生成
  - 静态网页生成
- [ ] Code 子图实现
  - 完整源代码生成（3000行+）
  - 前后端代码比例 50:50
  - README 生成

### 7.3 长期目标

- [ ] Archive 子图实现
  - 申请表填写（python-docx）
  - 材料整理
- [ ] 会话管理
  - 状态持久化
  - 断点恢复

---

## 八、开发规范

### 8.1 代码风格

- 使用类型注解
- 异步优先
- Pydantic 数据模型验证
- Jinja2 模板分离

### 8.2 日志规范

```python
from src.extensions.logger import Logger

logger = Logger(__name__)
logger.info("Starting node")
logger.error(f"Node failed: {e}")
```

---

## 九、附录

### 9.1 相关文档

- [LangGraph 官方文档](https://langchain-ai.github.io/langgraph/)
- [软著申请文档规范](./software-copyright-design/)
- [DeepResearch 项目参考](../../deepresearch-rag/src/agents/)

### 9.2 配置示例

```yaml
providers:
  deepseek:
    provider_name: deepseek
    chat_model: openai-compatible
    base_url: https://api.deepseek.com/v1
    api_key: sk-xxx

models:
  fast:
    provider_name: deepseek
    model: deepseek-chat
    max_tokens: 32000

  reasoning:
    provider_name: deepseek
    model: deepseek-reasoner
    max_tokens: 32000

aliases:
  default: fast
```

---

**文档版本**: v1.0
**最后更新**: 2026-03-03
**维护者**: Development Team
