from langchain_ollama import ChatOllama

from coach.config import Settings

CONTEXT_TOKENS = 16384
MAX_OUTPUT_TOKENS = 8000


def create_llm(settings: Settings, thinking: bool) -> ChatOllama:
    return ChatOllama(
        model=settings.ollama_model,
        base_url=settings.ollama_url,
        reasoning=thinking,
        num_ctx=CONTEXT_TOKENS,
        num_predict=MAX_OUTPUT_TOKENS,
    )
