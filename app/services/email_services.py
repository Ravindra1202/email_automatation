# ============================================================
#
#  WHAT YOU LEARN HERE:
#  - A "service" layer sits between your routes and your graph
#  - It handles session IDs, starting vs resuming runs
#  - Command(resume=...) is how you send a reply back into
#    a paused LangGraph interrupt()
# ============================================================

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
}

HINT_MAP = {
    WorkflowStatus.AWAITING_REVIEW:       "approve · reject · or describe changes",
    WorkflowStatus.AWAITING_RECIPIENT:    "Enter recipient email address",
    WorkflowStatus.AWAITING_CONFIRMATION: "confirm_send · save_draft · cancel",
}


async def handle_chat(session_id: str | None, message: str) -> ChatResponse:
    """
    Single entry point for all chat messages.

    First message  → session_id is None → start fresh graph run
    Later messages → session_id exists  → resume from interrupt()
    """
    is_new = session_id is None
    session_id = session_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": session_id}}

    if is_new:
        # ── Start a brand new workflow ──────────────────────────
        initial_state: EmailState = {
            "user_query": message,
            "messages":   [HumanMessage(content=message)],
            "workflow_status": WorkflowStatus.STARTED,
            "rewrite_count": 0,
        }
        result = await compiled_graph.ainvoke(initial_state, config=config)
        state = result
    else:
        # ── Resume a paused workflow ────────────────────────────
        # Command(resume=...) sends the user's message into the
        # waiting interrupt() call inside the graph node
        print("compile graph")
        await compiled_graph.ainvoke(Command(resume=message), config=config)
        snapshot = compiled_graph.get_state(config)
        state = snapshot.values

    # ── Read current state and build response ───────────────────
    status = state.get("workflow_status", WorkflowStatus.STARTED)
    waiting = status in WAITING_STATUSES

    return ChatResponse(
        session_id=session_id,
        reply=state.get("reply", ""),
        status=status,
        subject=state.get("subject"),
        body=state.get("body"),
        emails=state.get("emails"),
        requires_input=waiting,
        input_hint=HINT_MAP.get(status) if waiting else None,
    )


