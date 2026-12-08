"""Generic deterministic checks. They run before any LLM review and cannot be overridden."""

import re

UUID_PATTERN = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE
)


def check_identifiers(message: str) -> list[str]:
    if UUID_PATTERN.search(message):
        return ["Message exposes an internal identifier"]
    return []
