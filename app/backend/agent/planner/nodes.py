import json
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StreamWriter, interrupt
from openai import BadRequestError

from app.backend.agent.config import AgentConfig
from app.backend.agent.planner.state import PrdState, PlannerState
from app.backend.agent.prompt.template import apply_prompt_template
from app.backend.agent.schemas.enums import ResumeAction, EventType
from app.backend.core.logger import Logger
from app.backend.models.llm_provider import get_retryable_llm_with_parser, get_llm
from app.backend.utils.id_generator import generate_id

logger = Logger(__name__)


def prd_human_feedback_node(
    state: PrdState,
    writer: StreamWriter,
) -> Command[Literal["prd_generate", "manual_generate", "prd_redisplay", "__end__"]]:
    logger.info("Waiting for user feedback on PRD")

    prd_content = state.get("prd_content", "")
    message_id = generate_id()
    if not state.get("prd_confirmed"):
        writer({
            "event": EventType.MSG_FORM,
            "data": {
                "msg_id": message_id,
                "content": prd_content,
                "type": "PRD",
                "interrupt": True,
            },
        })

    while True:
        feedback_message: HumanMessage = interrupt("Please review and confirm the PRD.")
        feedback = json.loads(feedback_message.content)
        action = feedback.get("action")
        
        logger.info(f"prd_human_feedback_node received action: {action}")

        if action == ResumeAction.END:
            logger.info("PRD cancelled by user")
            return Command(goto="__end__")
        elif action == ResumeAction.ACCEPT or action == ResumeAction.APPROVE:
            logger.info("PRD accepted by user, proceeding to manual generation")
            return Command(
                update={"prd_confirmed": True},
                goto="manual_generate"
            )
        elif action == ResumeAction.EDIT or action == ResumeAction.REJECT:
            logger.info("User requested PRD edit - will generate new version for comparison")
            edit_content = feedback.get("content", "")
            return Command(
                update={
                    "prd_edit_feedback": edit_content,
                    "prd_original_backup": state.get("prd_content", ""),
                    "prd_confirmed": False,
                },
                goto="prd_generate"
            )
        elif action == ResumeAction.SELECT_ORIGINAL or action == ResumeAction.SELECT_REWRITE:
            logger.info("Ignoring version selection action in prd_human_feedback_node, waiting for real user feedback")
            continue
        else:
            raise TypeError(
                f"Interrupt value of {feedback} is not supported for PRD stage."
            )


def prd_redisplay_node(
    state: PrdState,
    writer: StreamWriter,
) -> Command[Literal["prd_generate", "manual_generate", "__end__"]]:
    logger.info("Redisplaying PRD for user feedback")
    logger.info(f"Current state - prd_edit_feedback: {state.get('prd_edit_feedback')}")
    logger.info(f"Current state - prd_content: {len(state.get('prd_content', ''))} chars")
    
    prd_content = state.get("prd_content", "")
    message_id = generate_id()
    if not state.get("prd_confirmed"):
        writer({
            "event": EventType.MSG_FORM,
            "data": {
                "msg_id": message_id,
                "content": prd_content,
                "type": "PRD",
                "interrupt": True,
            },
        })

    while True:
        feedback_message: HumanMessage = interrupt("Please review and confirm the PRD.")
        feedback = json.loads(feedback_message.content)
        action = feedback.get("action")
        
        logger.info(f"prd_redisplay_node received action: {action}")

        if action == ResumeAction.END:
            logger.info("PRD cancelled by user")
            return Command(goto="__end__")
        elif action == ResumeAction.ACCEPT or action == ResumeAction.APPROVE:
            logger.info("PRD accepted by user, proceeding to manual generation")
            return Command(
                update={"prd_confirmed": True},
                goto="manual_generate"
            )
        elif action == ResumeAction.EDIT or action == ResumeAction.REJECT:
            logger.info("User requested PRD edit - will generate new version for comparison")
            edit_content = feedback.get("content", "")
            return Command(
                update={
                    "prd_edit_feedback": edit_content,
                    "prd_original_backup": state.get("prd_content", ""),
                    "prd_confirmed": False,
                },
                goto="prd_generate"
            )
        elif action == ResumeAction.SELECT_ORIGINAL or action == ResumeAction.SELECT_REWRITE:
            logger.info("Ignoring version selection action in prd_redisplay_node, waiting for real user feedback")
            continue
        else:
            raise TypeError(
                f"Interrupt value of {feedback} is not supported for PRD stage."
            )


async def prd_generate_node(
    state: PrdState, config: RunnableConfig, writer: StreamWriter
) -> Command[Literal["prd_human_feedback", "prd_compare"]]:
    logger.info("=" * 50)
    logger.info(">>> PRD生成节点开始执行 <<<")
    logger.info("=" * 50)

    configurable = AgentConfig.from_runnable_config(config)

    message_id = generate_id()
    message = AIMessage(
        content="",
        name="prd_generator",
        id=message_id,
    )



    prd_state = {
        "software_requirement": state.get("software_requirement", ""),
        "prd_edit_feedback": state.get("prd_edit_feedback", ""),
        "prd_original_content": state.get("prd_content", ""),
    }

    logger.info(f"PRD生成 - 软件需求: {prd_state['software_requirement'][:200] if prd_state['software_requirement'] else 'N/A'}...")
    if prd_state['prd_edit_feedback']:
        logger.info(f"PRD修改 - 修改要求: {prd_state['prd_edit_feedback'][:200]}...")

    invoke_messages = apply_prompt_template("prd", prd_state, configurable)

    try:
        llm = get_llm(configurable.prd_model)
        logger.info(f"PRD生成 - 调用LLM模型: {configurable.prd_model}")
        logger.info("PRD生成 - 开始流式接收响应")

        chunks = []
        async for chunk in llm.astream(invoke_messages):
            chunk_content = chunk.content if hasattr(chunk, 'content') else str(chunk)
            chunks.append(chunk_content)

            if chunk_content:
                writer({
                    "event": EventType.MSG_CHUNK,
                    "data": {
                        "msg_id": message_id,
                        "session_id": generate_id(),
                        "content": chunk_content,
                        "end": False,
                    },
                })

        prd_content = ''.join(chunks)
        logger.info(f"PRD生成 - LLM返回内容长度: {len(prd_content)}")
    except Exception as e:
        logger.exception(f"PRD generation failed: {e}")
        raise e

    logger.info(f"PRD生成完成，内容长度: {len(prd_content)}")
    logger.info("=" * 50)
    logger.info(">>> PRD生成节点执行完成 <<<")
    logger.info("=" * 50)
    message.content = prd_content

    is_edit_request = state.get("prd_edit_feedback") is not None

    if is_edit_request:
        logger.info("这是修改请求，跳转到版本对比节点")
        return Command(
            update={
                "prd_candidate": prd_content,
                "prd_original_backup": state.get("prd_content", ""),
            },
            goto="prd_compare"
        )
    else:
        return Command(
            update={
                "messages": [message],
                "prd_content": prd_content,
            },
            goto="prd_human_feedback"
        )


def prd_compare_node(
    state: PrdState,
    writer: StreamWriter,
) -> Command[Literal["prd_human_feedback", "prd_redisplay", "__end__"]]:
    logger.info("Entering PRD version comparison node")
    
    prd_candidate = state.get("prd_candidate", "")
    original_prd = state.get("prd_original_backup", "") # 使用 PRD 原本的内容作为对比
    
    if not original_prd:
        original_prd = state.get("prd_content", "")

    message_id = generate_id()
    writer(
        {
            "event": EventType.MSG_FORM,
            "data": {
                "msg_id": message_id,
                "content": prd_candidate,
                "type": "PRD_COMPARE",
                "original_prd": original_prd,
                "interrupt": True,
            },
        }
    )
    
    feedback_message: HumanMessage = interrupt("Please select PRD version.")
    feedback = json.loads(feedback_message.content)
    action = feedback.get("action")
    
    logger.info(f"prd_compare_node received action: {action}")

    if action == ResumeAction.END:
        return Command(goto="__end__")
    elif action == ResumeAction.SELECT_ORIGINAL:
        logger.info("User selected original PRD version")
        return Command(
            update={
                "prd_edit_feedback": None,
                "prd_candidate": None,
                # prd_content 保持不变，还是原来的
            },
            goto="prd_redisplay"
        )
    elif action == ResumeAction.SELECT_REWRITE:
        logger.info("User selected rewritten PRD version")
        return Command(
            update={
                "prd_content": prd_candidate,
                "prd_edit_feedback": None,
                "prd_candidate": None,
            },
            goto="prd_redisplay"
        )
    else:
        raise TypeError(
            f"Interrupt value of {feedback} is not supported for PRD version selection."
        )
