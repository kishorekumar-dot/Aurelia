"""
Model Fallback Manager.

Keeps a deterministic model fallback sequence (never a random pick) and makes it
resilient to OpenRouter's catalogue changing underneath us: model identifiers are
retired regularly, and a hard-coded identifier that no longer exists fails with
HTTP 404 for every request.

Resolution order for the candidate sequence:
  1. an explicitly injected model (tests / callers);
  2. configured identifiers from the environment;
  3. identifiers discovered from the live OpenRouter catalogue;
  4. a small built-in list of last-resort identifiers.

Discovered identifiers are cached for the lifetime of the process, and a
discovery failure silently falls back to the configured list so the service
never becomes dependent on catalogue availability.
"""
import json
import logging
import threading
import time
import urllib.request
from typing import Dict, List, Optional

from app.core.config import settings

logger = logging.getLogger("aurelia.ai.model_manager")

CATALOGUE_TTL_SECONDS = 6 * 60 * 60  # 6 hours

# Last-resort identifiers, used only when discovery is unavailable.
BUILTIN_FALLBACKS = (
    "meta-llama/llama-3.3-70b-instruct:free",
    "deepseek/deepseek-chat-v3-0324:free",
    "qwen/qwen-2.5-72b-instruct:free",
    "google/gemma-3-27b-it:free",
)


class ModelManager:
    """Maintains a deterministic model fallback sequence."""

    def __init__(
        self,
        primary_model: Optional[str] = None,
        fallback_1: Optional[str] = None,
        fallback_2: Optional[str] = None,
        enable_discovery: Optional[bool] = None,
    ):
        self._explicit = {
            "primary": primary_model,
            "fallback_1": fallback_1,
            "fallback_2": fallback_2,
        }
        # An explicitly supplied sequence is authoritative: catalogue discovery
        # would otherwise silently replace the caller's models. Callers that want
        # discovery to augment partially-specified lists can force it on.
        all_explicit = all(self._explicit.values())
        self.enable_discovery = (not all_explicit) if enable_discovery is None else enable_discovery
        self._catalogue: List[str] = []
        self._catalogue_fetched_at = 0.0
        self._lock = threading.Lock()
        self._model_stats: Dict[str, Dict[str, int]] = {}

    # ── Catalogue discovery ──────────────────────────────────────────────────
    def _load_catalogue(self, force: bool = False) -> List[str]:
        """Fetch and cache the identifiers available from OpenRouter."""
        if not self.enable_discovery:
            return []
        now = time.time()
        if not force and self._catalogue and (now - self._catalogue_fetched_at) < CATALOGUE_TTL_SECONDS:
            return self._catalogue
        with self._lock:
            if not force and self._catalogue and (now - self._catalogue_fetched_at) < CATALOGUE_TTL_SECONDS:
                return self._catalogue
            try:
                request = urllib.request.Request(
                    f"{settings.OPENROUTER_BASE_URL.rstrip('/')}/models",
                    headers={"Accept": "application/json"},
                )
                with urllib.request.urlopen(request, timeout=10) as response:
                    payload = json.load(response)
                identifiers = [
                    entry["id"]
                    for entry in payload.get("data", [])
                    if isinstance(entry, dict) and entry.get("id")
                ]
                if identifiers:
                    self._catalogue = identifiers
                    self._catalogue_fetched_at = now
                    logger.info("OpenRouter catalogue loaded: %d model(s)", len(identifiers))
            except Exception as exc:  # noqa: BLE001 - discovery is best-effort
                logger.warning("Model catalogue discovery failed: %s", exc)
            return self._catalogue

    def _configured(self, slot: str) -> Optional[str]:
        if self._explicit.get(slot):
            return self._explicit[slot]
        return {
            "primary": settings.OPENROUTER_PRIMARY_MODEL,
            "fallback_1": settings.OPENROUTER_FALLBACK_MODEL_1,
            "fallback_2": settings.OPENROUTER_FALLBACK_MODEL_2,
        }.get(slot)

    def _free_candidates(self, limit: int = 3) -> List[str]:
        catalogue = self._load_catalogue()
        free = [m for m in catalogue if m.endswith(":free")]
        if free:
            return free[:limit]
        return list(BUILTIN_FALLBACKS[:limit])

    def resolve_models(self) -> List[str]:
        """
        The configured models that actually exist, followed by live free models.

        Configured identifiers that are absent from the catalogue are dropped, so
        a retired identifier can no longer consume a retry cycle.
        """
        catalogue = self._load_catalogue()
        configured = [
            self._configured("primary"),
            self._configured("fallback_1"),
            self._configured("fallback_2"),
        ]
        resolved: List[str] = []

        if catalogue:
            for model in configured:
                if model and model in catalogue:
                    resolved.append(model)
            missing = [m for m in configured if m and m not in catalogue]
            if missing:
                logger.warning(
                    "Configured model(s) no longer offered by the provider and skipped: %s",
                    ", ".join(missing),
                )
            for model in self._free_candidates(3):
                if model not in resolved:
                    resolved.append(model)
        else:
            # Discovery unavailable: try the configured list, then built-ins.
            resolved = [m for m in configured if m]
            for model in BUILTIN_FALLBACKS:
                if model not in resolved:
                    resolved.append(model)

        if not resolved:
            resolved = list(BUILTIN_FALLBACKS)
        return resolved

    def get_model_sequence(self, preference: str = "primary") -> List[str]:
        """The ordered list of models to try, deduplicated."""
        sequence = self.resolve_models()
        if preference in ("fallback_1", "fallback_2") and len(sequence) > 1:
            index = 1 if preference == "fallback_1" else 2
            index = min(index, len(sequence) - 1)
            sequence = sequence[index:] + sequence[:index]

        seen = set()
        ordered: List[str] = []
        for model in sequence:
            if model and model not in seen:
                seen.add(model)
                ordered.append(model)
        for model in ordered:
            self._model_stats.setdefault(model, {"successes": 0, "failures": 0})
        return ordered

    def record_success(self, model: str):
        self._model_stats.setdefault(model, {"successes": 0, "failures": 0})
        self._model_stats[model]["successes"] += 1

    def record_failure(self, model: str):
        self._model_stats.setdefault(model, {"successes": 0, "failures": 0})
        self._model_stats[model]["failures"] += 1

    def stats(self) -> Dict[str, Dict[str, int]]:
        return dict(self._model_stats)


model_manager = ModelManager()
