from langgraph.graph import StateGraph, START, END
from app.models.state import EmailState
from pymongo import MongoClient
from langgraph.checkpoint.mongodb import MongoDBSaver
from app.nodes.workflow_nodes import classify_node, write_node,review_node, rewrite_node,recipient_node, confirm_node,send_node, save_draft_node, after_classify, after_review,after_confirm, fetch_emails_nodes
import os
from app.nodes.calendar_nodes import calendar_node
# ── Calendar nodes ────────────────────────────────────────
from app.nodes.calendar_nodes import (
    calendar_node,
    create_event_node,
    fetch_events_node,
    modify_event_node,
    delete_event_node,
    check_missing_info_node,
    validate_missing_info_node,
    conflict_check_node,
    suggest_alternative_node,
    rewrite_event_node,
    confirm_event_node,
    send_event_node,
    after_calendar_action,
    after_missing_info,
    after_conflict_check,
    after_confirm_event,
)

from pathlib import Path

def build_graph():

    graph = StateGraph(EmailState)

    # Add nodes
    graph.add_node("classify_node", classify_node)
    graph.add_node("write_node", write_node)
    graph.add_node("fetch_emails", fetch_emails_nodes)
    graph.add_node("review_node", review_node)
    graph.add_node("rewrite_node", rewrite_node)
    graph.add_node("recipient_node", recipient_node)
    graph.add_node("confirm_node", confirm_node)
    graph.add_node("send_node", send_node)
    graph.add_node("save_draft_node", save_draft_node)

    # Calendar nodes
    
    graph.add_node("calendar_node",            calendar_node)
    graph.add_node("create_event_node",        create_event_node)
    graph.add_node("fetch_events_node",        fetch_events_node)
    graph.add_node("modify_event_node",        modify_event_node)
    graph.add_node("delete_event_node",        delete_event_node)
    graph.add_node("check_missing_info_node",  check_missing_info_node)
    graph.add_node("validate_missing_info_node", validate_missing_info_node)
    graph.add_node("conflict_check_node",      conflict_check_node)
    graph.add_node("suggest_alternative_node", suggest_alternative_node)
    graph.add_node("rewrite_event_node",       rewrite_event_node)
    graph.add_node("confirm_event_node",       confirm_event_node)
    graph.add_node("send_event_node",          send_event_node)


    # ── Entry point ───────────────────────────────────────
    graph.add_edge(START, "classify_node")

    graph.add_edge("write_node", "review_node")
    graph.add_edge("rewrite_node", "review_node")
    graph.add_edge("recipient_node", "confirm_node")
    graph.add_edge("confirm_node", "send_node")
    graph.add_edge("send_node", END)
    graph.add_edge("save_draft_node", END)
    graph.add_edge("fetch_emails", END)
   
    # Conditional edges

    graph.add_conditional_edges("classify_node", after_classify)
    graph.add_conditional_edges("review_node", after_review)
    graph.add_conditional_edges("confirm_node", after_confirm)

    # CALENDAR WORKFLOW


    # Route from calendar_node to action nodes
    # graph.add_conditional_edges("calendar_node", after_calendar_action)
    graph.add_conditional_edges(
    "calendar_node",
    after_calendar_action,
    {
        "create_event_node": "create_event_node",
        "fetch_events_node": "fetch_events_node",
        "modify_event_node": "modify_event_node",
        "delete_event_node": "delete_event_node",
    }
)

    # create and modify both feed into the missing-info check
    graph.add_edge("create_event_node", "check_missing_info_node")
    graph.add_edge("modify_event_node", "check_missing_info_node")

    # Simple terminal actions
    graph.add_edge("fetch_events_node", END)
    graph.add_edge("delete_event_node", END)

    # Missing info branch
    # graph.add_conditional_edges("check_missing_info_node", after_missing_info)
    graph.add_conditional_edges(
    "check_missing_info_node",
    after_missing_info,
    {
        "validate_missing_info_node":
            "validate_missing_info_node",

        "conflict_check_node":
            "conflict_check_node",
    }
    )

    # validate_missing_info feeds back into conflict check
    graph.add_edge("validate_missing_info_node", "conflict_check_node")

    # Conflict branch
    graph.add_conditional_edges(
    "conflict_check_node",
    after_conflict_check,
    {
        "suggest_alternative_node":
            "suggest_alternative_node",

        "rewrite_event_node":
            "rewrite_event_node",
    }
)

    # Both conflict and no-conflict paths converge at rewrite_event_node
    graph.add_edge("suggest_alternative_node", "rewrite_event_node")
    graph.add_edge("rewrite_event_node",       "confirm_event_node")

    # HITL confirmation
    graph.add_conditional_edges(
    "confirm_event_node",
    after_confirm_event,
    {
        "send_event_node":
            "send_event_node",

        END:
            END,
    }
)

    # Send and finish
    graph.add_edge("send_event_node", END)

    # ── Compile without checkpointer to get the PNG ───────
    preview = graph.compile()
    Path("app/nodes").mkdir(exist_ok=True)
    try:
        png_data = preview.get_graph().draw_mermaid_png()
        with open("app/nodes/workflow.png", "wb") as f:
            f.write(png_data)
    except Exception:
        pass   # drawing is optional; don't crash if Mermaid is unavailable

    # ── MongoDB checkpointer (enables HITL persistence) ───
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

    return graph.compile(
        checkpointer=checkpointer,
        # Interrupt BEFORE these nodes so the user's reply goes into them
        interrupt_before=[
            # "validate_missing_info_node",
            "confirm_event_node",
        ],
    )

compiled_graph = build_graph()