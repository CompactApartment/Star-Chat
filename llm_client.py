"""LLM Client — 统一封装 OpenAI 兼容 API 和 Ollama."""

from typing import AsyncIterator

import httpx
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessage


class LLMClient:
    def __init__(self, provider_config: dict, provider_type: str):
        base_url = provider_config["base_url"].rstrip("/")
        api_key = provider_config.get("api_key", "")
        self.model = provider_config["model"]
        self.provider_type = provider_type

        if provider_type == "ollama":
            base_url = base_url + "/v1"
            if not api_key:
                api_key = "ollama"

        self.client = AsyncOpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=httpx.Timeout(30.0, connect=5.0),
        )

    async def stream_chat(self, messages: list[dict]) -> AsyncIterator[str]:
        stream = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta
            if delta.content:
                yield delta.content

    async def chat_with_tools(
        self, messages: list[dict], tools: list[dict]
    ) -> ChatCompletionMessage:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools or None,
        )
        return response.choices[0].message
