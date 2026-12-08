"""Frustration / abuse monitor: services/frustration_service.py"""
import uuid
import pytest
from tc import case
from app.services.frustration_service import (
    ABUSIVE, ANGRY, ANNOYED, CALM, FRUSTRATED, FrustrationTracker,
)

M = "Frustration monitor"


def conv():
    return str(uuid.uuid4())


@case("TC-FRU-01", M, "Calm neutral message stays calm, no alert",
      input='"How do refunds work?" (Neutral)', expected="label=calm, should_alert=False")
def test_calm(actual):
    a = FrustrationTracker().assess(conv(), "How do refunds work?", "Neutral", 0.8)
    actual(f"label={a.label}, level={a.level:.2f}, alert={a.should_alert}")
    assert a.label == CALM and not a.should_alert


@case("TC-FRU-02", M, "Profanity (English, masked, Roman Urdu) is abusive and alerts at once",
      expected="label=abusive, should_alert=True")
@pytest.mark.parametrize("text", ["this is fucking useless", "what the f*** is this", "bc kya bakwas hai",
                                  "you bastard"])
def test_abusive(text, actual):
    a = FrustrationTracker().assess(conv(), text, "Negative", 0.9)
    actual(f"label={a.label}, reasons={a.reasons}, alert={a.should_alert}")
    assert a.label == ABUSIVE and a.should_alert and a.abusive


@case("TC-FRU-03", M, "Insults are angry and alert", expected="label=angry, should_alert=True")
@pytest.mark.parametrize("text", ["you are useless", "worst service ever, scammers", "bakwas service"])
def test_insult(text, actual):
    a = FrustrationTracker().assess(conv(), text, "Negative", 0.9)
    actual(f"label={a.label}, reasons={a.reasons}, alert={a.should_alert}")
    assert a.label == ANGRY and a.should_alert


@case("TC-FRU-04", M, "Impatience cue is detected", input='"hello?? anyone there"',
      expected='reasons include "impatient"')
def test_impatience(actual):
    a = FrustrationTracker().assess(conv(), "hello?? anyone there", "Neutral", 0.6)
    actual(f"label={a.label}, reasons={a.reasons}")
    assert "impatient" in a.reasons


@case("TC-FRU-05", M, "ALL CAPS / '!!!' counts as shouting", input='"WHERE IS MY ORDER!!!"',
      expected='reasons include "shouting"')
def test_shouting(actual):
    a = FrustrationTracker().assess(conv(), "WHERE IS MY ORDER!!!", "Negative", 0.7)
    actual(f"label={a.label}, reasons={a.reasons}")
    assert "shouting" in a.reasons


@case("TC-FRU-06", M, "Repeating the same message is detected",
      input='"where is my order" sent twice', expected='2nd turn reasons include "repeating themselves"')
def test_repeat(actual):
    t, c = FrustrationTracker(), conv()
    t.assess(c, "where is my order", "Neutral", 0.6)
    a = t.assess(c, "Where is my order?", "Neutral", 0.6)
    actual(f"reasons={a.reasons}")
    assert "repeating themselves" in a.reasons


@case("TC-FRU-07", M, "Asking for a human alerts the admins", input='"I want to talk to a real person"',
      expected="wants_human=True, should_alert=True")
def test_wants_human(actual):
    a = FrustrationTracker().assess(conv(), "I want to talk to a real person", "Neutral", 0.6)
    actual(f"wants_human={a.wants_human}, alert={a.should_alert}, reasons={a.reasons}")
    assert a.wants_human and a.should_alert


@case("TC-FRU-08", M, "Level builds up over several negative messages",
      input="3 negative, impatient messages", expected="label escalates calm/annoyed -> frustrated or angry; alert raised")
def test_escalates(actual):
    t, c = FrustrationTracker(), conv()
    labels = []
    alerts = []
    for msg in ["my order is late", "still waiting for an answer", "how many times do I have to ask, hurry up"]:
        a = t.assess(c, msg, "Negative", 0.9)
        labels.append(a.label)
        alerts.append(a.should_alert)
    actual(f"labels={labels}, alerts={alerts}")
    assert labels[-1] in (FRUSTRATED, ANGRY) and any(alerts)


@case("TC-FRU-09", M, "Calm message cools the level down quickly",
      input="angry-ish turns then 'ok thanks, how do refunds work?'", expected="level drops below previous level, label calm/annoyed")
def test_decay(actual):
    t, c = FrustrationTracker(), conv()
    t.assess(c, "still waiting!!!", "Negative", 0.9)
    before = t.assess(c, "how many times do I need to ask", "Negative", 0.9).level
    after = t.assess(c, "ok thanks, how do refunds work?", "Neutral", 0.7)
    actual(f"before={before:.2f}, after={after.level:.2f}, label={after.label}")
    assert after.level < before and after.label in (CALM, ANNOYED)


@case("TC-FRU-10", M, "Admins are not paged twice for the same severity",
      input="two insulting messages", expected="1st alert=True, 2nd alert=False")
def test_no_duplicate_alert(actual):
    t, c = FrustrationTracker(), conv()
    a1 = t.assess(c, "you are useless", "Negative", 0.9)
    a2 = t.assess(c, "you are so stupid", "Negative", 0.9)
    actual(f"alert1={a1.should_alert}, alert2={a2.should_alert}")
    assert a1.should_alert and not a2.should_alert


@case("TC-FRU-11", M, "reset() forgets a conversation", input="abusive turn, reset, calm turn",
      expected="level after reset is ~0, label calm")
def test_reset(actual):
    t, c = FrustrationTracker(), conv()
    t.assess(c, "fuck this", "Negative", 0.9)
    t.reset(c)
    a = t.assess(c, "hi, where is my parcel?", "Neutral", 0.6)
    actual(f"level={a.level:.2f}, label={a.label}")
    assert a.label == CALM and a.level < 0.5


@case("TC-FRU-12", M, "Payload sent to admin UI has level/label/reasons",
      expected="dict with keys level, label, reasons")
def test_payload(actual):
    p = FrustrationTracker().assess(conv(), "useless", "Negative", 0.8).as_payload()
    actual(p)
    assert set(p) == {"level", "label", "reasons"}
