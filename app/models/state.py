# ============================================================
#
#  WHAT YOU LEARN HERE:
#  - LangGraph passes ONE state dict through every node
#  - TypedDict defines what fields that state can have
#  - Enums make your workflow stages readable and safe
#  - Pydantic models are used for API request/response shapes
# ============================================================

from typing import Annotated, Optional
from typing_extensions import TypedDict
from enum import Enum
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage
from pydantic import BaseModel


# ── Workflow stages ────────────────────────────────────────
class WorkflowStatus(str, Enum):
    STARTED               = "STARTED"
    AWAITING_REVIEW       = "AWAITING_REVIEW"       # waiting for approve/reject/modify
    AWAITING_RECIPIENT    = "AWAITING_RECIPIENT"    # waiting for email address
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION" # waiting for final yes/no
    SENT                  = "SENT"
    DRAFT_SAVED           = "DRAFT_SAVED"
    REJECTED              = "REJECTED"
    CANCELLED             = "CANCELLED"
    COMPLETED             = "COMPLETED"             # for fetch_emails operation


# ── The single state object passed through every node ──────
#
#  Think of this as the "memory" of your agent.
#  Every node reads from it and writes back to it.
#
class EmailState(TypedDict, total=False):
    # Conversation history (LangGraph manages append automatically)
    messages: Annotated[list[BaseMessage], add_messages]

    session_id:       str
    user_query:       str           # what the user asked for

    # Email content
    subject:          str
    body:             str

    # Review loop
    feedback:         str           # user's correction instructions
    rewrite_count:    int           # guard against infinite loops

    # Sending
    recipient_email:  str

    # Fetching emails
    emails:           list          # fetched emails list
    date_range:       dict          # {"start": "DD-MM-YYYY", "end": "DD-MM-YYYY"}
    intent:           str           # "write_email" or "fetch_emails"

    # Workflow control
    workflow_status:  WorkflowStatus
    reply:            str           # the message shown back to the user


# ── API shapes (what goes in/out of your FastAPI endpoints) ─
class ChatRequest(BaseModel):
    session_id: Optional[str] = None   # None = start a new session
    message:    str


class EmailItem(BaseModel):
    date: str
    subject: str
    body: str
    from_email: str

class ChatResponse(BaseModel):
    session_id:      str
    reply:           str
    status:          WorkflowStatus
    subject:         Optional[str] = None
    body:            Optional[str] = None
    requires_input:  bool = False
    input_hint:      Optional[str] = None  # tells UI what to ask next
    emails:          Optional[list] = None  # for fetch_emails results
