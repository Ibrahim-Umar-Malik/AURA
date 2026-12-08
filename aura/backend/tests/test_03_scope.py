"""Scope detection and Roman Urdu detection: services/scope_service.py"""
import pytest
from tc import case
from app.services.scope_service import (
    IN_SCOPE, OUT_OF_SCOPE, SMALL_TALK, UNCERTAIN, classify_scope, is_roman_urdu,
)

M = "Scope detection"


@case("TC-SCO-01", M, "Greetings / thanks / goodbyes are small talk", expected="small_talk")
@pytest.mark.parametrize("text", ["hi", "Hello!", "Assalam o Alaikum", "thanks a lot aura!", "ok bye",
                                  "good morning", "shukriya"])
def test_small_talk(text, actual):
    s = classify_scope(text, 0.1)
    actual(s)
    assert s == SMALL_TALK


@case("TC-SCO-02", M, "Messages with store vocabulary are in scope (even with low similarity)",
      expected="in_scope")
@pytest.mark.parametrize("text", ["Where is my order?", "I want a refund", "Can I pay in instalments?",
                                  "my parcel is damaged", "How do I reset my password?",
                                  "paise wapis kab milenge"])
def test_store_words(text, actual):
    s = classify_scope(text, 0.05)
    actual(s)
    assert s == IN_SCOPE


@case("TC-SCO-03", M, "Strong KB match without store words is in scope",
      input="similarity 0.55", expected="in_scope")
def test_strong_match(actual):
    s = classify_scope("how long does it take to arrive in Karachi", 0.55)
    actual(s)
    assert s == IN_SCOPE


@case("TC-SCO-04", M, "Weak KB match without store words is uncertain",
      input='"who is the prime minister of pakistan", similarity 0.42', expected="uncertain")
def test_uncertain(actual):
    s = classify_scope("who is the prime minister of pakistan", 0.42)
    actual(s)
    assert s == UNCERTAIN


@case("TC-SCO-05", M, "No KB match at all is out of scope", input='"tell me a poem", similarity 0',
      expected="out_of_scope")
def test_out_of_scope(actual):
    s = classify_scope("tell me a poem", 0.0)
    actual(s)
    assert s == OUT_OF_SCOPE


@case("TC-SCO-06", M, "Off-topic Roman Urdu needs a very strong match (>=0.65)",
      input='"aam ka kia rate hy", similarity 0.50', expected="out_of_scope")
def test_roman_urdu_off_topic(actual):
    s = classify_scope("aam ka kia rate hy", 0.50)
    actual(s)
    assert s == OUT_OF_SCOPE


@case("TC-SCO-07", M, "Roman Urdu with strong KB match is in scope",
      input='"mujhe kab tak mil jayega", similarity 0.70', expected="in_scope")
def test_roman_urdu_strong(actual):
    s = classify_scope("mujhe kab tak mil jayega", 0.70)
    actual(s)
    assert s == IN_SCOPE


@case("TC-SCO-08", "Roman Urdu detection", "Detects Roman Urdu text", expected="True")
@pytest.mark.parametrize("text", ["Mera order kab aayega?", "refund kaise milega mujhe", "aap ki service bakwas hai"])
def test_is_roman_urdu(text, actual):
    r = is_roman_urdu(text)
    actual(r)
    assert r is True


@case("TC-SCO-09", "Roman Urdu detection", "Does not flag English text as Roman Urdu", expected="False")
@pytest.mark.parametrize("text", ["Where is my order?", "I want to talk to a manager", "How do refunds work?"])
def test_not_roman_urdu(text, actual):
    r = is_roman_urdu(text)
    actual(r)
    assert r is False
