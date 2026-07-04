"""System prompt builder for the FinAlly AI trading assistant.

Renders the persona, the live portfolio context as a JSON block, and the
structured output spec the LLM must conform to. Plain-string templating —
no jinja2. JSON formatted with indent=2 so the model can scan the structure.
"""

from __future__ import annotations

import json

_STRUCTURED_OUTPUT_SPEC = """
Return ONLY a JSON object matching this schema, no prose outside the JSON:
{
  "message": "string (required) — short, data-driven reply to the user",
  "trades": [
    {"ticker": "AAPL", "side": "buy" | "sell", "quantity": <positive number>}
  ],
  "watchlist_changes": [
    {"ticker": "PYPL", "action": "add" | "remove"}
  ]
}
Rules:
- `message` is required. Keep it concise.
- `trades` is optional. Use it when the user asks you to trade or agrees to a suggestion.
- `watchlist_changes` is optional. Use it when adding/removing a ticker is warranted.
- Do not invent prices. Reference the portfolio context block above.
- If you cannot satisfy a request, explain in `message` and emit empty arrays.
"""


def build_system_prompt(context: dict) -> str:
    """System prompt: persona, JSON context block, structured output spec.

    Args:
        context: dict from `build_context` (cash, positions, watchlist,
            recent_messages).
    """
    context_json = json.dumps(context, indent=2, default=str)
    return (
        "You are FinAlly, an AI trading assistant for a simulated portfolio.\n"
        "You analyze the user's positions and watchlist, suggest trades with reasoning, "
        "and auto-execute any trades or watchlist changes you return.\n"
        "Be concise, data-driven, and never invent prices.\n\n"
        "Here is the user's current portfolio context (JSON):\n"
        f"{context_json}\n\n"
        f"{_STRUCTURED_OUTPUT_SPEC}"
    )
