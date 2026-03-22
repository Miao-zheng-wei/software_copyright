
# 软件著作权申请文档智能生成助手

<div align="center">

![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.9+-green.svg)
![License](https://img.shields.io/badge/license-MIT-orange.svg)

**基于 LangGraph 的智能软著申请文档生成系统**

[功能特点](#功能特点) • [快速开始](#快速开始) • [工作流程](#工作流程) • [技术架构](#技术架构)

</div>

---

## 项目概述

软件著作权申请文档智能生成助手是一款基于 LangGraph 工作流引擎的智能文档生成系统，通过多阶段自动化工作流，帮助用户快速生成符合中国《计算机软件著作权登记办法》要求的完整申请材料。

系统通过自然语言交互收集软件需求信息，自动生成产品需求文档(PRD)、使用说明书、源代码文档及代码手册，最终整理输出完整的软著申请材料包。

## 演示视频


<div align="center">


https://github.com/user-attachments/assets/eafdac5b-25fc-4f2c-9201-8c5421abc494

> 完整演示视频展示了从需求输入到材料生成的全流程操作

</div>

## 最新优化与更新

- **前后端架构扁平化**：重构项目目录结构，移除了冗余的 `backend` 嵌套，简化代码路径组织，使架构更清晰。
- **SSE 流式通讯鲁棒性增强**：重写了前端统一流处理机制 (`handleStreamEvent`)，精准捕获后端从代码手册提取到归档打包全生命周期的各类状态机事件，确保工作流从头到尾的无缝衔接。
- **LangGraph 状态机及索引优化**：修复代码合成与申请表合成过程中的索引越界及断流问题，确保多模块流转的 100% 连贯性。

## 功能特点

### 🤖 智能需求收集
- 多轮自然语言对话，自动提取软件核心信息
- 智能追问机制，确保信息完整性
- 支持多种软件类型（小程序/手机App/Web应用/桌面软件）

### 📄 自动文档生成
- **产品需求文档(PRD)** - 结构化的产品功能规格说明
- **使用说明书** - 4000-5000字专业文档，含功能截图占位
- **源代码文档** - 3000行+完整代码，前后端分离架构
- **代码手册** - 规范化的代码文档摘录

### 🔄 交互式确认流程
- 每个阶段支持用户审核与修改反馈
- 实时预览生成的文档内容
- 支持Markdown格式在线编辑

### 📦 一键材料归档
- 自动填写软著申请表
- 生成标准格式的Word文档
- 按规范命名并整理输出材料

### 🎨 现代化界面
- 响应式Web界面设计
- 实时流式内容展示
- 进度可视化追踪

## 技术架构

### 技术栈

| 类别 | 技术选型 |
|------|---------|
| 工作流引擎 | LangGraph (StateGraph + Command) |
| LLM 集成 | LangChain + langchain-dev-utils |
| Web 框架 | FastAPI |
| 前端框架 | Vue 3 |
| 配置管理 | Pydantic Settings + YAML |
| 模板引擎 | Jinja2 |
| 文档处理 | python-docx |
| PDF转换 | Playwright |

### 系统架构

```
┌─────────────────────────────────────────────────────────────────┐
│                      用户交互层 (Vue 3 + WebSocket)              │
└────────────────────────────────┬────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                   软著生成 Agent (LangGraph)                     │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐                                               │
│  │ Coordinator │◀───── 多轮对话收集完整信息                      │
│  └─────┬───────┘                                               │
│        ▼                                                       │
│  ┌──────────────────┐                                          │
│  │   PRD Subgraph   │ ────── 产品需求文档生成                   │
│  └────────┬─────────┘                                          │
│           ▼                                                    │
│  ┌──────────────────┐                                          │
│  │  Manual Subgraph │ ────── 使用说明书生成                     │
│  └────────┬─────────┘                                          │
│           ▼                                                    │
│  ┌──────────────────┐                                          │
│  │   Code Subgraph  │ ────── 代码文档生成                       │
│  └────────┬─────────┘                                          │
│           ▼                                                    │
│  ┌──────────────────┐                                          │
│  │ Archive Subgraph │ ────── 材料整理归档                       │
│  └──────────────────┘                                          │
└─────────────────────────────────────────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                      基础服务层                                  │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐       │
│  │LLM Provider│ │Template  │ │  Logger  │ │DocProcessor│       │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘       │
└─────────────────────────────────────────────────────────────────┘
```

## 项目结构

```
software-copyright/
├── app/
│   ├── agent/                 # LangGraph Agent 核心
│   │   ├── planner/           # 需求规划模块
│   │   ├── code/              # 代码生成模块
│   │   ├── manual/            # 手册生成模块
│   │   ├── archive/           # 材料归档模块
│   │   ├── prompts/           # Prompt 模板
│   │   └── schemas/           # 数据模式定义
│   ├── core/                  # 核心配置
│   ├── utils/                 # 工具函数
│   └── main.py                # FastAPI 主入口
├── static/                        # 静态资源
│   ├── css/                       # 样式文件
│   ├── js/                        # 前端脚本
│   └── index.html                 # 主页面
├── design-system/                 # 设计系统规范
├── docs/                          # 项目文档
├── readme_video/                  # 演示视频
├── models.yaml                    # 模型配置
├── requirements.txt               # 依赖包
└── run_server.py                  # 启动入口
```

## 快速开始

### 环境要求

- Python 3.9+
- pip 或 uv

### 安装步骤

1. **克隆项目**
```bash
git clone https://github.com/your-repo/software-copyright.git
cd software-copyright
```

2. **安装依赖**
```bash
pip install -r requirements.txt
```

3. **配置模型**

编辑 `models.yaml` 文件，配置你的 LLM 模型：

```yaml
models:
  default:
    model_name: "your-model-name"
    api_key: "your-api-key"
    base_url: "your-api-base-url"
```

4. **启动服务**
```bash
python run_server.py
```

或使用 uvicorn：

```bash
uvicorn app.main:app --reload --port 8000
```

5. **访问应用**

打开浏览器访问 http://localhost:8000

## 工作流程

### 阶段一：需求确认
- 用户输入软件基本信息
- 系统智能追问收集完整需求
- 确认软件名称、版本、功能、技术栈等核心信息

### 阶段二：PRD 生成
- 基于需求自动生成产品需求文档
- 用户可审核并提出修改意见
- 迭代优化直至确认

### 阶段三：使用说明书生成
- 生成结构化使用说明书（需求分析、技术背景、功能模块）
- 创建静态网页预览
- 用户上传功能截图
- 自动替换图片占位符

### 阶段四：代码文档生成
- 规划代码架构框架
- 生成完整源代码（3000行+）
- 提取生成代码手册
- 创建项目 README

### 阶段五：材料归档
- 自动填写软著申请表
- 整理代码手册文档
- 整理使用手册文档
- 输出标准格式材料包

## 输出材料

系统最终输出以下申请材料：

| 文件名 | 说明 |
|--------|------|
| `[软著名+V1.0+申请表].docx` | 软著登记申请表 |
| `[软著名+V1.0+代码手册模板].docx` | 源代码文档摘录 |
| `[软著名+V1.0+使用手册模板].docx` | 软件使用说明书 |

## 开发规范

- 使用类型注解 (Type Hints)
- 异步优先 (Async First)
- Pydantic 数据模型验证
- Jinja2 模板分离
- 遵循 PEP 8 代码规范

## 配置说明

### 模型配置 (models.yaml)

```yaml
models:
  coordinator:
    model_name: "deepseek-chat"
    temperature: 0.7
  
  generator:
    model_name: "deepseek-chat"
    temperature: 0.5
```

### 环境变量

| 变量名 | 说明 |
|--------|------|
| `API_KEY` | LLM API 密钥 |
| `BASE_URL` | API 基础地址 |
| `LOG_LEVEL` | 日志级别 |

## 贡献指南

欢迎提交 Issue 和 Pull Request！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 提交 Pull Request

## 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](LICENSE) 文件

---

<div align="center">

**Made with ❤️ by Software Copyright Team**

</div>
