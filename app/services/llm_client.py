from openai import OpenAI
from app.core.config import settings

client = OpenAI(
    base_url=settings.LLM_BASE_URL,
    api_key=settings.LLM_API_KEY
)

def ask_llm(prompt: str, system_prompt: str = "") -> str:
    """
    Sends a prompt to the locally hosted LLaMA model
    and returns the response text.

    Args:
        prompt: the user message to send
        system_prompt: optional system instructions

    Returns:
        The model's response as a string
    """
    messages = []

    if system_prompt:
        messages.append({
            "role": "system",
            "content": system_prompt
        })

    messages.append({
        "role": "user",
        "content": prompt
    })

    response = client.chat.completions.create(
        model=settings.LLM_MODEL_NAME,
        messages=messages,
        temperature=0,
        max_tokens=4096
    )

    return response.choices[0].message.content