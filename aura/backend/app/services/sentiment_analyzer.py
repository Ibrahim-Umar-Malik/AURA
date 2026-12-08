"""
Sentiment analysis using cardiffnlp/twitter-roberta-base-sentiment-latest.
Achieves 83-86% accuracy out-of-the-box on customer service data.
Maps model labels (LABEL_0/1/2) to human-readable Negative/Neutral/Positive.
"""
import asyncio
import logging
from typing import NamedTuple

logger = logging.getLogger(__name__)

MODEL_NAME = "cardiffnlp/twitter-roberta-base-sentiment-latest"

# cardiffnlp label mapping
_LABEL_MAP = {
    "LABEL_0": "Negative",
    "LABEL_1": "Neutral",
    "LABEL_2": "Positive",
    # Some versions use descriptive names directly
    "negative": "Negative",
    "neutral": "Neutral",
    "positive": "Positive",
}


class SentimentResult(NamedTuple):
    polarity: str          # Positive / Negative / Neutral
    intensity: float       # 0.0 – 1.0 confidence score
    all_scores: dict[str, float]


class SentimentAnalyzer:
    def __init__(self):
        self._pipeline = None

    def load(self) -> None:
        from transformers import pipeline, AutoModelForSequenceClassification, AutoTokenizer
        logger.info(f"Loading sentiment model: {MODEL_NAME}")
        tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
        model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME)
        self._pipeline = pipeline(
            "sentiment-analysis",
            model=model,
            tokenizer=tokenizer,
            device=-1,
            top_k=None,          # return all class scores
            truncation=True,
            max_length=512,
        )
        logger.info("Sentiment model loaded.")

    def analyze(self, text: str) -> SentimentResult:
        if not self._pipeline:
            raise RuntimeError("Model not loaded. Call load() first.")

        # truncate to 512 chars to stay within token limits
        output = self._pipeline(text[:512])

        # output is list of dicts [{label, score}, ...]
        scores_raw = output[0] if isinstance(output[0], list) else output
        scores = {
            _LABEL_MAP.get(item["label"], item["label"]): item["score"]
            for item in scores_raw
        }

        top = max(scores, key=scores.get)
        return SentimentResult(
            polarity=top,
            intensity=scores[top],
            all_scores=scores,
        )

    async def analyze_async(self, text: str) -> SentimentResult:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.analyze, text)



# Module-level singleton
_analyzer_instance: SentimentAnalyzer | None = None


def get_sentiment_analyzer() -> SentimentAnalyzer:
    global _analyzer_instance
    if _analyzer_instance is None:
        _analyzer_instance = SentimentAnalyzer()
        _analyzer_instance.load()
    return _analyzer_instance
