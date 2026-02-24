from enum import Enum

class Stage(str, Enum):
    """deepresearch运行阶段"""

    COORDINATOR = "coordinator"
    PLAN = "plan"  # 规划
    RESEARCH = "research"  # 研究
    REPORT = "report"  # 报告
    COMPLETED = "completed"  # 已完成
    CANCELLED = "cancelled"  # 已取消

class EventType(str, Enum):
    MSG_CHUNK = "msg_chunk"
    MSG_USER = "msg_user"
    MSG_FORM = "msg_form"
    MSG_STEP = "msg_step"  # used in planner steps
    MSG_ERROR = "msg_error"  # structured error event
    TOOL_CALL = "tool_call"
    TOOL_CALL_RESULT = "tool_call_result"
    TOOL_CALL_RESULT_CHUNK = "tool_call_result_chunk"
    REPORT_TITLE = "report_title"
    REPORT_CHUNK = "report_chunk"
    FILE = "file"  # generic file event (replaces report_file)
    SESSION_STATUS = "session_status"
    SESSION_TITLE = "session_title"