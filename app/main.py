# ============================================================
#  main.py  ← entry point
#
#  WHAT YOU LEARN HERE:
#  - FastAPI app is created once here
#  - Routes are registered from separate files (include_router)
#
#  HOW TO RUN:
#    pip install -r requirements.txt
#    export OPENAI_API_KEY=sk-...
#    uvicorn app.main:app --reload
#
#  THEN OPEN: http://localhost:8000/docs
# ============================================================

from fastapi import FastAPI
from app.routes.chat_route import chat_router

app = FastAPI(
    title="Gmail Agent — Learn Gen-AI",
    description="""
## Agentic AI email workflow with Human-in-the-Loop review

**How to use:**
1. POST `/api/chat` — start with any email request
2. AI drafts the email, you approve / reject / modify
3. Provide recipient email address
4. Confirm send · save_draft · cancel

**Tech:** LangGraph + LangChain + FastAPI + OLLAMA or OpenAI  
    """,

    version="1.0.0",
)

app.include_router(chat_router, prefix='/api/v1/ai' , tags=['AI Email Automatation'])

