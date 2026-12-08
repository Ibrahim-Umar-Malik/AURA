"""LLM response generation (FR-C08): services/llm_service.py

The prompt assembly and the template fallback are tested offline; the real Qwen model is exercised
in tests/test_18_live_services.py.
"""
import pytest
from tc import case
from app.services.llm_service import (
    LLMService, _CALM_DOWN, _REPEAT_FALLBACK, _ROMAN_URDU_FALLBACK, _turn_note,
)
from app.services.rag_service import RetrievedChunk

M = "LLM service"
CHUNK = RetrievedChunk(
    text="Orders and Order Management › Tracking An Order\nGo to My Orders > Track Order to see live status. "
         "Tracking updates every 12-24 hours.",
    source="Orders and Order Management", chunk_id="d_1", score=0.71)


def fallback_svc():
    s = LLMService()
    s._use_fallback = True
    return s


class FakeChain:
    def __init__(self, reply="Go to **My Orders > Track Order**.", error=None):
        self.reply, self.error, self.calls = reply, error, []

    def invoke(self, variables):
        self.calls.append(variables)
        if self.error:
            raise self.error
        return self.reply


def llm_svc(chain):
    s = LLMService()
    s._use_fallback, s._chain = False, chain
    return s


# ---------------------------------------------------------------- prompt assembly
@case("TC-LLM-01", M, "Sends KB passages, history, intent, sentiment and turn note to the model",
      input='"how do i track my order", 1 passage, 2 earlier turns',
      expected="numbered passage [1], history = earlier turns only, labels filled in")
def test_prompt_variables(actual):
    chain = FakeChain()
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello!"},
               {"role": "user", "content": "how do i track my order"}]
    r = llm_svc(chain).generate("how do i track my order", "general_inquiry", "Neutral", history, [CHUNK])
    v = chain.calls[0]
    actual(f"context={v['context'][:40]!r}, history_len={len(v['history'])}, intent={v['intent']!r}, "
           f"reply={r.text!r}, simulated={r.simulated}")
    assert v["context"].startswith("[1] Orders and Order Management › Tracking")
    assert len(v["history"]) == 2 and v["input"] == "how do i track my order"
    assert v["intent"] == "general inquiry" and v["sentiment"] == "neutral"
    assert r.text == chain.reply and not r.simulated and r.sources == ["Orders and Order Management"]


@case("TC-LLM-02", M, "Tells the model when no KB passage was found",
      input="no passages", expected='context says "No relevant knowledge base passages"')
def test_no_passages(actual):
    chain = FakeChain()
    llm_svc(chain).generate("hello", "general_inquiry", "Neutral", [{"role": "user", "content": "hello"}], [])
    actual(chain.calls[0]["context"])
    assert "No relevant knowledge base passages" in chain.calls[0]["context"]


@case("TC-LLM-03", M, "Falls back to a template reply if the LLM call fails",
      input="LLM raises TimeoutError", expected="KB-based template reply, simulated=True")
def test_invoke_error(actual):
    r = llm_svc(FakeChain(error=TimeoutError("down"))).generate(
        "how do i track my order", "general_inquiry", "Neutral", [], [CHUNK])
    actual(f"{r.text!r}, simulated={r.simulated}")
    assert r.simulated and "Track Order" in r.text


@case("TC-LLM-04", M, "Uses the template fallback when LLM_BASE_URL / key are not configured",
      expected="_use_fallback=True, simulated replies")
def test_not_configured(actual):
    s = LLMService()   # conftest blanks LLM_BASE_URL / LLM_API_KEY
    r = s.generate("hi", "general_inquiry", "Neutral", [], [], scope="small_talk")
    actual(f"use_fallback={s._use_fallback}, reply={r.text!r}")
    assert s._use_fallback and r.simulated


@case("TC-LLM-05", M, "Builds a LangChain chain pointed at the Kaggle vLLM endpoint",
      input="LLM_BASE_URL=https://example.ngrok.dev/v1", expected="ChatOpenAI with that base URL, model, ngrok header, temperature 0.3")
def test_build_chain(actual, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "LLM_BASE_URL", "https://example.ngrok.dev/v1")
    monkeypatch.setattr(settings, "LLM_API_KEY", "sk-test")
    s = LLMService()
    s._build_chain()
    llm = s._chain.steps[1]
    actual(f"base_url={llm.openai_api_base}, model={llm.model_name}, temp={llm.temperature}, "
           f"headers={llm.default_headers}")
    assert llm.openai_api_base == "https://example.ngrok.dev/v1" and llm.model_name == settings.LLM_MODEL
    assert llm.default_headers.get("ngrok-skip-browser-warning") == "1" and llm.temperature == 0.3


# ---------------------------------------------------------------- per-turn note
@case("TC-LLM-06", M, "Turn note asks for English replies to English messages",
      input='"where is my order"', expected='contains "Reply in English."')
def test_note_english(actual):
    n = _turn_note("in_scope", "Neutral", "where is my order")
    actual(n[:80])
    assert n.startswith("Reply in English.")


@case("TC-LLM-07", M, "Turn note asks for Roman Urdu replies to Roman Urdu messages",
      input='"mera order kab aayega"', expected="Roman Urdu language rule first")
def test_note_roman_urdu(actual):
    n = _turn_note("in_scope", "Neutral", "mera order kab aayega")
    actual(n[:80])
    assert n.startswith("LANGUAGE: the customer wrote in Roman Urdu")


@case("TC-LLM-08", M, "Out-of-scope note forbids answering the question", expected="'NOT about the store' rule")
def test_note_off_topic(actual):
    n = _turn_note("out_of_scope", "Neutral", "what's the weather")
    actual(n[:120])
    assert "NOT about the store" in n and "do not answer the question" in n


@case("TC-LLM-09", M, "Frustration level selects the de-escalation instruction",
      expected="angry -> 'Apologise once', abusive -> 'Stay calm and respectful'")
def test_note_deescalation(actual):
    angry = _turn_note("in_scope", "Negative", "this is late", frustration="angry")
    abusive = _turn_note("in_scope", "Negative", "this is late", frustration="abusive")
    actual(f"angry has apology={('Apologise once' in angry)}, abusive has calm={('Stay calm' in abusive)}")
    assert "Apologise once" in angry and "Stay calm and respectful" in abusive


@case("TC-LLM-10", M, "Repeating customer gets the 'don't repeat yourself' rule plus human availability",
      input="stuck=True, human online / offline", expected="stuck note + correct human note")
def test_note_stuck(actual):
    on = _turn_note("in_scope", "Neutral", "where is my order", stuck=True, human_available=True)
    off = _turn_note("in_scope", "Neutral", "where is my order", stuck=True, human_available=False)
    actual(f"online mentions specialist={'specialist has been alerted' in on}, offline mentions hours={'9 AM to 9 PM' in off}")
    assert "Do NOT repeat steps" in on and "specialist has been alerted" in on and "9 AM to 9 PM" in off


# ---------------------------------------------------------------- template fallback
@case("TC-LLM-11", M, "Fallback answers store questions from the best KB passage, without headers or Q:/A:",
      input='"how do i track my order" + tracking passage', expected="plain sentences mentioning My Orders > Track Order")
def test_fallback_kb(actual):
    r = fallback_svc().generate("how do i track my order", "general_inquiry", "Neutral", [], [CHUNK])
    actual(r.text)
    assert "My Orders > Track Order" in r.text and "›" not in r.text and r.simulated


@case("TC-LLM-12", M, "Fallback uses intent template when there is no passage",
      input="intent billing_inquiry, no passages", expected="asks for order ID / transaction reference")
def test_fallback_intent(actual):
    r = fallback_svc().generate("problem with charge", "billing_inquiry", "Neutral", [], [])
    actual(r.text)
    assert "order ID" in r.text


@case("TC-LLM-13", M, "Fallback declines out-of-scope questions", input='scope out_of_scope',
      expected="reply says it is outside what AURA handles")
def test_fallback_off_topic(actual):
    r = fallback_svc().generate("write a poem", "general_inquiry", "Neutral", [], [], scope="out_of_scope")
    actual(r.text)
    assert "outside" in r.text.lower()


@case("TC-LLM-14", M, "Fallback small talk: greeting vs thanks", expected="greeting offers help; thanks gets a short goodbye")
def test_fallback_small_talk(actual):
    hi = fallback_svc().generate("hi", "general_inquiry", "Neutral", [], [], scope="small_talk")
    ty = fallback_svc().generate("thanks", "general_inquiry", "Positive", [], [], scope="small_talk")
    actual(f"hi -> {hi.text!r}; thanks -> {ty.text!r}")
    assert "AURA" in hi.text or "help" in hi.text.lower()
    assert any(w in ty.text for w in ("welcome", "Anytime"))


@case("TC-LLM-15", M, "Fallback replies in Roman Urdu to Roman Urdu messages",
      input='"aaj mausam kaisa hai" (out of scope)', expected="Roman Urdu decline")
def test_fallback_roman_urdu(actual):
    r = fallback_svc().generate("aaj mausam kaisa hai", "general_inquiry", "Neutral", [], [], scope="out_of_scope")
    actual(r.text)
    assert r.text == _ROMAN_URDU_FALLBACK["out_of_scope"]


@case("TC-LLM-16", M, "Fallback calms an angry customer instead of reciting policy",
      expected="apology; promises a specialist only when one is online")
@pytest.mark.parametrize("human", [True, False])
def test_fallback_calm_down(human, actual):
    r = fallback_svc().generate("where is my order??", "complaint", "Negative", [], [CHUNK],
                                frustration="angry", human_available=human)
    actual(r.text)
    assert r.text == _CALM_DOWN[("en", human)]


@case("TC-LLM-17", M, "Fallback never sends the exact same reply twice in a row",
      expected="second identical answer replaced by a clarifying question")
def test_fallback_no_repeat(actual):
    s = fallback_svc()
    first = s.generate("problem with charge", "billing_inquiry", "Neutral", [], []).text
    second = s.generate("problem with charge", "billing_inquiry", "Neutral",
                        [{"role": "assistant", "content": first}], []).text
    actual(f"first={first!r}; second={second!r}")
    assert second == _REPEAT_FALLBACK
