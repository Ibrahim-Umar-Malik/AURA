"""RAG document processing (FR-C06): chunking, headers, BM25 keyword index in services/rag_service.py"""
from tc import case
from app.config import settings
from app.services.rag_service import (
    _BM25, _heading_case, _read_header, _split_sections, _tokens, chunk_document,
)

M = "RAG chunking"

DOC = """KNOWLEDGE BASE DOCUMENT
Category: Returns and Refunds
Last Updated: May 2026
=====================

This document covers returns.

RETURN POLICY
-------------
Items can be returned within 14 days of delivery.

Refunds are paid back within 5 to 7 working days.

COMMON QUESTIONS
----------------
Q: Can I return a used item?
A: No, items must be unused.

Q: Who pays for return shipping?
A: The store pays if the item is faulty.
"""


@case("TC-CHK-01", M, "Reads the Category header and strips the document banner",
      input="KB file with 'Category: Returns and Refunds'", expected="category='Returns and Refunds', banner removed")
def test_header(actual):
    category, body = _read_header(DOC)
    actual(f"category={category!r}, body starts={body.strip()[:30]!r}")
    assert category == "Returns and Refunds" and "KNOWLEDGE BASE DOCUMENT" not in body


@case("TC-CHK-02", M, "Splits sections on underlined headings and title-cases them",
      expected="sections ['Return Policy', 'Common Questions'] after the intro")
def test_sections(actual):
    _, body = _read_header(DOC)
    names = [n for n, _ in _split_sections(body)]
    actual(names)
    assert names[-2:] == ["Return Policy", "Common Questions"]


@case("TC-CHK-03", M, "Heading case keeps acronyms in brackets", input='"BUY NOW PAY LATER (BNPL)"',
      expected='"Buy Now Pay Later (BNPL)"')
def test_heading_case(actual):
    out = _heading_case("BUY NOW PAY LATER (BNPL)")
    actual(out)
    assert out == "Buy Now Pay Later (BNPL)"


@case("TC-CHK-04", M, "Each FAQ Q/A pair becomes its own chunk; short intro dropped",
      expected="3 chunks (1 policy + 2 separate FAQ pairs); intro not indexed")
def test_faq_chunks(actual):
    _, body = _read_header(DOC)
    chunks = chunk_document(body, "Returns and Refunds")
    actual([c.text.split("\n")[0] + " :: " + c.text.split("\n")[1][:30] for c in chunks])
    assert len(chunks) == 3
    assert sum(c.text.count("Q:") for c in chunks) == 2 and all(c.text.count("Q:") <= 1 for c in chunks)
    assert not any("This document covers" in c.text for c in chunks)


@case("TC-CHK-05", M, "Every chunk is prefixed with 'Document › Section' context",
      expected='first line like "Returns and Refunds › Return Policy"')
def test_context_prefix(actual):
    _, body = _read_header(DOC)
    first_lines = [c.text.split("\n")[0] for c in chunk_document(body, "Returns and Refunds")]
    actual(first_lines)
    assert first_lines[0] == "Returns and Refunds › Return Policy"
    assert all(l.startswith("Returns and Refunds › ") for l in first_lines)


@case("TC-CHK-06", M, "Long sections are split on sentence boundaries within the size limit",
      input=f"one 60-sentence paragraph, limit {settings.RAG_CHUNK_SIZE} chars",
      expected="several chunks, each body <= limit, ending on a full sentence")
def test_long_split(actual):
    para = " ".join(f"Sentence number {i} explains a delivery rule in detail." for i in range(60))
    chunks = chunk_document(f"DELIVERY\n--------\n{para}", "Shipping")
    bodies = [c.text.split("\n", 1)[1] for c in chunks]
    actual(f"{len(chunks)} chunks, sizes={[len(b) for b in bodies]}")
    assert len(chunks) > 1
    assert all(len(b) <= settings.RAG_CHUNK_SIZE for b in bodies)
    assert all(b.endswith(".") for b in bodies)


@case("TC-CHK-07", M, "BM25 tokenizer removes stop-words and normalises plurals",
      input='"How do I return my shoes and deliveries?"', expected="['return', 'shoe', 'delivery']")
def test_tokens(actual):
    toks = _tokens("How do I return my shoes and deliveries?")
    actual(toks)
    assert toks == ["return", "shoe", "delivery"]


@case("TC-CHK-08", M, "BM25 ranks the keyword-matching chunk first",
      input='query "refund timeline" over 3 chunks', expected="chunk 'b' (about refunds) ranked first")
def test_bm25(actual):
    idx = _BM25(["a", "b", "c"], ["Track your order under My Orders.",
                                   "Refund timeline: refunds take 5 to 7 working days.",
                                   "Premium membership costs Rs. 999."])
    res = idx.search("refund timeline", 3)
    actual(res)
    assert res[0][0] == "b" and all(cid != "c" for cid, _ in res)
