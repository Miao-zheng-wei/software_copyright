# 软件著作权申请文档生成助手

基于 LangGraph 的智能软著申请文档生成助手，自动化完成从需求收集到最终材料整理的全流程。

## 项目概述

本项目通过多阶段工作流，生成符合中国《计算机软件著作权登记办法》要求的申请表、使用说明书和代码手册。

### 主要功能

- 多轮对话收集软件需求信息
- 自动生成产品需求文档（PRD）
- 生成使用说明书（含静态网页预览）
- 生成完整源代码（3000行+）
- 生成代码手册和README
- 自动填写软著申请表
- 材料整理和归档

### 技术栈

- **工作流引擎**: LangGraph (StateGraph + Command)
- **LLM 集成**: LangChain + langchain-dev-utils
- **Web 框架**: FastAPI
- **配置管理**: Pydantic Settings + YAML
- **模板引擎**: Jinja2
- **文档处理**: python-docx
- **日志系统**: 自定义彩色日志

## 项目结构

```
software-copyright/
├── app/
│   ├── backend/
│   │   ├── api/              # API 路由
│   │   ├── core/             # 核心配置和初始化
│   │   ├── models/           # 数据模型
│   │   ├── schemas/          # Pydantic 模式
│   │   ├── services/         # 业务逻辑服务
│   │   └── utils/            # 工具函数
│   └── frontend/             # 前端代码
├── static/                   # 静态资源
├── templates/                # 模板文件
├── tests/                    # 测试代码
├── docs/                     # 文档
├── logs/                     # 日志文件
├── output/                   # 输出目录
├── .env                      # 环境变量
├── models.yaml               # 模型配置
├── requirements.txt          # 依赖包
└── main.py                   # 入口文件
```

## 快速开始

### 环境要求

- Python 3.9+
- pip

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置

1. 复制 `.env.example` 为 `.env` 并配置相关参数
2. 配置 `models.yaml` 中的 LLM 模型

### 运行

```bash
python main.py
```

或者使用 uvicorn：

```bash
uvicorn main:app --reload
```

访问 http://localhost:8000 即可使用。

## 工作流程

1. **意图确认**: 多轮对话收集完整的软件需求信息
2. **PRD 生成**: 生成产品需求文档并等待用户确认
3. **使用说明书**: 生成使用说明书、静态网页预览，上传功能截图
4. **代码生成**: 生成完整源代码（3000行+）和代码手册
5. **材料整理**: 填写申请表，整理所有材料

## 开发规范

- 使用类型注解
- 异步优先
- Pydantic 数据模型验证
- Jinja2 模板分离

## 许可证

MIT License
