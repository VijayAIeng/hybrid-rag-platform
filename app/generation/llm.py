from typing import AsyncIterator

from openai import AsyncOpenAI

from app.config import Settings


class LLMClient:
    """Optional backend: any OpenAI-compatible server (vLLM, OpenAI, ...). Set LLM_BACKEND=openai."""

    def __init__(self, settings: Settings):
        self.model = settings.llm_model
        self.name = settings.llm_model
        self.client = AsyncOpenAI(base_url=settings.llm_base_url,
                                  api_key=settings.llm_api_key)

    async def complete(self, messages: list[dict], max_tokens: int = 100) -> str:
        r = await self.client.chat.completions.create(
            model=self.model, messages=messages, max_tokens=max_tokens, temperature=0)
        return (r.choices[0].message.content or "").strip()

    async def stream(self, messages: list[dict]) -> AsyncIterator[str]:
        stream = await self.client.chat.completions.create(
            model=self.model, messages=messages, temperature=0.1, stream=True)
        async for event in stream:
            if event.choices and event.choices[0].delta.content:
                yield event.choices[0].delta.content
