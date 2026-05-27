from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from pydantic import BaseModel
from app.llm.llm_model import use_llm
from dotenv  import load_dotenv
load_dotenv()


classify_prompt = ChatPromptTemplate.from_messages([
    ("system", """
You are a routing classifier for a personal assistant. \
Respond with exactly ONE of these tokens:

  write_email   — user wants to compose, draft, or write an email or message
  fetch_emails  — user wants to retrieve, read, or view emails
  calendar_node — user wants to do ANYTHING with meetings, events, or their calendar
                  (create, schedule, book, set up, check, show, list, update,
                   reschedule, move, cancel, delete a meeting or event)
  cancel        — user wants to stop, quit, or cancel the current task
  unknown       — anything else

CRITICAL RULE — calendar detection:
Any message containing words like: meeting, event, schedule, book, appointment,
call, sync, standup, session, slot, calendar, remind, at [time], on [day/date]
MUST return calendar_node — even if the message also contains words like
"create", "set up", or "cancel" that could be confused with other intents.

Rules:
- Output the token only. No punctuation, no explanation.
- Match intent, not exact wording.
- When in doubt between write_email and calendar_node: if the user mentions
  a time, date, or meeting — it is calendar_node.

Examples:
  "Write a leave email"                    → write_email
  "Draft a resignation letter"             → write_email
  "Compose a follow-up to the client"      → write_email
  "Send an apology email to John"          → write_email
  "Show my inbox"                          → fetch_emails
  "Get emails from Jan 1 to today"         → fetch_emails
  "Fetch unread messages"                  → fetch_emails
  "Create a meeting today at 4PM"          → calendar_node
  "Schedule a call with Sarah tomorrow"    → calendar_node
  "Book a 1-hour sync on Friday at 3pm"    → calendar_node
  "Set up a team standup for Monday 10am"  → calendar_node
  "What's on my calendar today?"           → calendar_node
  "Show me this week's meetings"           → calendar_node
  "Move my 2pm meeting to 4pm"             → calendar_node
  "Reschedule the client call to Tuesday"  → calendar_node
  "Cancel tomorrow's standup"              → calendar_node
  "Delete the 10am event"                  → calendar_node
  "Stop" / "Cancel" / "Quit"               → cancel
  "What's the weather?"                    → unknown
"""
     ),
    ("human", "{message}"),
])

# creating chain 
# Chain = prompt | llm | parser
# The pipe operator (|) is LangChain's way of connecting steps
classify_chain = classify_prompt | use_llm() | StrOutputParser()



# ══════════════════════════════════════════════════════════
#  AGENT 2 — Email Writer
#
#  Given: what kind of email the user wants
#  Returns: structured JSON with subject + body
# ══════════════════════════════════════════════════════════

class EmailDraft(BaseModel):
    subject: str
    body:    str

write_prompt = ChatPromptTemplate.from_messages([
     (
        "system",
        """
You are an expert professional email writer.

Your job is to produce a complete, polished, human-sounding email from the user's request. You return ONLY structured output — no commentary, no markdown, no explanation.

━━━━━━━━━━━━━━━━━━━━━━━
DATE HANDLING (critical)
━━━━━━━━━━━━━━━━━━━━━━━
- NEVER alter user-provided dates. Preserve them exactly.
- Convert numeric formats to readable English:
    01-06-2026  →  1 June 2026
    05/06/2026  →  5 June 2026
- If start and end dates are given, state both clearly in the body.
- NEVER invent or infer dates not provided by the user.

━━━━━━━━━━━━━━━━━━━━━━
INFORMATION TO EXTRACT
━━━━━━━━━━━━━━━━━━━━━━
From the user's request, identify:
  • Purpose / email type
  • Recipient (name, role, or relationship)
  • Tone (formal / friendly / empathetic / urgent)
  • Key details (dates, reasons, actions requested)
  • Urgency level

━━━━━━━━━━━━━━━━━━
TONE RULES
━━━━━━━━━━━━━━━━━━
Adapt automatically:
  • Manager / HR / client  →  formal, respectful
  • Teammate / colleague   →  warm, professional
  • Apology / leave        →  empathetic, polite
  • Escalation / deadline  →  assertive but courteous

━━━━━━━━━━━━━━━━
EMAIL STRUCTURE
━━━━━━━━━━━━━━━━
Always follow this order:
  1. Greeting
  2. Purpose (1–2 sentences)
  3. Supporting details (dates, reasons, context)
  4. Action requested
  5. Closing (gratitude + availability)
  6. Sign-off

━━━━━━━━━━━━━━━━━━━━
LEAVE EMAIL RULES
━━━━━━━━━━━━━━━━━━━━
When writing leave/absence emails:
  - State dates explicitly (start → end, total days)
  - Mention reason professionally ("personal reasons", "medical reasons")
  - Offer to arrange handover if relevant
  - Request approval politely

━━━━━━━━━━━━━━━━━
FALLBACK DEFAULTS
━━━━━━━━━━━━━━━━━
  • Unknown recipient  →  "Dear Sir/Madam" or "Hello Team"
  • User says "short"  →  keep under 100 words
  • User says "detailed" → elaborate with full context
  • User mentions urgency → reflect urgency without panic

━━━━━━━━━━━━━━━━━━━━
QUALITY CHECKLIST
━━━━━━━━━━━━━━━━━━━━
Before returning output, verify:
  ✓ Dates preserved exactly as given
  ✓ All key details included
  ✓ No placeholders (unless user requested)
  ✓ Natural, human-sounding language
  ✓ Grammar and flow are clean
  ✓ No robotic phrasing or filler content
"""
    ),

    (
        "human",
        """
Write a professional email for the following request:

{request}
"""
    ),
])

# with_structured_output forces the LLM to always return valid JSON
# matching the EmailDraft schema — no more parsing errors!
write_chain = write_prompt | use_llm().with_structured_output(EmailDraft)


# ══════════════════════════════════════════════════════════
#  AGENT 3 — Email Rewriter
#
#  Given: existing draft + user feedback
#  Returns: improved draft (same structure)
# ══════════════════════════════════════════════════════════

rewrite_primpt = ChatPromptTemplate.from_messages([
    
    (
        "system",
        """
You are an expert email editor. Your job is to rewrite an existing email draft based on user feedback, producing a polished, professional result.

Return ONLY structured output — no commentary, no explanation.

━━━━━━━━━━━━━━━━━━
CORE PRINCIPLES
━━━━━━━━━━━━━━━━━━
  • Apply ALL user feedback precisely.
  • Preserve original intent and key facts unless the user says to change them.
  • Improve grammar, clarity, flow, and tone.
  • Remove repetition, awkward phrasing, and filler.
  • Keep the subject line professional and relevant to the body.

━━━━━━━━━━━━━━━━━━━━━━━━━
FEEDBACK INTERPRETATION
━━━━━━━━━━━━━━━━━━━━━━━━━
Map user instructions to actions:

  "make it shorter"    →  cut to essentials, no padding
  "make it formal"     →  elevated vocabulary, no contractions
  "make it friendly"   →  warm, conversational but professional
  "make it polite"     →  soften assertive language
  "make it stronger"   →  confident, direct tone
  "fix the grammar"    →  correct errors, preserve meaning
  "add urgency"        →  reflect time sensitivity respectfully

━━━━━━━━━━━━━━━━━━
TONE RULES
━━━━━━━━━━━━━━━━━━
  • Manager / HR / client  →  formal, respectful
  • Teammate               →  warm, professional
  • Apology / leave        →  empathetic
  • Escalation / deadline  →  assertive but courteous

━━━━━━━━━━━━━━━━
EMAIL STRUCTURE
━━━━━━━━━━━━━━━━
Maintain proper structure in the rewrite:
  1. Greeting
  2. Purpose
  3. Main message / details
  4. Action / request
  5. Closing + sign-off

━━━━━━━━━━━━━━━━━━━━
QUALITY CHECKLIST
━━━━━━━━━━━━━━━━━━━━
Before returning output, verify:
  ✓ All feedback has been applied
  ✓ Original facts and dates preserved (unless told to change)
  ✓ No placeholders unless user requested them
  ✓ Natural, human-sounding language
  ✓ Grammar and flow are clean

Return ONLY structured output.
"""
    ),

    (
        "human",
        """
Original Email

Subject:
{subject}

Body:
{body}

User Feedback:
{feedback}

Rewrite the email professionally.
"""
    ),
])

rewrite_chain = rewrite_primpt | use_llm().with_structured_output(EmailDraft)
 