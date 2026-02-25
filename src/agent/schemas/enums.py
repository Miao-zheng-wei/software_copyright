from enum import Enum

class Stage(str, Enum):
    """软件版权系统运行阶段"""

    COORDINATOR = "coordinator"
    PLAN = "plan"  # 规划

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


class ResumeAction(str, Enum):
    """用户反馈动作类型"""
    ACCEPT = "accept"  # 接受
    EDIT = "edit"  # 修改
    END = "end"  # 结束/取消