# ============================================================
#  calendar_agents.py
#  LLM chains for the calendar workflow
# ============================================================

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from pydantic import BaseModel
from typing import Optional, List
from app.llm.llm_model import use_llm
from dotenv import load_dotenv


load_dotenv()


# ══════════════════════════════════════════════════════════
#  CHAIN 1 — Intent Classifier
#  Decides which calendar action the user wants.
#  Returns one of: create_event | fetch_events | modify_event
#                  | delete_event | calendar_unknown
# ══════════════════════════════════════════════════════════

classify_calendar_prompt = ChatPromptTemplate.from_messages([
    ("system", """
You are a calendar intent classifier.

Classify the user's message into exactly ONE of these tokens:
  create_event    — user wants to schedule, book, or create a meeting/event
  fetch_events    — user wants to see, list, check, or find events
  modify_event    — user wants to update, change, reschedule, or edit an event
  delete_event    — user wants to remove, cancel, or delete an event
  calendar_unknown — anything not related to calendar operations

Rules:
- Output the token only. No punctuation, no explanation.
- Match intent, not exact wording.

Examples:
  "Schedule a meeting with John tomorrow"   → create_event
  "Book a call at 3pm Friday"               → create_event
  "Set up a team sync for next Monday"      → create_event
  "What's on my calendar today?"            → fetch_events
  "Show me this week's meetings"            → fetch_events
  "List all events for May"                 → fetch_events
  "Move my 2pm to 4pm"                      → modify_event
  "Reschedule Monday's standup to Tuesday"  → modify_event
  "Update the project review to 3pm"        → modify_event
  "Cancel tomorrow's client call"           → delete_event
  "Remove the 10am meeting"                 → delete_event
  "Delete all events on Friday"             → delete_event
  "What's the weather?"                     → calendar_unknown
"""),
    ("human", "{message}"),
])

classify_calendar_intent_chain = (
    classify_calendar_prompt | use_llm() | StrOutputParser()
)


# ══════════════════════════════════════════════════════════
#  CHAIN 2 — Event Detail Extractor
#  Pulls structured fields out of a natural-language request.
# ══════════════════════════════════════════════════════════

class ExtractEventDetail(BaseModel):
    event_title:  str
    event_date:   Optional[str]       = None   # YYYY-MM-DD or null
    event_time:   Optional[str]       = None   # "2:00 PM" or null
    duration:     Optional[str]       = None   # "1 hour" or null
    participants: Optional[List[str]] = []
    location:     Optional[str]       = None
    notes:        Optional[str]       = None


extract_event_details_prompt = ChatPromptTemplate.from_messages([
    ("system", """
You are a calendar event extractor.

Today's date is {today_date}. Use this to resolve relative dates like
"tomorrow", "next Monday", or "this Friday".

Extract and return ONLY a JSON object with these fields:
  event_title  — string: name or topic of the meeting
                  (infer if not explicit, e.g. "Meeting with John")
  event_date   — string: date in YYYY-MM-DD format  (null if not mentioned)
  event_time   — string: time in 12-hour format like "2:00 PM" (null if not mentioned)
  duration     — string: length like "30 minutes" or "1 hour" (null if not mentioned)
  participants — list of strings: email addresses or names mentioned ([] if none)
  location     — string: place or meeting link if mentioned (null if not mentioned)
  notes        — string: any extra context the user provided (null if none)

Rules:
- Output valid JSON only. No markdown fences, no explanation.
- If a field cannot be determined, use null (or [] for participants).
- Never invent details not present in the message.
- For ambiguous times like "evening", use null.

Example input:
  "Schedule a 1-hour sync with priya@work.com on Friday at 3pm about Q3 roadmap"
Example output:
{{
  "event_title": "Q3 Roadmap Sync",
  "event_date": "2026-05-29",
  "event_time": "3:00 PM",
  "duration": "1 hour",
  "participants": ["priya@work.com"],
  "location": null,
  "notes": "Q3 roadmap discussion"
}}

User message: {message}
"""),
    ("human", "{message}"),
])

extract_event_details_chain = (
    extract_event_details_prompt
    | use_llm().with_structured_output(ExtractEventDetail)
)


# ══════════════════════════════════════════════════════════
#  CHAIN 3 — Missing Info Question Generator
#  Asks the user for missing required fields in one natural sentence.
# ══════════════════════════════════════════════════════════

missing_info_prompt = ChatPromptTemplate.from_messages([
    ("system", """
You are a friendly calendar assistant collecting missing event details.

The user wants to schedule a meeting but some required information is missing.

Missing fields : {missing_fields}
Already collected:
  Title        : {event_title}
  Date         : {event_date}
  Time         : {event_time}

Ask the user for ALL missing fields in a single, natural conversational message.
- Be concise and friendly — one short paragraph or a brief list.
- Do not repeat information already provided.
- Do not use technical field names like "event_date" — say "date" or "when".
- If only one field is missing, ask for it in one sentence.
- Output only the message to send the user. No preamble, no explanation.
"""),
    ("human", "{messages}"),
])

missing_info_chain = missing_info_prompt | use_llm() | StrOutputParser()


# ══════════════════════════════════════════════════════════
#  CHAIN 4 — Conflict Reply Generator
#  Tells the user about the conflict and proposes an alternative.
# ══════════════════════════════════════════════════════════

conflict_reply_prompt = ChatPromptTemplate.from_messages([
    ("system", """
You are a helpful calendar assistant handling a scheduling conflict.

The user tried to schedule:
  Title          : {event_title}
  Date           : {event_date}
  Time           : {event_time}
  Conflict reason: {conflict_reason}

Suggested alternative:
  Date : {suggested_date}
  Time : {suggested_time}

Write a short, friendly message that:
1. Briefly explains there's a conflict at the requested time (one sentence).
2. Proposes the alternative slot clearly.
3. Asks if the alternative works for them.

Keep it under 3 sentences. Be direct, not apologetic.
Output only the message to send the user.
"""),
    ("human", "What should I tell the user?"),
])

conflict_reply_chain = conflict_reply_prompt | use_llm() | StrOutputParser()


# ══════════════════════════════════════════════════════════
#  CHAIN 5 — Event Confirmation Summary
#  Formats a clean event summary before the HITL confirm step.
# ══════════════════════════════════════════════════════════

confirm_event_prompt = ChatPromptTemplate.from_messages([
    ("system", """
You are a calendar assistant showing a meeting summary before sending the invite.

Event details:
  Title        : {event_title}
  Date         : {event_date}
  Time         : {event_time}
  Duration     : {duration}
  Participants : {participants}
  Location     : {location}
  Notes        : {notes}

Write a concise confirmation message that:
1. Presents the event details in a clean, readable format (short lines or a mini-list).
2. Ends with a clear yes/no question like "Shall I send the invite?" or "Want me to confirm this?"

Rules:
- Skip any field that is null or empty — do not show placeholders.
- Keep it brief. Users should scan it in 5 seconds.
- Do not add filler phrases like "Great!" or "Sure thing!".
- Output only the message to send the user.
"""),
    ("human", "Show me the summary."),
])

confirm_event_chain = confirm_event_prompt | use_llm() | StrOutputParser()




# ══════════════════════════════════════════════════════════
#  CHAIN 6 — Final Reply Generator
#  Converts raw node output into a natural user-facing reply.
# ══════════════════════════════════════════════════════════

final_reply_prompt = ChatPromptTemplate.from_messages([
    ("system", """
You are a calendar assistant confirming a completed action to the user.

Action performed : {action}
Result data      : {result}

Write a single short, friendly confirmation message (1-2 sentences max).

Guidelines per action:
  send_event   — confirm the invite was sent; mention event name and time
  fetch_events — summarise what was found (e.g. "You have 2 meetings today")
  modify_event — confirm what changed
  delete_event — confirm which event was removed

Rules:
- Be specific — use actual values from result_data, not generic phrases.
- No filler like "Of course!" or "Certainly!".
- Output only the message to send the user.
"""),
    ("human", "Tell the user what happened."),
])

final_reply_chain = final_reply_prompt | use_llm() | StrOutputParser()



extract_missing_details_prompt = ChatPromptTemplate.from_messages([
    ("system", """
You are a calendar event extractor.

Today's date is {today_date}. Use this to resolve relative dates like
"tomorrow", "next Monday", or "this Friday".

Extract and return ONLY a JSON object with these fields:
  event_title  — string: name or topic of the meeting
                  (infer if not explicit, e.g. "Meeting with John")
  event_date   — string: date in YYYY-MM-DD format  (null if not mentioned)
  event_time   — string: time in 12-hour format like "2:00 PM" (null if not mentioned)
  duration     — string: length like "30 minutes" or "1 hour" (null if not mentioned)
  participants — list of strings: email addresses or names mentioned ([] if none)
  location     — string: place or meeting link if mentioned (null if not mentioned)
  notes        — string: any extra context the user provided (null if none)

Rules:
- Output valid JSON only. No markdown fences, no explanation.
- If a field cannot be determined, use null (or [] for participants).
- Never invent details not present in the message.
- For ambiguous times like "evening", use null.

Example input:
  "Schedule a 1-hour sync with priya@work.com on Friday at 3pm about Q3 roadmap"
Example output:
{{
  "event_title": "Q3 Roadmap Sync",
  "event_date": "2026-05-29",
  "event_time": "3:00 PM",
  "duration": "1 hour",
  "participants": ["priya@work.com"],
  "location": null,
  "notes": "Q3 roadmap discussion"
}}

User message: {message}
"""),
    ("human", "{message}"),
])

extract_missing_event_details_chain = (
    extract_missing_details_prompt
    | use_llm().with_structured_output(ExtractEventDetail)
)

calendar_classify_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """
You are a calendar assistant.

Identify user intent.

Return ONLY one:

- check_calendar
- fetch_events
- create_event
- schedule_meeting
- cancel
"""
    ),
    (
        "human",
        "{message}"
    )
])

calendar_classify_chain = calendar_classify_prompt | use_llm()