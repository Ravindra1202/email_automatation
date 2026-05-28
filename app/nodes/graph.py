import os
from pathlib import Path

from langgraph.graph import StateGraph, START, END
from pymongo import MongoClient
from langgraph.checkpoint.mongodb import MongoDBSaver

from app.models.state import EmailState

# ── Email nodes ───────────────────────────────────────────
from app.nodes.workflow_nodes import (
    classify_node,
    write_node,
    review_node,
    rewrite_node,
    recipient_node,
    confirm_node,
    send_node,
    save_draft_node,
    fetch_emails_nodes,
    after_classify,
    after_review,
    after_confirm,
)

# ── Calendar nodes ────────────────────────────────────────
from app.nodes.calendar_nodes import (
    calendar_node,
    create_event_node,
    fetch_events_node,
    modify_event_node,
    delete_event_node,
    check_missing_info_node,
    ask_missing_info_node,          # NEW — replaces validate_missing_info_node
    conflict_check_node,
    suggest_alternative_node,
    ask_attendee_node,              # NEW — collects participant emails
    rewrite_event_node,
    confirm_event_node,
    send_event_node,
    after_calendar_action,
    after_missing_info,
    after_conflict_check,
    after_attendee_collection,      # NEW
    after_confirm_event,
)


def build_graph():
    graph = StateGraph(EmailState)

    # ── Register nodes ────────────────────────────────────

    # Email nodes
    graph.add_node("classify_node",   classify_node)
    graph.add_node("write_node",      write_node)
    graph.add_node("fetch_emails",    fetch_emails_nodes)
    graph.add_node("review_node",     review_node)
    graph.add_node("rewrite_node",    rewrite_node)
    graph.add_node("recipient_node",  recipient_node)
    graph.add_node("confirm_node",    confirm_node)
    graph.add_node("send_node",       send_node)
    graph.add_node("save_draft_node", save_draft_node)

    # Calendar nodes
    graph.add_node("calendar_node",             calendar_node)
    graph.add_node("create_event_node",         create_event_node)
    graph.add_node("fetch_events_node",         fetch_events_node)
    graph.add_node("modify_event_node",         modify_event_node)
    graph.add_node("delete_event_node",         delete_event_node)
    graph.add_node("check_missing_info_node",   check_missing_info_node)
    graph.add_node("ask_missing_info_node",     ask_missing_info_node)
    graph.add_node("conflict_check_node",       conflict_check_node)
    graph.add_node("suggest_alternative_node",  suggest_alternative_node)
    graph.add_node("ask_attendee_node",         ask_attendee_node)
    graph.add_node("rewrite_event_node",        rewrite_event_node)
    graph.add_node("confirm_event_node",        confirm_event_node)
    graph.add_node("send_event_node",           send_event_node)

    # ── Entry point ───────────────────────────────────────
    graph.add_edge(START, "classify_node")

    # ── Email workflow edges ──────────────────────────────
    graph.add_conditional_edges("classify_node",  after_classify)
    graph.add_edge("write_node",     "review_node")
    graph.add_edge("rewrite_node",   "review_node")
    graph.add_conditional_edges("review_node",    after_review)
    graph.add_edge("recipient_node", "confirm_node")
    graph.add_conditional_edges("confirm_node",   after_confirm)
    graph.add_edge("send_node",       END)
    graph.add_edge("save_draft_node", END)
    graph.add_edge("fetch_emails",    END)

    # ── Calendar workflow edges ───────────────────────────

    # 1. Route calendar_node → action nodes
    graph.add_conditional_edges(
        "calendar_node",
        after_calendar_action,
        {
            "create_event_node": "create_event_node",
            "fetch_events_node": "fetch_events_node",
            "modify_event_node": "modify_event_node",
            "delete_event_node": "delete_event_node",
            # "cancel_node":       "cancel_node",
        },
    )

    # 2. Both create and modify feed into missing-info check
    graph.add_edge("create_event_node", "check_missing_info_node")
    graph.add_edge("modify_event_node", "check_missing_info_node")

    # 3. Terminal actions go straight to END
    graph.add_edge("fetch_events_node", END)
    graph.add_edge("delete_event_node", END)

    # 4. Missing-info check → ask user (loop) OR conflict check (proceed)
    graph.add_conditional_edges(
        "check_missing_info_node",
        after_missing_info,
        {
            "ask_missing_info_node": "ask_missing_info_node",
            "conflict_check_node":   "conflict_check_node",
        },
    )

    # 5. After user provides missing info → re-validate (loop back)
    graph.add_edge("ask_missing_info_node", "check_missing_info_node")

    # 6. Conflict check → suggest alternative (conflict) OR ask attendee (free)
    graph.add_conditional_edges(
        "conflict_check_node",
        after_conflict_check,
        {
            "suggest_alternative_node": "suggest_alternative_node",
            "ask_attendee_node":        "ask_attendee_node",
        },
    )

    # 7. Conflict resolved → loop back to conflict_check_node with new slot
    graph.add_edge("suggest_alternative_node", "conflict_check_node")

    # 8. Attendee collection → rewrite (done) OR loop back (missing email)
    graph.add_conditional_edges(
        "ask_attendee_node",
        after_attendee_collection,
        {
            "rewrite_event_node": "rewrite_event_node",
            "ask_attendee_node":  "ask_attendee_node",
        },
    )

    # 9. Build event summary → HITL confirmation
    graph.add_edge("rewrite_event_node", "confirm_event_node")

    # 10. HITL confirmation → send (yes) OR end (no)
    graph.add_conditional_edges(
        "confirm_event_node",
        after_confirm_event,
        {
            "send_event_node": "send_event_node",
            END:               END,
        },
    )

    # 11. Invite sent → END
    graph.add_edge("send_event_node", END)

    # ── Save workflow diagram (optional) ──────────────────
    preview = graph.compile()
    Path("app/nodes").mkdir(exist_ok=True)
    try:
        png_data = preview.get_graph().draw_mermaid_png()
        with open("app/nodes/workflow.png", "wb") as f:
            f.write(png_data)
        print("[build_graph] workflow.png saved ✓")
    except Exception as e:
        print(f"[build_graph] PNG generation skipped: {e}")

    # ── MongoDB checkpointer (required for HITL persistence) ─
    mongodb_uri = os.getenv("MONGODB_URI")
    client = MongoClient(
        mongodb_uri,
        tls=True,
        tlsAllowInvalidCertificates=True,
    )
    checkpointer = MongoDBSaver(
        client=client,
        db_name="email_agents",
        checkpoint_collection_name="checkpoints",
    )

    # interrupt_before: graph PAUSES just before these nodes,
    # returns control to the API, and resumes when the user replies.
    return graph.compile(
        checkpointer=checkpointer,
        interrupt_before=[
            "ask_missing_info_node",     # ⏸ wait for missing details
            "suggest_alternative_node",  # ⏸ wait for new slot selection
            "ask_attendee_node",         # ⏸ wait for attendee emails
            "confirm_event_node",        # ⏸ wait for final yes / no
        ],
    )


compiled_graph = build_graph()
