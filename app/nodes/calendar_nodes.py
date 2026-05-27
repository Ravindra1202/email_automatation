# ============================================================
#  calendar_nodes.py
#  Every node in the calendar sub-graph + all edge functions.
#
#  FLOW:
#  calendar_node
#    ├── create_event_node → check_missing_info_node
#    │       missing? YES → validate_missing_info_node (HITL interrupt)
#    │                           └──→ conflict_check_node
#    │       missing? NO  → conflict_check_node
#    │                conflict? YES → suggest_alternative_node → rewrite_event_node
#    │                conflict? NO  → rewrite_event_node
#    │                                    └──→ confirm_event_node (HITL interrupt)
#    │                                              user says yes → send_event_node → END
#    │                                              user says no  → END
#    ├── fetch_events_node  → END
#    ├── modify_event_node  → check_missing_info_node  (same path as create)
#    └── delete_event_node  → END
# ============================================================

from datetime import datetime
from langgraph.types import interrupt
from langgraph.graph import END

from app.models.state import WorkflowStatus
from app.agents.calendar_agents import (
    classify_calendar_intent_chain,
    extract_event_details_chain,
    missing_info_chain,
    conflict_reply_chain,
    confirm_event_chain,
    final_reply_chain,
)


# =========================================================
# HELPER
# =========================================================

def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


# =========================================================
# CALENDAR ROUTER NODE
# Sets calendar_action based on LLM intent classification.
# =========================================================

async def calendar_node(state):
    result = await classify_calendar_intent_chain.ainvoke({
        "user_query": state.get("user_query", "")
    })
    action = result.strip().lower()

    print("result==>", result)
    
    if action in ("create_event", "fetch_events", "modify_event", "delete_event"):
        return {
            "calendar_action": action,
            "workflow_status": WorkflowStatus.STARTED,
        }

    return {
        "workflow_status": WorkflowStatus.CANCELLED,
        "reply": (
            "I can help you with calendar tasks like:\n"
            "- Schedule a meeting\n"
            "- Show my events\n"
            "- Update or cancel a meeting"
        ),
    }


# =========================================================
# CREATE EVENT NODE
# Extracts event details from the user query via LLM.
# =========================================================

async def create_event_node(state):
    extracted = await extract_event_details_chain.ainvoke({
        "user_query": state.get("user_query", ""),
        "today_date": _today(),
    })

    return {
        "event_title":   extracted.event_title,
        "event_date":    extracted.event_date,
        "event_time":    extracted.event_time,
        "participants":  extracted.participants or [],
        "location":      extracted.location,
        "event_description": extracted.notes,
    }


# =========================================================
# FETCH EVENTS NODE
# Returns a list of events (dummy data — swap with real API).
# =========================================================

async def fetch_events_node(state):
    # TODO: replace with real Google/Outlook calendar API call
    events = [
        {"title": "Team Sync",     "date": "2026-05-30", "time": "11:00 AM"},
        {"title": "Client Meeting","date": "2026-05-31", "time": "03:00 PM"},
    ]

    reply = await final_reply_chain.ainvoke({
        "action": "fetch_events",
        "result": str(events),
    })

    return {
        "events":          events,
        "workflow_status": WorkflowStatus.COMPLETED,
        "reply":           reply,
    }


# =========================================================
# MODIFY EVENT NODE
# Extracts updated fields from the user query.
# Then feeds into check_missing_info_node.
# =========================================================

async def modify_event_node(state):
    extracted = await extract_event_details_chain.ainvoke({
        "user_query": state.get("user_query", ""),
        "today_date": _today(),
    })

    return {
        "event_title": extracted.event_title,
        "event_date":  extracted.event_date,
        "event_time":  extracted.event_time,
    }


# =========================================================
# DELETE EVENT NODE
# Removes the event and returns a confirmation reply.
# =========================================================

async def delete_event_node(state):
    # TODO: call real calendar delete API here
    reply = await final_reply_chain.ainvoke({
        "action": "delete_event",
        "result": f"Event '{state.get('event_title', 'the event')}' deleted.",
    })

    return {
        "workflow_status": WorkflowStatus.EVENT_CANCELLED,
        "reply":           reply,
    }


# =========================================================
# CHECK MISSING INFO NODE
# Validates that all required fields are present.
# =========================================================

async def check_missing_info_node(state):
    missing_fields = []

    if not state.get("event_title"):
        missing_fields.append("event title")
    if not state.get("event_date"):
        missing_fields.append("date")
    if not state.get("event_time"):
        missing_fields.append("time")

    if missing_fields:
        return {
            "missing_info":   True,
            "missing_fields": missing_fields,
        }

    return {"missing_info": False}


# =========================================================
# VALIDATE MISSING INFO NODE  ⏸  (HITL)
# Asks the user for any missing fields, then re-validates.
# =========================================================

async def validate_missing_info_node(state):
    # Build a natural question via LLM
    question = await missing_info_chain.ainvoke({
        "missing_fields": state.get("missing_fields", []),
        "event_title":    state.get("event_title") or "not provided",
        "event_date":     state.get("event_date")  or "not provided",
        "event_time":     state.get("event_time")  or "not provided",
        "participants":   state.get("participants") or [],
    })

    # ⏸ PAUSE — wait for the user to fill in the missing info
    user_reply: str = interrupt({
        "type":    "missing_info",
        "message": question,
    })

    # Parse the user's reply to fill in the missing fields
    # (simple heuristic — swap with extract_event_details_chain for robustness)
    updates: dict = {}

    if "event_title" in state.get("missing_fields", []) or "event title" in state.get("missing_fields", []):
        updates["event_title"] = user_reply.strip()

    if "date" in state.get("missing_fields", []):
        updates["event_date"] = user_reply.strip()

    if "time" in state.get("missing_fields", []):
        updates["event_time"] = user_reply.strip()

    # Re-run extraction on the user's reply if multiple fields missing
    if len(state.get("missing_fields", [])) > 1:
        extracted = await extract_event_details_chain.ainvoke({
            "user_query": user_reply,
            "today_date": _today(),
        })
        if extracted.event_title:
            updates["event_title"] = extracted.event_title
        if extracted.event_date:
            updates["event_date"] = extracted.event_date
        if extracted.event_time:
            updates["event_time"] = extracted.event_time

    updates["missing_info"]   = False
    updates["missing_fields"] = []

    return updates


# =========================================================
# CONFLICT CHECK NODE
# Checks whether the requested slot is already occupied.
# =========================================================

async def conflict_check_node(state):
    # TODO: replace dummy logic with real calendar availability check
    event_time = state.get("event_time", "")

    if event_time == "11:00 AM":          # dummy conflict trigger
        return {
            "has_conflict":    True,
            "conflict_reason": f"You already have a meeting at {event_time}",
            "workflow_status": WorkflowStatus.CONFLICT_FOUND,
        }

    return {
        "has_conflict":    False,
        "workflow_status": WorkflowStatus.NO_CONFLICT,
    }


# =========================================================
# SUGGEST ALTERNATIVE NODE
# Picks an alternative slot and tells the user about it.
# =========================================================

async def suggest_alternative_node(state):
    # TODO: query real free-slot API; hardcoded for now
    suggested_date = state.get("event_date", "2026-05-30")
    suggested_time = "02:00 PM"

    reply = await conflict_reply_chain.ainvoke({
        "event_title":    state.get("event_title", "your meeting"),
        "event_date":     state.get("event_date", ""),
        "event_time":     state.get("event_time", ""),
        "conflict_reason": state.get("conflict_reason", ""),
        "suggested_date": suggested_date,
        "suggested_time": suggested_time,
    })

    return {
        "suggested_date": suggested_date,
        "suggested_time": suggested_time,
        "reply":          reply,
    }


# =========================================================
# REWRITE EVENT NODE
# Merges suggested slot (if any) into the final event summary.
# =========================================================

async def rewrite_event_node(state):
    # Use the suggested time if a conflict was resolved, otherwise original
    final_date = state.get("suggested_date") or state.get("event_date", "")
    final_time = state.get("suggested_time") or state.get("event_time", "")

    summary = (
        f"📅 {state.get('event_title', 'Meeting')}\n"
        f"📆 {final_date} at {final_time}\n"
    )

    if state.get("participants"):
        summary += f"👥 {', '.join(state['participants'])}\n"

    if state.get("location"):
        summary += f"📍 {state['location']}\n"

    return {"event_summary": summary}


# =========================================================
# CONFIRM EVENT NODE  ⏸  (HITL)
# Shows the event summary and waits for user yes/no.
# =========================================================

async def confirm_event_node(state):
    # Build a polished confirmation message via LLM
    confirm_msg = await confirm_event_chain.ainvoke({
        "event_title":  state.get("event_title", ""),
        "event_date":   state.get("suggested_date") or state.get("event_date", ""),
        "event_time":   state.get("suggested_time") or state.get("event_time", ""),
        "duration":     state.get("event_duration") or "not specified",
        "participants": state.get("participants")   or [],
        "location":     state.get("location")       or "not specified",
        "notes":        state.get("event_description") or "none",
    })

    # ⏸ PAUSE — wait for the user to confirm or cancel
    user_reply: str = interrupt({
        "type":    "event_confirmation",
        "message": confirm_msg,
        "hint":    "Reply: yes / no",
    })

    normalized = user_reply.strip().lower()

    if normalized in ("yes", "confirm", "y", "send", "ok"):
        return {"user_confirmation": "yes"}

    return {
        "user_confirmation": "no",
        "workflow_status":   WorkflowStatus.CANCELLED,
        "reply":             "Got it — the meeting was not scheduled.",
    }


# =========================================================
# SEND EVENT NODE
# Finalises and "sends" the calendar invite.
# =========================================================

async def send_event_node(state):
    # TODO: call real Google/Outlook create-event API here
    final_date = state.get("suggested_date") or state.get("event_date", "")
    final_time = state.get("suggested_time") or state.get("event_time", "")

    reply = await final_reply_chain.ainvoke({
        "action": "send_event",
        "result": (
            f"Event '{state.get('event_title')}' scheduled on "
            f"{final_date} at {final_time}. "
            f"Participants: {state.get('participants', [])}."
        ),
    })

    return {
        "workflow_status": WorkflowStatus.EVENT_CREATED,
        "reply":           reply,
    }


# =========================================================
# CONDITIONAL EDGE FUNCTIONS
# =========================================================

def after_calendar_action(state):
    """Route to the correct action node after calendar_node."""
    action = state.get("calendar_action")

    if action == "create_event":
        return "create_event_node"
    if action == "fetch_events":
        return "fetch_events_node"
    if action == "modify_event":
        return "modify_event_node"
    if action == "delete_event":
        return "delete_event_node"

    return END


def after_missing_info(state):
    """After checking for missing info: ask the user OR proceed."""
    if state.get("missing_info"):
        return "validate_missing_info_node"
    return "conflict_check_node"


def after_conflict_check(state):
    """After conflict check: suggest alternative OR go straight to rewrite."""
    if state.get("has_conflict"):
        return "suggest_alternative_node"
    return "rewrite_event_node"


def after_confirm_event(state):
    """After HITL confirmation: send the invite OR end."""
    if state.get("user_confirmation") == "yes":
        return "send_event_node"
    return END
