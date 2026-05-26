from fastapi import APIRouter, HTTPException, status
from app.models.state import ChatRequest, ChatResponse
from app.services.email_services import handle_chat

chat_router = APIRouter()

@chat_router.post('/email-automamation',  response_model=ChatResponse, status_code=status.HTTP_200_OK)
async def  email_chat_automamtation(request:ChatRequest)->ChatResponse:

    if not request.message.rstrip():
         raise HTTPException(status_code=400, detail="message can't be empty")
    
    # if not 
    return await handle_chat(
        session_id=request.session_id,
        message=request.message,
    )
    

    