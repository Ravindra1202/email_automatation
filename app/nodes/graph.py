from langgraph.graph import StateGraph, START, END
from app.models.state import EmailState
from pymongo import MongoClient
from langgraph.checkpoint.mongodb import MongoDBSaver
from app.nodes.workflow_nodes import classify_node, write_node,review_node, rewrite_node,recipient_node, confirm_node,send_node, save_draft_node, after_classify, after_review,after_confirm, fetch_emails_nodes
import os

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


    # Edges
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

    # Generate graph image BEFORE compile
    workflow = graph.compile()

    # Create graphs folder and save workflow PNG file
    Path("app/nodes").mkdir(exist_ok=True)
    png_data = workflow.get_graph().draw_mermaid_png()

    with open("app/nodes/email_workflow.png", "wb") as f:
        f.write(png_data)

    # MongoDB Checkpointer
    mongodb_uri = os.getenv("MONGODB_URI")

    client = MongoClient(mongodb_uri,tls=True,
    tlsAllowInvalidCertificates=True )

    checkpointer = MongoDBSaver(
        client=client,
        db_name="email_agents",
        checkpoint_collection_name="checkpoints",

    )

    # Final compile
    result = graph.compile(
        checkpointer=checkpointer
    )
    return result

compiled_graph = build_graph()