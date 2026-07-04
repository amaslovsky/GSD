"""LLM integration: portfolio context, prompts, and the LiteLLM-backed chat client.

Public surface re-exported for the chat router:
- build_context: read DB + price cache into a dict the system prompt renders
- build_system_prompt: render the persona + context + structured output spec
- chat_completion, ChatResult: the LLM call (or deterministic LLM_MOCK short-circuit)
"""

from .client import ChatResult, chat_completion
from .context import build_context
from .prompts import build_system_prompt

__all__ = [
    "ChatResult",
    "build_context",
    "build_system_prompt",
    "chat_completion",
]
