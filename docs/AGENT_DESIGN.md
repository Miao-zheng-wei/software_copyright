# 软著生成助手 - Agent 设计思维

## 概述

本文档记录从工作流到Agent的演进设计思路，作为未来重构的参考。

---

## 一、工作流 vs Agent 对比

### 当前工作流架构

```
START → coordinator → requirement_confirm → prd_generate → prd_human_feedback → manual_subgraph → code_subgraph → archive_subgraph → END
```

**特点**：
- 固定节点序列
- 预定义路由规则
- 每个阶段有明确的输入输出
- 用户确认点固定

### Agent 架构目标

```
User Input → Agent (观察-思考-行动循环) → Output
                    │
                    ├── Tools (工具集)
                    ├── Memory (记忆)
                    └── Planner (规划器)
```

**特点**：
- 动态决策下一步
- 自主选择工具
- 根据反馈调整策略
- 更自然的交互

---

## 二、核心差异分析

| 维度 | 工作流 | Agent |
|------|--------|-------|
| **控制流** | 预定义图结构 | LLM动态决策 |
| **状态管理** | TypedDict + StateGraph | Memory + Context |
| **用户交互** | 固定确认点 | 自然对话 |
| **错误处理** | 预定义分支 | 自主恢复 |
| **扩展性** | 需修改图结构 | 添加新工具 |
| **可解释性** | 流程清晰 | 需要记录推理过程 |

---

## 三、Agent 设计方案

### 3.1 架构设计

```python
class SoftwareCopyrightAgent:
    """软著生成Agent"""
    
    def __init__(self):
        self.llm = get_llm("deepseek-chat")
        self.tools = self._init_tools()
        self.memory = ConversationMemory()
        self.state = AgentState()
    
    # 核心工具集
    tools = [
        # 需求收集工具
        "ask_clarification",      # 询问澄清问题
        "summarize_requirements", # 总结需求
        
        # 文档生成工具
        "generate_prd",           # 生成PRD
        "modify_prd",             # 修改PRD
        "generate_manual",        # 生成说明书
        "generate_code",          # 生成代码
        
        # 用户交互工具
        "show_preview",           # 展示预览
        "request_feedback",       # 请求反馈
        
        # 文件操作工具
        "save_document",          # 保存文档
        "archive_materials",      # 归档材料
    ]
```

### 3.2 工具定义

```python
# 需求收集工具
@tool
def ask_clarification(question: str) -> str:
    """
    向用户询问澄清问题
    
    Args:
        question: 需要澄清的问题
    
    Returns:
        用户的回答
    """
    pass

@tool
def summarize_requirements(conversation: List[Message]) -> str:
    """
    总结用户需求
    
    Args:
        conversation: 对话历史
    
    Returns:
        结构化的需求总结
    """
    pass

# 文档生成工具
@tool
async def generate_prd(
    software_requirement: str,
    style: str = "standard"
) -> str:
    """
    生成产品需求文档
    
    Args:
        software_requirement: 软件需求描述
        style: 文档风格 (standard/detailed/concise)
    
    Returns:
        PRD文档内容
    """
    pass

@tool
async def modify_prd(
    current_prd: str,
    feedback: str
) -> str:
    """
    根据反馈修改PRD
    
    Args:
        current_prd: 当前PRD内容
        feedback: 修改反馈
    
    Returns:
        修改后的PRD
    """
    pass

# 用户交互工具
@tool
def show_preview(content: str, content_type: str) -> str:
    """
    向用户展示预览
    
    Args:
        content: 预览内容
        content_type: 内容类型 (prd/manual/code)
    
    Returns:
        用户的选择 (approve/modify/cancel)
    """
    pass

@tool
def request_feedback(prompt: str) -> str:
    """
    请求用户反馈
    
    Args:
        prompt: 提示语
    
    Returns:
        用户反馈
    """
    pass
```

### 3.3 Agent 主循环

```python
async def run(self, user_input: str):
    """Agent主循环"""
    
    # 初始化
    self.memory.add_user_message(user_input)
    
    while not self.state.is_complete:
        # 1. 观察当前状态
        observation = self._observe()
        
        # 2. 思考下一步
        thought = await self._think(observation)
        
        # 3. 决定行动
        action = await self._decide_action(thought)
        
        # 4. 执行行动
        result = await self._execute(action)
        
        # 5. 更新状态
        self._update_state(result)
        
        # 6. 记录记忆
        self.memory.add_assistant_message(result)
        
        # 7. 输出给用户
        yield result

def _observe(self) -> Observation:
    """观察当前状态"""
    return Observation(
        conversation=self.memory.get_history(),
        current_stage=self.state.stage,
        generated_docs=self.state.documents,
        pending_tasks=self.state.pending_tasks,
    )

async def _think(self, observation: Observation) -> Thought:
    """思考下一步"""
    prompt = f"""
    当前状态：
    - 阶段: {observation.current_stage}
    - 已生成文档: {observation.generated_docs.keys()}
    - 待完成任务: {observation.pending_tasks}
    
    最近对话：
    {observation.conversation[-5:]}
    
    请分析当前情况，思考下一步应该做什么。
    """
    
    return await self.llm.ainvoke(prompt)

async def _decide_action(self, thought: Thought) -> Action:
    """决定具体行动"""
    prompt = f"""
    思考结果：{thought}
    
    可用工具：
    {self._format_tools()}
    
    请选择要执行的工具和参数。
    """
    
    return await self.llm.with_structured_output(Action).ainvoke(prompt)
```

### 3.4 状态设计

```python
class AgentState(TypedDict):
    """Agent状态"""
    
    # 阶段
    stage: Literal[
        "collecting",     # 收集需求
        "prd_generating", # 生成PRD
        "manual_gen",     # 生成说明书
        "code_gen",       # 生成代码
        "archiving",      # 归档
        "completed",      # 完成
    ]
    
    # 已生成文档
    documents: Dict[str, str]
    
    # 待完成任务
    pending_tasks: List[str]
    
    # 用户反馈历史
    feedback_history: List[Feedback]
    
    # 是否完成
    is_complete: bool
```

---

## 四、从工作流迁移策略

### 4.1 阶段一：工具化现有节点

将现有工作流节点改造为工具：

```python
# 现有节点 → 工具映射

coordinator_node → ask_clarification, summarize_requirements
prd_generate_node → generate_prd
prd_human_feedback_node → show_preview, request_feedback
manual_generate_node → generate_manual
code_generate_node → generate_code
archive_node → archive_materials
```

### 4.2 阶段二：创建Agent决策层

```python
class DecisionLayer:
    """决策层 - 替代固定路由"""
    
    def decide_next(self, state: AgentState) -> str:
        """
        根据当前状态决定下一步
        
        替代工作流中的：
        - coordinator_router
        - requirement_confirm_router
        - prd_feedback_router
        """
        prompt = f"""
        当前状态: {state}
        
        请决定下一步应该：
        1. 继续收集需求
        2. 生成PRD
        3. 修改PRD
        4. 生成说明书
        5. 生成代码
        6. 归档材料
        7. 完成
        """
        
        return self.llm.invoke(prompt)
```

### 4.3 阶段三：实现ReAct循环

```python
# ReAct模式
async def react_loop(self, user_input: str):
    """ReAct循环"""
    
    while True:
        # Thought: 思考
        thought = await self.think()
        
        # Action: 行动
        action, action_input = await self.decide_action()
        
        # Execute: 执行
        observation = await self.execute(action, action_input)
        
        # 判断是否完成
        if action == "FINISH":
            break
        
        # 更新记忆
        self.memory.add(f"Thought: {thought}")
        self.memory.add(f"Action: {action}")
        self.memory.add(f"Observation: {observation}")
```

---

## 五、关键设计决策

### 5.1 记忆系统

```python
class ConversationMemory:
    """对话记忆"""
    
    def __init__(self):
        self.short_term = []  # 短期记忆（最近N轮）
        self.long_term = []   # 长期记忆（重要信息）
        self.working = {}     # 工作记忆（当前任务）
    
    def add(self, message: str, importance: float = 0.5):
        """添加记忆"""
        if importance > 0.8:
            self.long_term.append(message)
        self.short_term.append(message)
        
        # 限制短期记忆大小
        if len(self.short_term) > 20:
            self.short_term = self.short_term[-20:]
    
    def get_context(self) -> str:
        """获取上下文"""
        return "\n".join([
            "重要信息：",
            *self.long_term[-5:],
            "\n最近对话：",
            *self.short_term[-10:],
        ])
```

### 5.2 错误恢复

```python
class ErrorRecovery:
    """错误恢复机制"""
    
    async def handle_error(self, error: Exception, state: AgentState):
        """处理错误"""
        
        # 分析错误类型
        error_type = self._classify_error(error)
        
        # 生成恢复策略
        recovery_prompt = f"""
        发生错误: {error}
        错误类型: {error_type}
        当前状态: {state}
        
        请生成恢复策略。
        """
        
        strategy = await self.llm.ainvoke(recovery_prompt)
        
        # 执行恢复
        return await self._execute_recovery(strategy)
```

### 5.3 用户意图理解

```python
class IntentUnderstanding:
    """用户意图理解"""
    
    async def understand(self, user_input: str, context: str) -> Intent:
        """理解用户意图"""
        
        prompt = f"""
        用户输入: {user_input}
        上下文: {context}
        
        请分析用户意图：
        1. 提供新信息
        2. 修改要求
        3. 确认操作
        4. 取消操作
        5. 询问问题
        """
        
        return await self.llm.with_structured_output(Intent).ainvoke(prompt)
```

---

## 六、实现路线图

### Phase 1: 工具化（1周）
- [ ] 将现有节点改造为工具
- [ ] 定义工具接口规范
- [ ] 编写工具测试用例

### Phase 2: Agent核心（2周）
- [ ] 实现Agent主循环
- [ ] 实现记忆系统
- [ ] 实现决策层

### Phase 3: 集成测试（1周）
- [ ] Agent与工具集成
- [ ] 端到端测试
- [ ] 性能优化

### Phase 4: 迁移上线（1周）
- [ ] 逐步替换工作流
- [ ] A/B测试
- [ ] 用户反馈收集

---

## 七、参考资源

### LangGraph Agent模式
```python
from langgraph.prebuilt import create_react_agent

agent = create_react_agent(
    model="deepseek-chat",
    tools=[...],
    state_modifier="..."
)
```

### LangChain Agent
```python
from langchain.agents import create_openai_functions_agent

agent = create_openai_functions_agent(
    llm=llm,
    tools=tools,
    prompt=prompt
)
```

### AutoGPT模式
```python
# 自主目标驱动
agent = AutoGPT(
    ai_name="软著助手",
    ai_role="帮助用户生成软著申请材料",
    tools=tools,
)
```

---

## 八、总结

### 工作流优势
- 流程清晰可控
- 易于调试
- 性能可预测

### Agent优势
- 更自然的交互
- 动态适应
- 更强的扩展性

### 迁移建议
1. 先完成工作流开发
2. 将节点工具化
3. 逐步引入Agent决策
4. 最终完全Agent化

---

**文档版本**: v1.0
**创建日期**: 2026-03-05
**维护者**: Development Team
