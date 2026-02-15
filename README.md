# 软著生成智能体

> 基于 LangGraph 的软件著作权申请文档自动生成系统

## 项目简介

软著生成智能体是一个智能化的文档生成平台，专门用于自动化生成软件著作权申请所需的全套文档。系统通过多智能体协作，根据用户提供的软件基本信息，自动生成：

- **用户手册** - 详细的功能介绍和操作指南
- **代码手册** - 代码结构说明和技术实现文档
- **技术规格文档** - 技术架构和设计规格说明

## 核心特性

- **智能信息收集** - 通过交互式对话收集必要的软件信息
- **PRD 驱动生成** - 自动生成产品需求文档作为后续生成的行动指导
- **多智能体并行** - 专业的智能体并行生成不同类型的文档
- **人工在环 (HITL)** - 关键环节支持用户确认和补充信息
- **模板化输出** - 支持自定义模板，灵活生成符合规范的文档

## 技术架构

```
┌─────────────────────────────────────────────────────────────────┐
│                        软著生成工作流                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│   coordinator (协调器)                                            │
│       ├─> 收集所有必要信息                                        │
│       ├─> 判断信息是否完整                                        │
│       └─> 信息完整后路由到 planner                                │
│                                                                   │
│   planner (规划器)                                                │
│       ├─> 生成 PRD (产品需求文档)                                 │
│       │   - 作为后续生成的行动指导                                  │
│       │   - 包含软件功能、技术栈、目标等                           │
│       │                                                           │
│       └─> 分发任务给对应智能体 (使用 Send API)                     │
│           ├─> user_manual_agent (用户手册)                        │
│           ├─> code_doc_agent (代码手册)                          │
│           └─> tech_spec_agent (技术规格文档)                       │
│                                                                   │
│   [智能体节点 - 并行执行，基于 PRD 生成内容]                        │
│                                                                   │
│   merge_results (合并结果)                                         │
│       └─> formatter                                              │
│                                                                   │
│   formatter (格式化最终文档)                                       │
│       └─> END                                                     │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

## 设计理念

1. **PRD 作为单一事实来源** - 规划器生成的产品需求文档是所有智能体生成内容的权威依据
2. **专业分工** - 每个智能体专注于特定类型的文档生成
3. **并行执行** - 使用 LangGraph 的 Send API 实现任务并行分发
4. **人机协作** - 在信息收集阶段提供交互式确认和补充机制

## 开发待办事项

### 阶段一：项目初始化
- [x] 创建项目目录结构
- [ ] 配置 Python 项目 (pyproject.toml)
- [x] 安装核心依赖 (langgraph, langchain, pydantic, jinja2)
- [ ] 配置开发环境

### 阶段二：核心状态和配置
- [x] 实现数据模型 (`src/agents/copyright/state.py`)
  - [x] SoftwareBasicInfo
  - [x] PRD
  - [x] Task
  - [x] CopyrightState
  - [x] UserFeedback
- [x] 实现配置类 (`src/core/config/copyright_config.py`)
  - [x] CopyrightConfiguration
  - [x] 模型配置映射
  - [x] from_runnable_config 方法

### 阶段三：提示词模板
- [x] 创建提示词目录结构
- [x] 编写 Coordinator 提示词
- [x] 编写 Planner 提示词 (generate_prd, create_tasks)
- [x] 编写 Agent 提示词 (user_manual, code_doc, tech_spec)
- [x] 实现模板加载函数 (`apply_prompt_template`)

### 阶段四：核心节点实现
- [x] 实现 Coordinator 节点
  - [x] 信息收集逻辑
  - [x] 完整性检查
  - [x] 表单事件输出
- [x] 实现 Human Feedback 节点
  - [x] 用户输入拦截
  - [x] 反馈处理逻辑
- [x] 实现 Planner 节点
  - [x] PRD 生成
  - [x] 任务创建
  - [x] Send API 并行分发

### 阶段五：智能体节点
- [x] 实现 User Manual Agent
- [x] 实现 Code Doc Agent
- [x] 实现 Tech Spec Agent
- [x] 确保各智能体正确使用 PRD 作为输入

### 阶段六：合并和格式化
- [x] 实现 Merge Results 节点
  - [x] 按规范组织文档结构
  - [x] 合并各智能体输出
- [x] 实现 Formatter 节点
  - [x] Jinja2 模板渲染
  - [x] 最终文档格式化

### 阶段七：图构建
- [x] 实现 Graph 创建函数 (`create_copyright_graph`)
  - [x] 添加所有节点
  - [x] 配置条件边
  - [x] 设置入口点
- [x] 测试图编译
- [x] 实现流式事件处理

### 阶段八：LLM 集成
- [x] 实现 LLM 工厂函数 (`get_llm`, YAML 配置支持)
- [x] 实现带解析器的 LLM (`get_retryable_llm_with_parser`)
- [x] 实现验证和重试逻辑 (`validate_and_retry_llm_output`)
- [x] 实现验证器工厂 (`create_pydantic_validator`)

### 阶段九：辅助工具
- [x] 实现工具函数 (`src/agents/copyright/utils.py`)
  - [x] `generate_id()` - 生成唯一 ID
  - [x] `check_completeness()` - 检查信息完整性
  - [x] `load_template_file()` - 加载模板文件

### 阶段十：文档模板
- [x] 创建标准软著文档模板
- [x] 实现自定义模板目录支持
- [ ] 编写模板变量文档

### 阶段十一：测试
- [ ] 单元测试 - 数据模型
- [ ] 单元测试 - 节点逻辑
- [ ] 集成测试 - 完整工作流
- [ ] 端到端测试 - 实际用例

### 阶段十二：文档和示例
- [ ] API 文档
- [x] 使用示例
- [ ] 部署指南
- [ ] 贡献指南

## 快速开始

```bash
# 克隆项目
git clone https://github.com/your-org/software-copywrite.git
cd software-copywrite

# 安装依赖
pip install -e .

# 配置 API 密钥
export OPENAI_API_KEY="your-api-key"

# 运行示例
python examples/basic_usage.py
```

## 项目结构

```
software-copywrite/
├── src/
│   ├── agents/
│   │   └── copyright/
│   │       ├── nodes/          # 节点实现
│   │       ├── state.py        # 状态定义
│   │       ├── graph.py        # 图构建
│   │       └── utils.py        # 工具函数
│   ├── core/
│   │   ├── config/             # 配置
│   │   └── llm/                # LLM 工厂
│   └── agents/
│       └── prompts/            # 提示词模板
│           └── copyright/
├── templates/                   # 文档模板
├── examples/                   # 使用示例
├── tests/                      # 测试
├── DESIGN_GUIDE.md            # 设计指南
├── CLAUDE.md                  # Claude Code 指南
└── README.md                  # 项目说明
```

## 贡献

欢迎提交 Issue 和 Pull Request！

## 许可证

MIT License