# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a **software copyright document generation agent** (软著生成智能体) built with LangGraph. The system generates comprehensive documentation for software copyright applications in China, including:

- User manual (用户手册)
- Code documentation (代码手册)
- Technical specification (技术规格文档)

## Architecture

### Core Workflow

The workflow follows a LangGraph-based architecture with these key stages:

```
coordinator (信息收集) → planner (PRD生成+任务分发) → [并行智能体] → merge_results → formatter → END
```

### Node Responsibilities

| Node | Purpose | Key Concept |
|------|---------|-------------|
| **coordinator** | Collects required info, checks completeness | HITL with form prompts |
| **planner** | Generates PRD, distributes tasks via Send API | PRD is the source of truth for all agents |
| **user_manual_agent** | Generates user manual | Reads PRD for features/users |
| **code_doc_agent** | Generates code documentation | Reads PRD for tech stack/architecture |
| **tech_spec_agent** | Generates technical specs | Reads PRD for constraints/technical details |
| **merge_results** | Combines all outputs | Structures by copyright requirements |
| **formatter** | Applies Jinja2 templates | Final document formatting |

### Key Design Patterns

**PRD as Source of Truth**: The planner node generates a Product Requirements Document (PRD) that serves as the authoritative guide for all downstream agents. Each agent extracts only the relevant portions from the PRD.

**Parallel Task Dispatch**: Uses LangGraph's `Send` API to distribute tasks in parallel to specialized agents, each working independently on their section.

**HITL (Human-in-the-Loop)**: The coordinator uses interactive forms (`msg_form` events) to collect missing information from users during the info collection phase.

## State Structure

The main state is `CopyrightState` (extends `MessagesState`) with these fields:

- `collected_info`: `Dict` - All gathered software information
- `info_complete`: `bool` - Whether collection is finished
- `prd`: `PRD` - Product Requirements Document
- `tasks`: `List[Task]` - Task definitions
- `task_results`: `Dict[str, str]` - Results by task_id
- `final_document`: `str` - Generated document
- `language`: `str` - Language preference (default: "zh_CN")

## Data Models

Located in `src/agents/copyright/state.py`:

- `SoftwareBasicInfo`: Basic software metadata
- `PRD`: Product Requirements Document (acts as shared context)
- `Task`: Individual task definition
- `UserFeedback`: HITL user actions (CONFIRM/EDIT)

## Prompt Template System

Templates use Jinja2 syntax and are located in `src/agents/prompts/copyright/`:

```
copyright/
├── coordinator.md
├── planner/
│   ├── generate_prd.md
│   └── create_tasks.md
└── agents/
    ├── user_manual.md
    ├── code_doc.md
    └── tech_spec.md
```

Use `apply_prompt_template()` to load and render prompts with context variables.

## Node Implementation Pattern

### Standard Node Template

```python
async def node_name(
    state: CopyrightState,
    config: RunnableConfig,
    writer: StreamWriter
) -> Command:
    # 1. Get configuration
    configuration = CopyrightConfiguration.from_runnable_config(config)

    # 2. Apply prompt template
    invoke_messages = apply_prompt_template("template/name", context, config)

    # 3. Call LLM with retry logic
    llm = get_retryable_llm_with_parser(model, OutputType, "structured_output")
    result = await validate_and_retry_llm_output(
        llm.ainvoke, invoke_messages, validators, max_retries=3
    )

    # 4. Emit events via writer for streaming
    writer({"event": "event_name", "data": {}})

    # 5. Return Command with updates and routing
    return Command(update={...}, goto="next_node")
```

### Agent Node Template (receives Send'd tasks)

```python
async def agent_node(
    state: dict,  # Sub-task state, not full CopyrightState
    config: RunnableConfig,
    writer: StreamWriter
) -> dict:
    # Extract from sub-state
    prd = state["prd"]
    task_id = state["task_id"]

    # Generate content based on PRD
    # ...

    return {"task_results": {task_id: content}}
```

## Configuration

`CopyrightConfiguration` supports these model assignments:

- `coordinator_model`: Info collection (default: "fast")
- `prd_model`: PRD generation (default: "reasoning")
- `plan_model`: Task planning (default: "reasoning")
- `user_manual_model`: User manual generation (default: "writer")
- `code_doc_model`: Code documentation (default: "writer")
- `tech_spec_model`: Technical specs (default: "writer")

Required fields for info collection:
- software_name, version, development_unit, developer, completion_date

## Graph Structure

The graph uses conditional edges for routing:

- `coordinator` → routes based on `info_complete` flag
- `planner` → uses `Send` API for parallel dispatch to agents
- `human_feedback` → HITL node that interrupts for user input
- Agent nodes → all route to `merge_results`

## Event Types

Nodes emit events via `writer()` for streaming:

- `msg_form`: Display interactive form for user input
- `info_complete`: Info collection finished
- `prd_generated`: PRD created
- `task_started`: Agent task began
- `task_completed`: Agent task finished
- `document_merged`: All sections combined
- `document_ready`: Final document formatted

## When to Use Send API

Use the `Send` API when:
- One node needs to dispatch multiple independent tasks in parallel
- Each task should be processed by a different node type
- Tasks don't depend on each other's results

Example: `planner` node creates `Send` objects for each agent type.
