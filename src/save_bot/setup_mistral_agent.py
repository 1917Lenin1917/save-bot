from __future__ import annotations

import os

try:
    from mistralai import Mistral
except ImportError:
    from mistralai.client.sdk import Mistral


def main() -> None:
    api_key = os.getenv("MISTRAL_API_KEY")
    if not api_key:
        raise RuntimeError("Missing required environment variable: MISTRAL_API_KEY")

    model = os.getenv("MISTRAL_MODEL", "mistral-small-latest")
    client = Mistral(api_key=api_key)
    agent = client.beta.agents.create(
        model=model,
        name="Yonote Save Bot Websearch",
        description="Classifies saved titles and URLs for a private Yonote inbox.",
        instructions=(
            "Use web_search to identify saved media items and return concise structured JSON "
            "with evidence URLs."
        ),
        tools=[{"type": "web_search"}],
        completion_args={"temperature": 0.1, "top_p": 0.95},
    )
    print(f"MISTRAL_AGENT_ID={agent.id}")
