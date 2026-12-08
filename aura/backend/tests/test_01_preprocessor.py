"""Text preprocessing (FR-C01): services/preprocessor.py"""
import pytest
from tc import case
from app.services.preprocessor import preprocess

M = "Preprocessor"


@case("TC-PRE-01", M, "Converts text to lowercase", input='"Hello World"', expected='"hello world"')
def test_lowercase(actual):
    out = preprocess("Hello World")
    actual(repr(out))
    assert out == "hello world"


@case("TC-PRE-02", M, "Expands English contractions",
      input='"I can\'t login and it\'s not working"', expected='contains "cannot" and "it is"')
def test_contractions(actual):
    out = preprocess("I can't login and it's not working")
    actual(repr(out))
    assert "cannot" in out and "it is" in out


@case("TC-PRE-03", M, "Removes URLs", input='"Visit https://example.com for help"',
      expected="no URL left in output")
def test_url_removal(actual):
    out = preprocess("Visit https://example.com for help")
    actual(repr(out))
    assert "https" not in out and "example.com" not in out


@case("TC-PRE-04", M, "Removes @mentions", input='"@sprintcare I need help with my bill"',
      expected='"@sprintcare" removed, "help" kept')
def test_mentions(actual):
    out = preprocess("@sprintcare I need help with my bill")
    actual(repr(out))
    assert "@sprintcare" not in out and "help" in out


@case("TC-PRE-05", M, "Collapses repeated punctuation", input='"My internet is down!!!"',
      expected='"!!!" collapsed to "!"')
def test_punctuation(actual):
    out = preprocess("My internet is down!!!")
    actual(repr(out))
    assert "!!!" not in out and out.endswith("!")


@case("TC-PRE-06", M, "Strips HTML tags", input='"<b>Important:</b> Your account has been suspended"',
      expected="tags removed, words kept")
def test_html(actual):
    out = preprocess("<b>Important:</b> Your account has been suspended")
    actual(repr(out))
    assert "<b>" not in out and "important" in out


@case("TC-PRE-07", M, "Empty / whitespace input returns empty string", expected='""')
@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_empty(text, actual):
    out = preprocess(text)
    actual(repr(out))
    assert out == ""


@case("TC-PRE-08", M, "Normalises Unicode (NFKC) and replaces non-ASCII symbols",
      input='"ｏｒｄｅｒ status ✓"', expected='"order status" (full-width letters normalised)')
def test_unicode(actual):
    out = preprocess("ｏｒｄｅｒ status ✓")
    actual(repr(out))
    assert out == "order status"


@case("TC-PRE-09", M, "Cleans a noisy real-world complaint end to end",
      input='"@AirlineSupport my flight was cancelled!!! I need a refund ASAP https://t.co/abc123"',
      expected="no @/URL, key words (flight, refund) kept")
def test_combined(actual):
    out = preprocess("@AirlineSupport my flight was cancelled!!! I need a refund ASAP https://t.co/abc123")
    actual(repr(out))
    assert "@" not in out and "https" not in out
    assert "flight" in out and "refund" in out


@case("TC-PRE-10", M, "Collapses extra whitespace", input='"  where   is\n\n my   order  "',
      expected='"where is my order"')
def test_whitespace(actual):
    out = preprocess("  where   is\n\n my   order  ")
    actual(repr(out))
    assert out == "where is my order"
