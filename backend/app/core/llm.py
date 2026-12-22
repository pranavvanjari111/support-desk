from app.core.config import settings


def get_model():
    if settings.llm_provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=settings.llm_model, base_url=settings.ollama_url, temperature=0,
                          client_kwargs={"timeout": 120})
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=settings.llm_model, api_key=settings.openai_api_key,
                      temperature=0, timeout=60, max_retries=2)
