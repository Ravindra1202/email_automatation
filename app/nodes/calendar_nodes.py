# app/nodes/calendar_nodes.py

from datetime import datetime
from app.models.state import WorkflowStatus,EmailState
from app.agents.calendar_agents import missing_info_chain, extract_event_details_chain,classify_calendar_intent_chain
from langgraph.types import interrupt
from langgraph.graph import END
from app.tools.email_tools import validate_email


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")



# =========================================================
# CALENDAR NODE
# =========================================================

async def calendar_node(state:EmailState):

    intent = await classify_calendar_intent_chain.ainvoke({"message": state["user_query"]})
    print('calendar intent-->>' , intent)
    intent = intent.strip().lower()
    parent_intent =state['intent']

    if intent == "cancel":
        return {
            "sub_intent": intent,
            "calendar_action": intent,
            "workflow_status": WorkflowStatus.CANCELLED,
            "reply": "No problem! Workflow cancelled. 👋",
        }
    
    if intent in ("create_event", "fetch_events", "modify_event", "delete_event"):
        return {
            "intent": parent_intent,
            "sub_intent": intent,
            "calendar_action": intent,
            "workflow_status": WorkflowStatus.STARTED,
        }

    return {
        "intent": 'Unknown',
        "sub_intent": intent,
        "calendar_action": intent,
        "workflow_status": WorkflowStatus.CANCELLED,
        "reply": (
            "I can help you with:\n"
            "- Writing emails\n"
            "- Fetching emails by date range\n\n"
            "Example:\n"
            "- Write a leave email\n"
            "- Get emails from 01-01-2026 to 10-01-2026"
        ),
    }


# =========================================================
# CREATE EVENT NODE
# =========================================================

async def create_event_node(state: EmailState):

    message = state["user_query"]
    # ==========================================
    # Extract event details from user query
    # ==========================================

    extracted = await extract_event_details_chain.ainvoke({
        "message": message,
        "today_date": _today(),
    })

    # ==========================================
    # Safely read extracted fields
    # ==========================================

    event_title = extracted.event_title if extracted.event_title else None
    event_date  = extracted.event_date if extracted.event_date else None
    event_time  = extracted.event_time if extracted.event_time else None
    duration    = extracted.duration if extracted.duration else None
    participants = extracted.participants if extracted.participants else []
    location    = extracted.location if extracted.location else None
    notes       = extracted.notes if extracted.notes else None

    # ==========================================
    # Find missing required fields
    # ==========================================

    missing_fields = []

    if not event_title:
        missing_fields.append("event_title")

    if not event_date:
        missing_fields.append("event_date")

    if not event_time:
        missing_fields.append("event_time")

    # ==========================================
    # Build reply
    # ==========================================

    if missing_fields:

        reply = await missing_info_chain.ainvoke({

            "messages": message,

            "missing_fields": missing_fields,

            "event_title": event_title or "Not provided",

            "event_date": event_date or "Not provided",

            "event_time": event_time or "Not provided",

        })

        workflow_status = WorkflowStatus.STARTED

    else:

        reply = (
            f"Got it. Scheduling '{event_title}' "
            f"on {event_date} at {event_time}."
        )

        workflow_status = WorkflowStatus.COMPLETED

    # ==========================================
    # SAVE EVERYTHING INTO STATE
    # ==========================================

    return {

        "event_title": event_title,
        "event_date": event_date,
        "event_time": event_time,
        "duration": duration,
        "participants": participants,
        "location": location,
        "notes": notes,

        "missing_info": len(missing_fields) > 0,
        "missing_fields": missing_fields,

        "workflow_status": workflow_status,

        "reply": reply,
    }



# =========================================================
# CREATE EVENT NODE
# =========================================================

async def validate_missing_info_node(state: EmailState):

    user_reply = state.get("user_query", "")

    extracted = await extract_event_details_chain.ainvoke({
        "message": user_reply,
        "today_date": _today(),
    })

    updates = {}

    # Fill only missing fields
    if "event title" in state.get("missing_fields", []):
        if extracted.event_title:
            updates["event_title"] = extracted.event_title

    if "date" in state.get("missing_fields", []):
        if extracted.event_date:
            updates["event_date"] = extracted.event_date

    if "time" in state.get("missing_fields", []):
        if extracted.event_time:
            updates["event_time"] = extracted.event_time

    # Recheck missing info
    remaining_missing = []

    if not updates.get("event_title") and not state.get("event_title"):
        remaining_missing.append("event title")

    if not updates.get("event_date") and not state.get("event_date"):
        remaining_missing.append("date")

    if not updates.get("event_time") and not state.get("event_time"):
        remaining_missing.append("time")

    # Still missing
    if remaining_missing:

        updates["missing_info"] = True
        updates["missing_fields"] = remaining_missing
        updates["workflow_status"] = WorkflowStatus.AWAITING_EVENT_DETAILS

        updates["reply"] = (
            f"Still missing: {', '.join(remaining_missing)}"
        )

        return updates

    # All fields collected
    updates["missing_info"] = False
    updates["missing_fields"] = []
    updates["workflow_status"] = WorkflowStatus.CHECKING_MISSING_INFO

    return updates
# =========================================================
# FETCH EVENTS NODE
# =========================================================

async def fetch_events_node(state:EmailState):

    return {
        "events": [
            {
                "title": "Team Sync",
                "date": "2026-05-30",
                "time": "11:00 AM",
            },
            {
                "title": "Client Meeting",
                "date": "2026-05-31",
                "time": "03:00 PM",
            },
        ],
        "reply": "Fetched calendar events successfully"
    }


# =========================================================
# MODIFY EVENT NODE
# =========================================================

async def modify_event_node(state:EmailState):

    return {
        "reply": "Event modified successfully"
    }


# =========================================================
# DELETE EVENT NODE
# =========================================================

async def delete_event_node(state:EmailState):

    return {
        "reply": "Event deleted successfully"
    }


# =========================================================
# CHECK MISSING INFO
# =========================================================


# =========================================================
# CHECK MISSING INFO
# =========================================================

async def check_missing_info_node(state: EmailState):


    # ==========================================
    # Required fields for creating event
    # ==========================================

    required_fields = [
        "event_title",
        "event_date",
        "event_time",
    ]

    # ==========================================
    # Find missing fields dynamically
    # ==========================================

    missing_fields = []

    for field in required_fields:

        value = state.get(field)

        # None, "", [] all treated as missing
        if not value:
            missing_fields.append(field)


    # ==========================================
    # If fields are missing
    # ==========================================

    if missing_fields:

        readable_fields = [
            field.replace("event_", "")
            for field in missing_fields
        ]

        return {

            "missing_info": True,

            "missing_fields": missing_fields,

            "workflow_status":
                WorkflowStatus.AWAITING_EVENT_DETAILS,

            "reply": (
                "Please provide the following details: "
                + ", ".join(readable_fields)
            ),
        }

    # ==========================================
    # All details exist
    # ==========================================

    return {

        "missing_info": False,

        "missing_fields": [],

        "workflow_status":
            WorkflowStatus.CONFLICT_CHECK_NODE,

        "reply":
            "All required meeting details are available.",
    }


# =========================================================
# VALIDATE MISSING INFO
# =========================================================

async def validate_missing_info_node(state:EmailState):

    return {
        "reply": "Missing information validated"
    }


# =========================================================
# CONFLICT CHECK
# =========================================================
async def conflict_check_node(state: EmailState):

    event_time = state.get("event_time")
    event_date = state.get("event_date")

    # ==========================================
    # Dummy conflict logic
    # ==========================================

    if event_time == "11:00 AM":

        # ==========================================
        # Fetch available slots internally
        # ==========================================

        available_slots = await get_available_slots(
            event_date=event_date,
            duration=state.get("duration"),
        )

        return {

            "has_conflict": True,

            "conflict_reason": (
                f"You already have a meeting on "
                f"{event_date} at {event_time}"
            ),

            "available_slots": available_slots,

            "workflow_status":
                WorkflowStatus.AWAITING_SLOT_SELECTION,

            "reply": (
                f"A meeting is already scheduled on "
                f"{event_date} at {event_time}."
            ),
        }

    return {

        "has_conflict": False,
        "available_slots": [],
        "workflow_status":
            WorkflowStatus.AWAITING_RECIPIENT,

        "reply":(
            f"Great! The selected meeting time " f"{event_date} at {event_time} is available.")
    }

# =========================================================
# SUGGEST ALTERNATIVE NODE
# =========================================================
async def suggest_alternative_node(state: EmailState):

 
    # ==========================================
    # Example available slots
    # ==========================================

    available_slots = [
        {
            "date": "2026-06-30",
            "time": "02:00 PM",
        },
        {
            "date": "2026-06-30",
            "time": "04:00 PM",
        },
        {
            "date": "2026-07-01",
            "time": "05:00 AM",
        },
    ]

    # ==========================================
    # Create natural readable slots
    # ==========================================

    slot_text = "\n".join([
        f"- {slot['date']} at {slot['time']}"
        for slot in available_slots
    ])

    # ==========================================
    # HITL interrupt
    # ==========================================

    user_reply = interrupt({
        "type": "slot_selection",

        "message": (
            f"A meeting is already scheduled on "
            f"{state.get('event_date')} at "
            f"{state.get('event_time')}.\n\n"

            f"Here are some available slots:\n"
            f"{slot_text}\n\n"

            f"You can:\n"
            f"- choose one of these times\n"
            f"- suggest another date/time\n"
            f"- type cancel"
        ),

        "available_slots": available_slots,

        "hint":
            "Example: 'Tomorrow at 4 PM' or 'Cancel'",
    })

    user_reply = str(user_reply).strip()

    # ==========================================
    # CANCEL WORKFLOW
    # ==========================================

    if user_reply.lower() == "cancel":

        return {

            "workflow_status":
                WorkflowStatus.CANCELLED,

            "reply":
                "Meeting scheduling cancelled.",

            "available_slots": [],
        }

    # ==========================================
    # Extract natural language date/time
    # ==========================================

    extracted = await extract_event_details_chain.ainvoke({
        "message": user_reply,
        "today_date": _today(),
    })

    # ==========================================
    # Validate extracted values
    # ==========================================

    if not extracted.event_date or not extracted.event_time:

        return {

            "workflow_status":
                WorkflowStatus.AWAITING_SLOT_SELECTION,

            "reply": (
                "I couldn't understand the new date/time.\n"
                "Please try something like:\n"
                "- Tomorrow at 4 PM\n"
                "- 2026-06-05 3PM\n"
                "- Next Monday 11 AM"
            ),

            "available_slots": available_slots,
        }

    # ==========================================
    # Update meeting details
    # ==========================================

    return {

        "event_date": extracted.event_date,

        "event_time": extracted.event_time,

        "workflow_status":
            WorkflowStatus.CONFLICT_CHECK_NODE,

        "reply": (
            f"Okay, checking availability for "
            f"{extracted.event_date} at "
            f"{extracted.event_time}..."
        ),
    }


async def get_available_slots(
    event_date: str,
    duration: str | None = None,
):
    """
    Later:
    - Google Calendar freebusy API
    - Outlook calendar
    - Exchange
    """

    return [
        {
            "date": "2026-06-30",
            "time": "02:00 PM",
        },
        {
            "date": "2026-06-30",
            "time": "04:00 PM",
        },
        {
            "date": "2026-07-01",
            "time": "05:00 PM",
        },
    ]

# =========================================================
# CONFIRM EVENT (HITL)
# =========================================================
async def confirm_event_node(state: EmailState):

    user_reply = interrupt({
        "type": "confirmation",

        "message": (
            f"Please confirm the meeting.\n\n"
            f"Title: {state.get('event_title')}\n"
            f"Date: {state.get('event_date')}\n"
            f"Time: {state.get('event_time')}\n"
            f"Attendees: {', '.join(state.get('participants', []))}\n\n"
            f"Type:\n"
            f"- confirm_send\n"
            f"- cancel"
        ),

        "hint": "confirm_send or cancel",
    })

    user_reply = str(user_reply).strip().lower()

    # ==========================================
    # Confirm
    # ==========================================

    if user_reply == "confirm_send":

        return {

            "user_confirmation": "yes",

            "workflow_status":
                WorkflowStatus.CONFIRMED,

            "reply":
                "Meeting confirmed. Sending calendar invite...",
        }

    # ==========================================
    # Cancel
    # ==========================================

    return {

        "user_confirmation": "no",

        "workflow_status":
            WorkflowStatus.CANCELLED,

        "reply":
            "Meeting scheduling cancelled.",
    }

# =========================================================
# SEND EVENT
# =========================================================

async def send_event_node(state:EmailState):

    return {
        "workflow_status": WorkflowStatus.COMPLETED,
        "reply": "Calendar invite sent successfully"
    }


# =========================================================
# ASK MISSING INFO NODE  ⏸  (HITL — interrupt_before)
#
# Asks the user for the missing fields.
# After the user replies the graph resumes here, extracts the
# new values, clears the missing flags, then loops BACK to
# check_missing_info_node to re-validate.
# =========================================================

async def ask_missing_info_node(state:EmailState):
    # 1. Generate a natural-language question
    question = await missing_info_chain.ainvoke({
        "missing_fields": state.get("missing_fields", []),
        "event_title":    state.get("event_title")  or "not provided",
        "event_date":     state.get("event_date")   or "not provided",
        "event_time":     state.get("event_time")   or "not provided",
        "participants":   state.get("participants")  or [],
    })

    # 2. ⏸ PAUSE — LangGraph suspends here; the HTTP response is returned
    #            to the client with requires_input=True + the question.
    #            When the user replies, the graph resumes from this point.
    user_reply: str = interrupt({
        "type":    "missing_info",
        "message": question,
        "hint":    "Please provide the missing details",
    })

    # 3. Re-extract structured data from the user's free-text reply
    extracted = await extract_event_details_chain.ainvoke({
        "user_query": user_reply,
        "today_date": _today(),
    })

    updates: dict = {"missing_info": False, "missing_fields": []}

    if extracted.event_title:
        updates["event_title"] = extracted.event_title
    if extracted.event_date:
        updates["event_date"]  = extracted.event_date
    if extracted.event_time:
        updates["event_time"]  = extracted.event_time

    # 4. Hand back to check_missing_info_node to re-validate
    return updates


# =========================================================
# ASK ATTENDEE NODE  ⏸  (HITL — interrupt_before)
#
# Collects participant email addresses from the user.
# Loops back to itself until at least one valid email exists.
# =========================================================

async def ask_attendee_node(state: EmailState):

    # ==========================================
    # HITL pause
    # ==========================================

    user_input: str = interrupt({
        "type": "recipient",

        "message": (
            "Please enter attendee email addresses.\n"
            "You can enter multiple emails separated by commas."
        ),

        "hint":
            "Example: john@gmail.com, priya@company.com",
    })

    # ==========================================
    # Normalize input
    # ==========================================

    user_input = str(user_input).strip()

    # ==========================================
    # Cancel workflow
    # ==========================================

    if user_input.lower() == "cancel":

        return {
            "workflow_status": WorkflowStatus.CANCELLED,
            "reply": "Meeting scheduling cancelled.",
        }

    # ==========================================
    # Extract emails
    # ==========================================

    email_list = [
        email.strip()
        for email in user_input.split(",")
        if email.strip()
    ]

    # ==========================================
    # Validate emails
    # ==========================================

    valid_emails = []
    invalid_emails = []

    for email in email_list:

        is_valid = validate_email.invoke({
            "address": email
        })

        if is_valid:
            valid_emails.append(email)
        else:
            invalid_emails.append(email)

    # ==========================================
    # Invalid emails found
    # ==========================================

    if invalid_emails:

        return {

            "workflow_status":
                WorkflowStatus.AWAITING_RECIPIENT,

            "reply": (
                "These email addresses are invalid:\n"
                f"{', '.join(invalid_emails)}\n\n"
                "Please enter valid email addresses."
            ),
        }

    # ==========================================
    # No valid emails
    # ==========================================

    if not valid_emails:

        return {

            "workflow_status":
                WorkflowStatus.AWAITING_RECIPIENT,

            "reply":
                "Please provide at least one valid email address.",
        }

    # ==========================================
    # Success
    # ==========================================

    return {

        "participants": valid_emails,
        "attendees_confirmed": True,
        "workflow_status":
            WorkflowStatus.AWAITING_CONFIRMATION,

        "reply": (
            "Attendees added successfully:\n"
            f"{', '.join(valid_emails)}\n\n"
            "Ready to confirm the meeting."
        ),
    }

# =========================================================
# CONDITIONAL EDGE FUNCTIONS
# =========================================================

def after_calendar_action(state:EmailState) -> str:
    """Route calendar_node → correct action node."""
    action = state["calendar_action"]

    if action == "create_event":  return "create_event_node"
    if action == "fetch_events":  return "fetch_events_node"
    if action == "modify_event":  return "modify_event_node"
    if action == "delete_event":  return "delete_event_node"
    return END


def after_missing_info(state: EmailState) -> str:
    if state.get("missing_info"):
        return "ask_missing_info_node"
    
    return "conflict_check_node"

def after_conflict_check(state:EmailState) -> str:
    """
    conflict_check_node → suggest_alternative_node  (slot is taken)
                        → ask_attendee_node         (slot is free)
    """
    if state.get("has_conflict"):
        return "suggest_alternative_node"
    return "ask_attendee_node"

def after_attendee_collection(state: EmailState) -> str:

    if state.get("attendees_confirmed"):
        return "confirm_event_node"

    return "ask_attendee_node"


def after_confirm_event(state:EmailState) -> str:
    """
    confirm_event_node → send_event_node  (user said yes)
                       → END             (user said no)
    """
    if state.get("user_confirmation") == "yes":
        return "send_event_node"
    return END