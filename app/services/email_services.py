# # ============================================================
# #
# #  WHAT YOU LEARN HERE:
# #  - A "service" layer sits between your routes and your graph
# #  - It handles session IDs, starting vs resuming runs
# #  - Command(resume=...) is how you send a reply back into
# #    a paused LangGraph interrupt()
# # ============================================================

import uuid
from langgraph.types import Command
from langchain_core.messages import HumanMessage

from app.models.state import EmailState, WorkflowStatus, ChatResponse
from app.nodes.graph import compiled_graph


# Statuses where the graph is paused waiting for human input
WAITING_STATUSES = {
    WorkflowStatus.AWAITING_REVIEW,
    WorkflowStatus.AWAITING_RECIPIENT,
    WorkflowStatus.AWAITING_CONFIRMATION,
    WorkflowStatus.AWAITING_EVENT_DETAILS,
    WorkflowStatus.AWAITING_SLOT_SELECTION,
    WorkflowStatus.WAITING_FOR_CONFIRMATION,
}

HINT_MAP = {
    WorkflowStatus.AWAITING_REVIEW:       "approve · reject · or describe changes",
    WorkflowStatus.AWAITING_RECIPIENT:    "Enter recipient email address",
    WorkflowStatus.AWAITING_CONFIRMATION: "confirm_send · save_draft · cancel",
    WorkflowStatus.AWAITING_EVENT_DETAILS: "Provide missing event details",
    WorkflowStatus.AWAITING_SLOT_SELECTION: "Provide new date/time or type 'cancel'",
    WorkflowStatus.WAITING_FOR_CONFIRMATION: "Type 'yes' to confirm or 'no' to cancel",
}


async def handle_chat(
    session_id: str | None,
    message: str,
) -> ChatResponse:

    is_new = session_id is None

    session_id = session_id or str(uuid.uuid4())

    config = {
        "configurable": {
            "thread_id": session_id
        }
    }

    # ========================================================
    # START NEW FLOW
    # ========================================================

    if is_new:

        initial_state: EmailState = {
            "user_query": message,
            "messages": [HumanMessage(content=message)],
            "workflow_status": WorkflowStatus.STARTED,
            "rewrite_count": 0,
        }

        result = await compiled_graph.ainvoke(
            initial_state,
            config=config,
        )

        state = result

    # ========================================================
    # RESUME FLOW
    # ========================================================

    else:

        await compiled_graph.ainvoke(
            Command(resume=message),
            config=config,
        )

        snapshot = compiled_graph.get_state(config)

        state = snapshot.values

    # ========================================================
    # RESPONSE FLAGS
    # ========================================================

    status = state.get(
        "workflow_status",
        WorkflowStatus.STARTED,
    )

    waiting = status in WAITING_STATUSES

    # ========================================================
    # RETURN CLEAN RESPONSE
    # ========================================================

    return ChatResponse(

        session_id=session_id,

        reply=state.get(
            "reply",
            "",
        ),

        status=status,

        requires_input=waiting,

        input_hint=(
            HINT_MAP.get(status)
            if waiting else None
        ),

        # intents
        intent=state.get("intent"),
        sub_intent=state.get("sub_intent"),

        # email
        subject=state.get("subject"),
        body=state.get("body"),
        emails=state.get("emails"),

        # calendar
        events=state.get("events"),
        event_summary=state.get("event_summary"),

        # advanced calendar
        available_slots=state.get("available_slots"),
        conflicting_events=state.get("conflicting_events"),
)
