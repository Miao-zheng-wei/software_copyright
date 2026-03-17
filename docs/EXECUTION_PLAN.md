# 软著生成助手 - 项目设计执行计划

## 项目概述

本项目旨在构建一个基于 LangGraph 的智能软著（软件著作权）申请文档生成助手，自动化完成从需求收集到最终材料整理的全流程。

### 技术栈
- 工作流引擎: LangGraph (StateGraph + Command)
- LLM 集成: LangChain + langchain-dev-utils (多模型支持)
- 配置管理: Pydantic Settings + YAML
- 模板引擎: Jinja2
- 日志系统: 自定义 Logger
- 状态管理: TypedDict + MessagesState
- 文档处理: python-docx

---

## 已完成的工作

### 核心模块
- [x] Design.md 设计文档
- [x] Coordinator 节点（多轮对话收集信息）
- [x] Requirement Confirm 节点（需求确认 + interrupt）
- [x] PRD 子图（PRD生成 + 用户确认 + 版本对比）
- [x] Manual 子图（说明书生成 + 用户反馈 + HTML预览 + 图片上传）
- [x] Code 子图（代码计划 + 代码生成 + 用户反馈 + 代码手册）
- [x] Archive 子图（材料归档）

### 基础服务
- [x] 配置系统 (Configuration)
- [x] LLM 提供者 (llm_provider)
- [x] Prompt 模板引擎 (template.py)
- [x] 事件流机制 (EventType, ResumeAction)
- [x] 工具类 (id_generator, datetime_utils, retry, etc.)

### 前端界面
- [x] 聊天界面 (chat_frontend.html)
- [x] 需求确认弹窗
- [x] PRD审核界面
- [x] PRD版本对比界面
- [x] 加载状态提示

### Agent设计文档
- [x] AGENT_DESIGN.md - 记录从工作流到Agent的演进设计

---

## 待实现的任务列表

### 阶段1：主图构建

- [ ] **任务1**: 创建主图构建文件 `src/agent/graph.py`
  - 参考 `deepresearch-rag/src/agents/deep_research/graph.py`
  - 构建包含所有子图的主工作流图
  - 图结构: `START → coordinator → prd_subgraph → manual_subgraph → code_subgraph → archive_subgraph → END`
  - 子图作为独立节点编译后添加

### 阶段2：配置系统完善

- [ ] **任务2**: 更新配置类添加模型配置 `src/agent/config.py`
  - 添加 `manual_model` 配置项
  - 添加 `code_model` 配置项
  - 添加 `archive_model` 配置项
  - 添加相关路径配置（output_base_dir, template_dir, asset_dir）

### 阶段3：Manual 子图实现

- [ ] **任务3**: 创建 Manual 子图 `src/agent/manual/`
  - `__init__.py` - 子图入口
  - `state.py` - 状态定义
  - `nodes.py` - 节点实现

**节点清单**:
- [ ] `manual_generate_node` - 生成 manual.md（含 [IMAGE_MASK] 标记）
- [ ] `manual_human_feedback_node` - 用户确认/修改循环
- [ ] `manual_html_generate_node` - 生成静态网页供预览
- [ ] `manual_img_upload_node` - 图片上传表单 + [IMAGE_MASK] 正则替换

**状态设计**:
```python
class ManualInputState(TypedDict):
    prd_content: str
    messages: Annotated[list[BaseMessage], add_messages]

class ManualOutputState(TypedDict):
    manual_content: str          # 使用说明书内容（含 [IMAGE_MASK]）
    static_html: str            # 静态网页内容
    uploaded_images: Dict[str, str]  # 用户上传的图片
    manual_final: str          # 最终版 manual.md（图片已替换）

class ManualState(ManualInputState, ManualOutputState):
    manual_edit_feedback: str = ""
```

### 阶段4：Code 子图实现

- [ ] **任务4**: 创建 Code 子图 `src/agent/code/`
  - `__init__.py` - 子图入口
  - `state.py` - 状态定义
  - `nodes.py` - 节点实现

**节点清单**:
- [ ] `code_plan_node` - 生成代码框架计划
- [ ] `code_plan_feedback_node` - 用户确认框架
- [ ] `code_generate_node` - 按照计划生成完整源代码（3000行+）
- [ ] `code_human_feedback_node` - 用户确认/修改
- [ ] `code_manual_generate_node` - 根据完整代码生成代码手册

**状态设计**:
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

### 阶段5：Archive 子图实现

- [ ] **任务5**: 创建 Archive 子图 `src/agent/archive/`
  - `__init__.py` - 子图入口
  - `state.py` - 状态定义
  - `nodes.py` - 节点实现

**节点清单**:
- [ ] `archive_node` - 填写申请表、复制代码手册模板、复制使用手册模板

**状态设计**:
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

### 阶段6：Prompt 模板

- [ ] **任务6**: 创建 Prompt 模板文件 `src/agent/prompt/`
  - [ ] `manual.md` - 使用说明书生成模板
  - [ ] `code.md` - 代码文档生成模板
  - [ ] `archive.md` - 材料整理模板

### 阶段7：文档处理模块

- [ ] **任务7**: 创建文档处理模块 `src/extensions/doc_template.py`
  - 实现 `DocTemplateLoader` 类
  - 功能：
    - 加载 Word 模板
    - 填写申请表
    - 设置字体为宋体8号
    - 保存文档

### 阶段8：状态更新

- [ ] **任务8**: 更新主状态 State 添加新字段 `src/agent/state.py`
  - 添加 Manual 子图所需字段
  - 添加 Code 子图所需字段
  - 添加 Archive 子图所需字段

### 阶段9：工具函数

- [ ] **任务9**: 创建文件处理工具函数 `src/utils/`
  - [ ] `file_utils.py` - 文件保存、路径操作
  - [ ] `docx_helper.py` - Word 文档处理

### 阶段10：枚举类更新

- [ ] **任务10**: 更新枚举类添加新事件类型 `src/agent/schemas/enums.py`
  - 添加 `MSG_FILE` - 文件事件
  - 添加 `FORM_DATA` - 表单数据
  - 添加 `IMAGE_UPLOAD` - 图片上传

### 阶段11：主图入口

- [ ] **任务11**: 创建主图入口 `src/agent/__init__.py`
  - 导出 `graph_builder`
  - 导出主要组件

### 阶段12-14：测试

- [ ] **任务12**: 编写 Manual 子图测试用例 `src/test/test_manual.py`
  - 测试 manual_generate、manual_human_feedback、manual_html_generate、manual_img_upload
  - 测试 [IMAGE_MASK] 正则替换逻辑

- [ ] **任务13**: 编写 Code 子图测试用例 `src/test/test_code.py`
  - 测试 code_plan、code_plan_feedback、code_generate、code_human_feedback、code_manual_generate

- [ ] **任务14**: 主图集成测试 `src/test/test_integration.py`
  - 测试完整主工作流图
  - 验证所有子图之间的数据传递和路由逻辑

---

## 工作流程图

### 主流程
```
用户输入第1次
    ↓
Coordinator 分析 → 信息不完整 → 提问收集
    ↓
用户输入第2次
    ↓
...
    ↓
用户输入第N次
    ↓
Coordinator 分析 → 信息完整 → handoff_to_planner
    ↓
进入 PRD 生成阶段
```

### PRD 阶段
```
PRD生成 → PRD初稿
    ↓
用户确认/修改 → (循环) → PRD最终稿
    ↓
直接进入 Manual 阶段
```

### Manual 阶段
```
manual_generate → manual.md（含 [IMAGE_MASK]）
    ↓
用户确认/修改 → (循环) → manual.md 确认
    ↓
manual_html_generate → static-example.html
    ↓
用户预览 HTML 是否满足要求
    ↓
用户确认 → 弹出图片上传表单
    ↓
manual_img_upload → 用户上传图片
    ↓
正则替换 [IMAGE_MASK] → manual_final.md
    ↓
进入 Code 阶段
```

### Code 阶段 (Plan and Solve)
```
code_plan → 代码框架规划
    ↓
用户确认框架
    ↓
code_generate → 生成完整源代码（3000行+）
    ↓
用户确认/修改 → (循环) → 代码确认
    ↓
code_manual_generate → 生成代码手册（frontend-code.md + backend-code.md + README.md）
    ↓
进入 Archive 阶段
```

### Archive 阶段
```
archive_node → 填写申请表 + 复制模板
    ↓
保存到 materials/ 目录
    ↓
END
```

---

## 关键设计要点

### 1. 子图状态隔离
每个子图使用独立的 InputState/OutputState，临时状态只在子图内传递：
- PRD 子图: `PrdState`
- Manual 子图: `ManualState`
- Code 子图: `CodeState`
- Archive 子图: `ArchiveState`

### 2. Command 路由模式
使用 `Command(update={...}, goto="...")` 控制流转：
- `goto="__end__"` - 终止流程
- `goto="下一节点"` - 跳转到指定节点
- 子图间跳转通过返回到主图实现

### 3. 间歇策略
每个阶段完成后询问用户是否继续：
- Manual: manual.md 确认 → static.html 确认 → 图片上传
- Code: 框架确认 → 代码确认 → 代码手册生成

### 4. Plan and Solve 模式
Code 子图采用先规划框架再生成代码：
- 先让用户确认代码架构（模块划分、技术栈）
- 避免生成大量不符合要求的代码后再修改

### 5. [IMAGE_MASK] 处理流程
1. 生成 manual.md 时插入 `[IMAGE_MASK]` 标记（独占一行）
2. 生成 static-example.html 供用户预览
3. 用户确认后弹出上传表单
4. 用户上传图片（IMG1、IMG2...）
5. 使用正则替换 `[IMAGE_MASK]` 为实际图片引用
6. 保存最终版 manual.md

---

## 生成文件结构

```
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

## 参考

- [LangGraph 官方文档](https://langchain-ai.github.io/langgraph/)
- [软著申请文档规范](./software-copyright-design/)
- [DeepResearch 项目参考](../../deepresearch-rag/src/agents/)
- [Claude 软著生成 Skill](../.claude/skills/software-copyright-design/)

---

**文档版本**: v1.0
**创建日期**: 2026-03-03
**维护者**: Development Team