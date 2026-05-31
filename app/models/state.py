from typing import Annotated, Optional
from typing_extensions import TypedDict
from enum import Enum
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage
from pydantic import BaseModel


# ── Workflow stages ────────────────────────────────────────
class WorkflowStatus(str, Enum):
    STARTED                     = "STARTED"
    AWAITING_REVIEW             = "AWAITING_REVIEW"
    AWAITING_RECIPIENT          = "AWAITING_RECIPIENT"
    AWAITING_CONFIRMATION       = "AWAITING_CONFIRMATION"
    SENT                        = "SENT"
    DRAFT_SAVED                 = "DRAFT_SAVED"
    REJECTED                    = "REJECTED"
    CANCELLED                   = "CANCELLED"
    COMPLETED                   = "COMPLETED"
    CONFIRMED                   = 'CONFIRMED'

    # Calendar workflow statuses
    CHECKING_MISSING_INFO      = "CHECKING_MISSING_INFO"
    AWAITING_EVENT_DETAILS      = "AWAITING_EVENT_DETAILS"
    AWAITING_SLOT_SELECTION     = "AWAITING_SLOT_SELECTION"
    AWAITING_EVENT_CONFIRMATION = "AWAITING_EVENT_CONFIRMATION"
    EVENT_CREATED               = "EVENT_CREATED"
    EVENT_UPDATED               = "EVENT_UPDATED"
    EVENT_CANCELLED             = "EVENT_CANCELLED"
    CONFLICT_CHECK_NODE              = "CONFLICT_CHECK_NODE"
    NO_CONFLICT                 = "NO_CONFLICT"
    # HITL pause for calendar confirm
    WAITING_FOR_CONFIRMATION    = "WAITING_FOR_CONFIRMATION"
   


class EmailState(TypedDict, total=False):
    messages: Annotated[list[BaseMessage], add_messages]

    session_id:       str
    user_query:       str

    # Email
    subject:          str
    body:             str
    feedback:         str
    rewrite_count:    int
    recipient_email:  str
    emails:           list
    date_range:       dict
    intent:           str           # top-level intent: write_email / fetch_emails / calendar_node
    sub_intent:       str           # calendar sub-intent: create_event / fetch_events / modify_event / delete_event

    # Workflow control
    workflow_status:  WorkflowStatus
    reply:            str

    # Calendar routing
    calendar_action:  str

    # Event fields
    event_id:         str
    event_title:      str
    event_description: str
    event_date:       str
    event_time:       str
    event_end_time:   str
    event_duration:   int
    timezone:         str
    location:         str
    meeting_link:     str

    # Participants
    participants:     list[str]
    organizer_email:  str

    # Availability
    available_slots:  list
    selected_slot:    str
    suggested_date:   str
    suggested_time:   str

    # Conflict management
    has_conflict:     bool
    conflict_reason:  str
    conflicting_events: list

    # Missing info
    missing_info:     bool
    missing_fields:   list[str]

    # Calendar results
    events:           list
    event_summary:    str
    generated_event_payload: dict

    # HITL
    attendees_confirmed: bool   # True once ask_attendee_node has a valid email
    user_confirmation: str

    calendar_provider: str
    # Calendar
    calendar_intent: str

    event_start: str
    event_end: str
    attendees: list


# ── API shapes ──────────────────────────────────────────────
class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message:    str


class EmailItem(BaseModel):
    date:       str
    subject:    str
    body:       str
    from_email: str


class ChatResponse(BaseModel):
    session_id:          str
    reply:               str
    status:              WorkflowStatus
    subject:             Optional[str]  = None
    body:                Optional[str]  = None
    requires_input:      bool           = False
    input_hint:          Optional[str]  = None
    emails:              Optional[list] = None
    events:              Optional[list] = None
    event_summary:       Optional[str]  = None
    available_slots:     Optional[list] = None
    conflicting_events:  Optional[list] = None
    sub_intent:          str=None


class CalendarEventItem(BaseModel):
    event_id:    Optional[str]       = None
    title:       str
    description: Optional[str]       = None
    date:        str
    time:        str
    end_time:    Optional[str]       = None
    participants: Optional[list[str]] = []
    location:    Optional[str]       = None
    meeting_link: Optional[str]      = None