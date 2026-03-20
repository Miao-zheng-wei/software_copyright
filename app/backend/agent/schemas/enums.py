from enum import Enum


class Stage(str, Enum):
    COORDINATOR = "coordinator"
    PLAN = "plan"
    MANUAL = "manual"
    CODE = "code"
    ARCHIVE = "archive"


class EventType(str, Enum):
    MSG_CHUNK = "msg_chunk"
    MSG_USER = "msg_user"
    MSG_FORM = "msg_form"
    MSG_STEP = "msg_step"
    MSG_ERROR = "msg_error"
    TOOL_CALL = "tool_call"
    TOOL_CALL_RESULT = "tool_call_result"
    TOOL_CALL_RESULT_CHUNK = "tool_call_result_chunk"
    REPORT_TITLE = "report_title"
    REPORT_CHUNK = "report_chunk"
    FILE = "file"
    SESSION_STATUS = "session_status"
    SESSION_TITLE = "session_title"
    MSG_FILE = "msg_file"
    FORM_DATA = "form_data"
    IMAGE_UPLOAD = "image_upload"
    HTML_STREAM_CHUNK = "html_stream_chunk"


class ResumeAction(str, Enum):
    ACCEPT = "ACCEPT"
    EDIT = "EDIT"
    END = "END"
    SELECT_ORIGINAL = "SELECT_ORIGINAL"
    SELECT_REWRITE = "SELECT_REWRITE"
    APPROVE = "APPROVE"
    REJECT = "REJECT"
