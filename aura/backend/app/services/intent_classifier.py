"""
Intent classification using facebook/bart-large-mnli (zero-shot).
Falls back to cross-encoder/nli-MiniLM2-L6-H768 if the large model isn't available.
Classifies each message against the fixed DEFAULT_INTENT_LABELS below.
"""
import asyncio
import logging
from typing import NamedTuple

logger = logging.getLogger(__name__)

DEFAULT_INTENT_LABELS: list[str] = [
    "billing inquiry",
    "technical support",
    "account management",
    "product information",
    "complaint",
    "cancellation request",
    "escalation request",
    "general inquiry",
]

PRIMARY_MODEL = "facebook/bart-large-mnli"
FALLBACK_MODEL = "cross-encoder/nli-MiniLM2-L6-H768"


class IntentResult(NamedTuple):
    label: str
    confidence: float
    all_scores: dict[str, float]


class IntentClassifier:
    def __init__(self, model_name: str | None = None):
        self._model_name = model_name or PRIMARY_MODEL
        self._classifier = None
        self._labels: list[str] = list(DEFAULT_INTENT_LABELS)

    def load(self) -> None:
        from transformers import pipeline
        logger.info(f"Loading intent model: {self._model_name}")
        try:
            self._classifier = pipeline(
                "zero-shot-classification",
                model=self._model_name,
                device=-1,  # CPU
            )
            logger.info(f"Intent model loaded: {self._model_name}")
        except Exception as e:
            logger.warning(f"Failed to load {self._model_name}: {e}. Trying fallback.")
            self._model_name = FALLBACK_MODEL
            self._classifier = pipeline(
                "zero-shot-classification",
                model=FALLBACK_MODEL,
                device=-1,
            )
            logger.info(f"Fallback intent model loaded: {FALLBACK_MODEL}")

    @staticmethod
    def _normalize(label: str) -> str:
        """Convert display label to underscore key, e.g. 'billing inquiry' → 'billing_inquiry'."""
        return label.strip().lower().replace(" ", "_")

    def classify(self, text: str, labels: list[str] | None = None) -> IntentResult:
        if not self._classifier:
            raise RuntimeError("Model not loaded. Call load() first.")
        active_labels = labels or self._labels
        output = self._classifier(text, candidate_labels=active_labels, multi_label=False)
        # Normalize all labels to underscore format for consistent downstream use
        scores = {self._normalize(lbl): score for lbl, score in zip(output["labels"], output["scores"])}
        top_label = self._normalize(output["labels"][0])
        top_score = output["scores"][0]
        return IntentResult(label=top_label, confidence=top_score, all_scores=scores)

    async def classify_async(self, text: str, labels: list[str] | None = None) -> IntentResult:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.classify, text, labels)


# Module-level singleton
_classifier_instance: IntentClassifier | None = None


def get_intent_classifier() -> IntentClassifier:
    global _classifier_instance
    if _classifier_instance is None:
        _classifier_instance = IntentClassifier()
        _classifier_instance.load()
    return _classifier_instance
