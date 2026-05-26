# pyrefly: ignore [missing-import]
from langchain_ollama import ChatOllama
# pyrefly: ignore [missing-import]
from langchain_openai import ChatOpenAI
import os
from dotenv import load_dotenv
load_dotenv()

def openai_llm(temperature: float = 0.5) -> ChatOpenAI:

    return ChatOpenAI(model=os.getenv('OPEN_AI_MODEL'), temperature=temperature,
                      api_key= os.getenv('OPENAI_API_KEY'))

def ollama_llm(temperature: float = 0.5) -> ChatOllama:

    return ChatOllama(model=os.getenv('OLLAMA_MODEL_NAME'), base_url=os.getenv('OLLAMA_BASE_URL'), temperature=temperature)

def use_llm():
    used_llm = os.getenv('USE_LLM')
    temperature = os.getenv('LLM_TEMPRATURE')

    if used_llm=='OLLAMA':
        return ollama_llm(temperature)
    else:
        return openai_llm(temperature)
