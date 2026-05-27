from app.models.state import EmailState, WorkflowStatus
from app.agents.email_agent import classify_chain, write_chain, rewrite_chain
from langgraph.types import interrupt
from app.tools.email_tools import validate_email, send_email,save_draft, fetch_emails_by_date
from typing import Literal
import re
from datetime import datetime, timedelta


async def classify_node(state: EmailState) -> dict:

    intent = await classify_chain.ainvoke({"message": state["user_query"]})
    print('intent-->>' , intent)
    intent = intent.strip().lower()
    intent='calendar_node'
    
    print(f"[classify_node] user_query='{state['user_query']}' → intent='{intent}'")

    if intent == "cancel":
        return {
            "workflow_status": WorkflowStatus.CANCELLED,
            "reply": "No problem! Workflow cancelled. 👋",
        }
    if intent in ("write_email", "fetch_emails", "calendar_node"):
        return {
            "intent": intent,
            "workflow_status": WorkflowStatus.STARTED,
        }
    
    #  # Write email workflow
    # if intent == "write_email":
    #     return {
    #         "intent": intent,
    #         "workflow_status": WorkflowStatus.STARTED,
    #     }

    # # Fetch emails workflow
    # if intent == "fetch_emails":
    #     return {
    #         "intent": intent,
    #         "workflow_status": WorkflowStatus.STARTED,
    #     }
    
    #  # Fetch emails workflow
    # if intent == "calendar_node":
    #     return {
    #         "intent": intent,
    #         "workflow_status": WorkflowStatus.STARTED,
    #     }
    
    return {
        "intent": "unknown",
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

# ════════════════════════════════════════════════════════════
#  NODE 2 — Write Email
#
#  What it does: LLM generates subject + body
#  Input:  user_query
#  Output: subject, body, reply shown to user
# ════════════════════════════════════════════════════════════
async def write_node(state: EmailState) -> dict:
    draft = await write_chain.ainvoke({"request": state["user_query"]})

    return {
        "subject":         draft.subject,
        "body":            draft.body,
        "rewrite_count":   0,
        "workflow_status": WorkflowStatus.AWAITING_REVIEW,
        "reply": (
            f"📧 Here's your draft:\n\n"
            f"**Subject:** {draft.subject}\n\n"
            f"{draft.body}\n\n"
            f"Reply: **approve** · **reject** · or tell me what to change"
        ),
    }


# ════════════════════════════════════════════════════════════
#  NODE 3 — Human Review  ⏸  (HITL)
#
#  IMPORTANT: interrupt() PAUSES the graph here.
#  The graph saves its state to the checkpointer (SQLite/Redis).
#  When the user sends their next message, the graph RESUMES
#  from this exact point with the user's reply as the value.
# ════════════════════════════════════════════════════════════
async def review_node(state: EmailState) -> dict:

    # ⏸ PAUSE — wait for human input
    user_reply: str = interrupt({
        "type":    "review",
        "message": "Do you approve, reject, or want changes?",
    })

    user_reply = user_reply.strip().lower()

    if user_reply == "approve":
        return {"workflow_status": WorkflowStatus.AWAITING_RECIPIENT}

    if user_reply == "reject":
        return {
            "workflow_status": WorkflowStatus.REJECTED,
            "reply": "❌ Got it! Email cancelled.",
        }

    # Anything else = modification feedback
    feedback = user_reply.removeprefix("modify:").strip() or user_reply
    return {
        "feedback":        feedback,
        "workflow_status": WorkflowStatus.AWAITING_REVIEW,  # loop back
    }


# ════════════════════════════════════════════════════════════
#  NODE 4 — Rewrite Email
#
#  What it does: LLM rewrites the draft based on feedback
#  Loops back to review_node so human can approve/reject again
# ════════════════════════════════════════════════════════════
async def rewrite_node(state: EmailState) -> dict:
    count = state.get("rewrite_count", 0) + 1

    if count > 5:   # safety guard — no infinite loops
        return {
            "workflow_status": WorkflowStatus.CANCELLED,
            "reply": "Too many rewrites. Please start over.",
        }
    
    draft = await rewrite_chain.ainvoke({
        "subject":  state.get("subject", ""),
        "body":     state.get("body", ""),
        "feedback": state.get("feedback", ""),
    })

    return {
        "subject":         draft.subject,
        "body":            draft.body,
        "rewrite_count":   count,
        "workflow_status": WorkflowStatus.AWAITING_REVIEW,
        "reply": (
            f"✏️ Revised draft (v{count}):\n\n"
            f"**Subject:** {draft.subject}\n\n"
            f"{draft.body}\n\n"
            f"Reply: **approve** · **reject** · or ask for more changes"
        ),
    }


# ════════════════════════════════════════════════════════════
#  NODE 5 — Collect Recipient  ⏸  (HITL)
#
#  Pauses again to ask for the recipient's email address.
#  Validates the format before continuing.
# ════════════════════════════════════════════════════════════
async def recipient_node(state: EmailState) -> dict:

    # ⏸ PAUSE — ask for recipient email
    email_address: str = interrupt({
        "type":    "recipient",
        "message": "Please enter the recipient's email address:",
    })

    email_address = email_address.strip()

    # Use the tool to validate
    is_valid = validate_email.invoke({"address": email_address})
    if not is_valid:
        return {
            "workflow_status": WorkflowStatus.AWAITING_RECIPIENT,
            "reply": f"⚠️ '{email_address}' doesn't look valid. Please try again.",
        }

    return {
        "recipient_email":  email_address,
        "workflow_status":  WorkflowStatus.AWAITING_CONFIRMATION,
        "reply": f"Got it — **{email_address}**. Ready to send?",
    }


# ════════════════════════════════════════════════════════════
#  NODE 6 — Final Confirmation  ⏸  (HITL)
#
#  Last chance before sending. Three options:
#  confirm_send / save_draft / cancel
# ════════════════════════════════════════════════════════════
async def confirm_node(state: EmailState) -> dict:
    recipient = state.get("recipient_email", "")
    subject   = state.get("subject", "")

    # ⏸ PAUSE — final confirmation
    action: str = interrupt({
        "type":    "confirmation",
        "message": f"Send '{subject}' to {recipient}?",
        "hint":    "Reply: confirm_send · save_draft · cancel",
    })

    action = action.strip().lower().replace(" ", "_")

    # Normalize common replies
    if action in ("yes", "send", "confirm", "confirm_send"):
        return {"workflow_status": WorkflowStatus.SENT}

    if action in ("draft", "save", "save_draft"):
        return {"workflow_status": WorkflowStatus.DRAFT_SAVED}

    return {
        "workflow_status": WorkflowStatus.CANCELLED,
        "reply": "🚫 Cancelled. No email was sent.",
    }


# ════════════════════════════════════════════════════════════
#  NODE 7 — Send Email
#
#  Calls the send_email tool.
#  If no SMTP config → simulates sending (safe for learning)
# ════════════════════════════════════════════════════════════
async def send_node(state: EmailState) -> dict:


    result = send_email.invoke({
        "to":      state["recipient_email"],
        "subject": state["subject"],
        "body":    state["body"],
    })

    if result == "sent":
        return {
            "workflow_status": WorkflowStatus.SENT,
            "reply": f"✅ Email sent to **{state['recipient_email']}**!",
        }

    return {
        "workflow_status": WorkflowStatus.CANCELLED,
        "reply": f"❌ Send failed: {result}",
    }


# ════════════════════════════════════════════════════════════
#  NODE 8 — Save Draft
# ════════════════════════════════════════════════════════════
async def save_draft_node(state: EmailState) -> dict:
    save_draft.invoke({
        "subject":   state.get("subject", ""),
        "body":      state.get("body", ""),
        "recipient": state.get("recipient_email", ""),
    })
    return {
        "workflow_status": WorkflowStatus.DRAFT_SAVED,
        "reply": "📁 Draft saved!",
    }

async def fetch_emails_nodes(state: EmailState):
    
    query = state["user_query"]

    try:

        date_pattern = r'(\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{4}[-/]\d{1,2}[-/]\d{1,2})'

        dates = re.findall(date_pattern, query)

        if len(dates) >= 2:

            start_date = dates[0].replace("/", "-")
            end_date = dates[1].replace("/", "-")

        else:

            end = datetime.now()
            start = end - timedelta(days=30)

            start_date = start.strftime("%d-%m-%Y")
            end_date = end.strftime("%d-%m-%Y")

        emails = fetch_emails_by_date.invoke({
            "start_date": start_date,
            "end_date": end_date,
            "folder": "INBOX"
        })

        formatted_emails = []

        for email_item in emails:

            formatted_emails.append({
                "date": email_item.get("date", ""),
                "subject": email_item.get("subject", ""),
                "body": email_item.get("body", ""),
                "from": email_item.get("from", ""),
            })

        return {
            "workflow_status": WorkflowStatus.COMPLETED,
            "date_range": {
                "start_date": start_date,
                "end_date": end_date,
            },
            "total_emails": len(formatted_emails),
            "emails": formatted_emails,
            "reply": f"{len(formatted_emails)} emails fetched successfully."
        }

    except Exception as e:

        print("FETCH EMAIL NODE ERROR ===>", str(e))

        return {
            "workflow_status": WorkflowStatus.CANCELLED,
            "emails": [],
            "reply": f"Error fetching emails: {str(e)}"
        }


# ════════════════════════════════════════════════════════════
#  CONDITIONAL EDGE FUNCTIONS
#
#  These decide which node to go to next.
#  Think of them as "if/else" switches on the graph.
# ════════════════════════════════════════════════════════════

def after_classify(state: EmailState) -> Literal["write_node", "fetch_emails","calendar_node", "__end__"]:
    if state.get("workflow_status") == WorkflowStatus.STARTED:
        intent = state.get("intent", "").lower()
        if intent == "fetch_emails":
            return "fetch_emails"
        if(intent=='calendar'):
            return "calendar_node"
        return "write_node"
    return "__end__"


def after_review(state: EmailState) -> Literal["rewrite_node", "recipient_node", "__end__"]:
    status = state.get("workflow_status")
    if status == WorkflowStatus.AWAITING_RECIPIENT:
        return "recipient_node"
    if status == WorkflowStatus.REJECTED:
        return "__end__"
    return "rewrite_node"   # feedback given → rewrite


def after_confirm(state: EmailState) -> Literal["send_node", "save_draft_node", "__end__"]:
    status = state.get("workflow_status")
    if status == WorkflowStatus.SENT:
        return "send_node"
    if status == WorkflowStatus.DRAFT_SAVED:
        return "save_draft_node"
    return "__end__"

