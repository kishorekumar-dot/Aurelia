"""Coerce loosely typed model output into the shapes our schemas expect.

Free models often return a single sentence where the schema asks for a list.
Rejecting that output throws away an otherwise usable document interpretation.
"""
from __future__ import annotations

import re
from typing import Any, List


def coerce_string_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        items: List[str] = []
        for item in value:
            text = str(item).strip()
            if text:
                items.append(text)
        return items
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        parts = [part.strip(" \t-•*") for part in re.split(r"[\n;]+", text) if part.strip(" \t-•*")]
        return parts or [text]
    return [str(value).strip()] if str(value).strip() else []
