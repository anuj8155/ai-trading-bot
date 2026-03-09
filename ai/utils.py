"""
ai/utils.py
Shared utility helpers for AI module.
"""

from __future__ import annotations


def strip_markdown_fences(text: str) -> str:
    """
    Strip markdown code fences from an LLM response that should be plain JSON.
    Handles both ``` and ```json variants.
    """
    text = text.strip()
    if text.startswith("```"):
        parts = text.split("```")
        # parts[0] is empty, parts[1] is the content (possibly starting with 'json')
        inner = parts[1] if len(parts) > 1 else text
        if inner.lower().startswith("json"):
            inner = inner[4:]
        return inner.strip()
    return text
