"""Real NLP models: intent (facebook/bart-large-mnli, zero-shot) and sentiment
(cardiffnlp/twitter-roberta-base-sentiment-latest). FR-C02, FR-C04.

Each sentence is a separate test case so the report shows exactly which ones the models get right.
"""
import asyncio
import time
import pytest
from tc import case
from app.services.intent_classifier import DEFAULT_INTENT_LABELS, get_intent_classifier
from app.services.sentiment_analyzer import get_sentiment_analyzer

pytestmark = pytest.mark.models
MI, MS = "Intent model (BART-MNLI)", "Sentiment model (RoBERTa)"

INTENT_SET = [
    ("I was charged twice for the same order", "billing_inquiry"),
    ("Why is there an extra fee on my invoice?", "billing_inquiry"),
    ("The app keeps crashing when I open my cart", "technical_support"),
    ("The website shows an error when I try to check out", "technical_support"),
    ("How do I change the email address on my account?", "account_management"),
    ("I want to update my password and phone number", "account_management"),
    ("Is this laptop available in 16GB RAM?", "product_information"),
    ("What material is this jacket made of?", "product_information"),
    ("Your delivery guy was very rude to me, this is unacceptable", "complaint"),
    ("I received a damaged product and I am very unhappy", "complaint"),
    ("Please cancel my order", "cancellation_request"),
    ("I want to cancel my Premium membership", "cancellation_request"),
    ("Let me speak to a manager right now", "escalation_request"),
    ("Transfer me to a human agent", "escalation_request"),
    ("What are your customer service hours?", "general_inquiry"),
    ("Do you deliver to Gilgit?", "general_inquiry"),
]
SENTIMENT_SET = [
    ("Thank you so much, the delivery was super fast!", "Positive"),
    ("I love the quality of this product", "Positive"),
    ("This is the worst service I have ever experienced", "Negative"),
    ("My parcel is late again and nobody is answering", "Negative"),
    ("What are your delivery charges for Karachi?", "Neutral"),
    ("I placed an order yesterday", "Neutral"),
]
_intent_hits: list[bool] = []
_sent_hits: list[bool] = []


@pytest.fixture(scope="module")
def intent_clf():
    return get_intent_classifier()


@pytest.fixture(scope="module")
def sentiment():
    return get_sentiment_analyzer()


@case("TC-NLP-01", MI, "Intent model loads with the 8 support intents",
      expected="facebook/bart-large-mnli loaded, 8 labels", type="Integration")
def test_intent_loaded(intent_clf, actual):
    actual(f"model={intent_clf._model_name}, labels={len(intent_clf._labels)}")
    assert intent_clf._classifier is not None and len(intent_clf._labels) == len(DEFAULT_INTENT_LABELS) == 8


@case("TC-NLP-02", MI, "Classifies customer message into the correct intent",
      expected="predicted intent = expected intent", type="Integration")
@pytest.mark.parametrize("text,expected", INTENT_SET)
def test_intent(text, expected, intent_clf, actual):
    r = intent_clf.classify(text)
    _intent_hits.append(r.label == expected)
    actual(f"{r.label} ({r.confidence:.2f})")
    assert r.label == expected


@case("TC-NLP-03", MI, "Intent accuracy over the labelled sample",
      input=f"{len(INTENT_SET)} labelled messages (2 per intent)", expected="accuracy >= 70%", type="Integration")
def test_intent_accuracy(intent_clf, actual):
    if len(_intent_hits) < len(INTENT_SET):
        _intent_hits[:] = [intent_clf.classify(t).label == e for t, e in INTENT_SET]
    acc = sum(_intent_hits) / len(_intent_hits)
    actual(f"{sum(_intent_hits)}/{len(_intent_hits)} = {acc:.1%}")
    assert acc >= 0.70


@case("TC-NLP-04", MI, "Scores form a probability distribution over all labels",
      input='"Please cancel my order"', expected="8 scores, sum ~1.0, top score = confidence")
def test_intent_scores(intent_clf, actual):
    r = intent_clf.classify("Please cancel my order")
    actual(f"sum={sum(r.all_scores.values()):.3f}, top={r.label}:{r.confidence:.2f}")
    assert len(r.all_scores) == 8 and abs(sum(r.all_scores.values()) - 1) < 0.01
    assert max(r.all_scores.values()) == r.confidence


@case("TC-NLP-05", MS, "Detects sentiment polarity", expected="predicted polarity = expected", type="Integration")
@pytest.mark.parametrize("text,expected", SENTIMENT_SET)
def test_sentiment(text, expected, sentiment, actual):
    r = sentiment.analyze(text)
    _sent_hits.append(r.polarity == expected)
    actual(f"{r.polarity} ({r.intensity:.2f})")
    assert r.polarity == expected


@case("TC-NLP-06", MS, "Intensity is the winning class probability (0-1)",
      input='"This is the worst service I have ever experienced"', expected="Negative with intensity > 0.75")
def test_intensity(sentiment, actual):
    r = sentiment.analyze("This is the worst service I have ever experienced")
    actual(f"{r.polarity} {r.intensity:.3f}, all={ {k: round(v, 3) for k, v in r.all_scores.items()} }")
    assert r.polarity == "Negative" and 0.75 < r.intensity <= 1.0
    assert set(r.all_scores) == {"Positive", "Neutral", "Negative"}


@case("TC-NLP-07", MS, "Handles very long input (truncated, no crash)", input="5,000-character message",
      expected="returns a valid polarity")
def test_long_input(sentiment, actual):
    r = sentiment.analyze("my order is late. " * 280)
    actual(r.polarity)
    assert r.polarity in ("Positive", "Neutral", "Negative")


@case("TC-NLP-08", "Intent + sentiment", "Both models run in parallel (FR-C09)",
      input='"I was charged twice and I am furious"',
      expected="both results returned via asyncio.gather; time no worse than sequential (+20% tolerance)",
      type="Integration")
def test_parallel(intent_clf, sentiment, actual):
    from app.services.pipeline import AURAPipeline
    p = AURAPipeline()
    p._intent_clf, p._sentiment_clf = intent_clf, sentiment
    text = "I was charged twice and I am furious"
    t0 = time.perf_counter()
    intent_clf.classify(text), sentiment.analyze(text)
    seq = time.perf_counter() - t0
    t0 = time.perf_counter()
    i, s = asyncio.run(p._parallel_analysis(text))
    par = time.perf_counter() - t0
    actual(f"intent={i.label}, sentiment={s.polarity}, sequential={seq*1000:.0f} ms, parallel={par*1000:.0f} ms")
    assert i.label and s.polarity and par < seq * 1.2
