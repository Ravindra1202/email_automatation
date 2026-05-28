# app/nodes/calendar_nodes.py

from datetime import datetime
from app.models.state import WorkflowStatus,EmailState
from app.agents.calendar_agents import missing_info_chain, extract_event_details_chain,classify_calendar_intent_chain
from langgraph.types import interrupt
from langgraph.graph import END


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
        print("calling intent", intent)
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

async def create_event_node(state:EmailState):
    print("create Event call")
    return {
        "event_title": "Dummy Meeting",
        "event_date": "2026-05-30",
        "event_time": "11:00 AM",
        "participants": ["test@gmail.com"],
    }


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

async def check_missing_info_node(state:EmailState):

    missing_fields = []

    if not state.get("event_title"):
        missing_fields.append("event_title")

    if not state.get("event_date"):
        missing_fields.append("event_date")

    if not state.get("event_time"):
        missing_fields.append("event_time")

    if missing_fields:
        return {
            "missing_info": True,
            "missing_fields": missing_fields,
        }

    return {
        "missing_info": False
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

async def conflict_check_node(state:EmailState):

    # Dummy conflict logic

    event_time = state.get("event_time")

    if event_time == "11:00 AM":

        return {
            "has_conflict": True,
            "conflict_reason": "Already booked at 11:00 AM"
        }

    return {
        "has_conflict": False
    }


# =========================================================
# SUGGEST ALTERNATIVE
# =========================================================

async def suggest_alternative_node(state:EmailState):

    return {
        "suggested_date": "2026-05-30",
        "suggested_time": "02:00 PM",
        "reply": "Suggested alternative time slot"
    }


# =========================================================
# REWRITE EVENT
# =========================================================

async def rewrite_event_node(state:EmailState):

    return {
        "event_summary": (
            f"Meeting scheduled on "
            f"{state.get('suggested_date')} at "
            f"{state.get('suggested_time')}"
        )
    }


# =========================================================
# CONFIRM EVENT (HITL)
# =========================================================

async def confirm_event_node(state:EmailState):

    return {
        "workflow_status": WorkflowStatus.WAITING_FOR_CONFIRMATION,
        "reply": (
            "Do you want to confirm this meeting?"
        )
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

    print(f"[ask_missing_info_node] user replied → '{user_reply}'")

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

async def ask_attendee_node(state:EmailState):
    current_participants = state.get("participants") or []

    # Build a context-aware prompt
    if current_participants:
        prompt_msg = (
            f"I have {', '.join(current_participants)} added so far.\n"
            "Please add more attendee emails, or type 'done' to continue."
        )
    else:
        prompt_msg = (
            f"Who should be invited to **{state.get('event_title', 'this meeting')}**?\n"
            "Please enter one or more email addresses (comma-separated), or type 'none' to skip."
        )

    # ⏸ PAUSE — wait for user to provide attendee emails
    user_reply: str = interrupt({
        "type":    "attendee_collection",
        "message": prompt_msg,
        "hint":    "Enter email addresses or 'done' / 'none'",
    })

    print(f"[ask_attendee_node] user replied → '{user_reply}'")

    normalized = user_reply.strip().lower()

    # User skips attendees
    if normalized in ("none", "skip", "no one", ""):
        return {
            "participants":        [],
            "attendees_confirmed": True,
        }

    # User is done adding attendees
    if normalized in ("done", "ok", "yes", "finish"):
        return {
            "participants":        current_participants,
            "attendees_confirmed": True,
        }

    # Parse emails from the reply (simple split — upgrade with regex if needed)
    import re
    found_emails = re.findall(r"[\w.\-+]+@[\w.\-]+\.[a-zA-Z]{2,}", user_reply)

    if found_emails:
        all_participants = list(set(current_participants + found_emails))
        return {
            "participants":        all_participants,
            "attendees_confirmed": True,   # at least one email collected → proceed
        }

    # No valid email found — loop back and ask again
    return {
        "participants":        current_participants,
        "attendees_confirmed": False,
        "reply": "I couldn't find a valid email address. Please try again.",
    }



# =========================================================
# CONDITIONAL EDGE FUNCTIONS
# =========================================================

def after_calendar_action(state:EmailState) -> str:
    """Route calendar_node → correct action node."""
    action = state["calendar_action"]
    print("after_calendar_action action---->>" , action)

    if action == "create_event":  return "create_event_node"
    if action == "fetch_events":  return "fetch_events_node"
    if action == "modify_event":  return "modify_event_node"
    if action == "delete_event":  return "delete_event_node"
    return END


def after_missing_info(state:EmailState) -> str:
    """
    check_missing_info_node → ask_missing_info_node  (fields still empty)
                            → conflict_check_node    (all fields present)
    """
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


def after_attendee_collection(state:EmailState) -> str:
    """
    ask_attendee_node → rewrite_event_node   (at least one email confirmed)
                      → ask_attendee_node    (loop — no valid email yet)
    """
    if state.get("attendees_confirmed"):
        return "rewrite_event_node"
    return "ask_attendee_node"


def after_confirm_event(state:EmailState) -> str:
    """
    confirm_event_node → send_event_node  (user said yes)
                       → END             (user said no)
    """
    if state.get("user_confirmation") == "yes":
        return "send_event_node"
    return END