"""Generic deterministic checks. They run before any LLM review and cannot be overridden."""

import re


def check_identifiers(message: str) -> list[str]:
    if re.search(
        r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
        message,
        re.IGNORECASE,
    ):
        return ["Message exposes an internal identifier"]
    return []
