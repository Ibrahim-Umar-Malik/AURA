"""RAG ingestion + hybrid retrieval over the real knowledge base (FR-C06, FR-C07).

Uses a fresh ChromaDB index of the 14 real KB documents (built in the sandbox by the `client`
fixture) and the real all-MiniLM-L6-v2 embedder. Includes the retrieval evaluation on
evaluation/kb_question_set.csv: for every store question, the document that holds the answer must
be among the top-4 retrieved passages.
"""
import csv
import os
import pytest
from tc import case
from app.config import settings
from app.services.rag_service import get_ingester, get_retriever, _get_collection
from app.services.scope_service import IN_SCOPE, classify_scope

M = "RAG retrieval"
EVAL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "evaluation", "kb_question_set.csv")


def _eval_rows():
    with open(EVAL, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return [r for r in rows if r["source_document"] not in ("-", "") and r["type"] != "escalation"]


EVAL_ROWS = _eval_rows()
_hits: list[bool] = []


def _check(row):
    """(hit, passages) for one evaluation question."""
    q = row["question"]
    previous = None
    if "||" in q:   # follow-up: "first question || follow-up"
        previous, q = [p.strip() for p in q.split("||", 1)]
    res = get_retriever().retrieve(q, previous_query=previous)
    sources = {c.source for c in res}
    expected = row["source_document"].replace("�", "—")
    accepted = {expected}
    if row["type"] == "roman-urdu":   # the Roman Urdu FAQ holds the same facts in Roman Urdu
        accepted.add("Roman Urdu FAQ (Aam Sawalat)")
    return bool(accepted & sources), res


@pytest.fixture(scope="module")
def kb(client):
    return client.kb_sync_summary


@case("TC-RAG-01", M, "Startup sync registers and indexes every KB document in uploads/",
      input="14 .txt files in uploads/", expected="14 registered, 14 indexed, >100 chunks, 0 missing", type="Integration")
def test_sync(kb, actual):
    actual(kb)
    assert kb["registered"] == 14 and kb["indexed"] == 14 and kb["missing_files"] == 0
    assert kb["chunks"] > 100


@case("TC-RAG-02", M, "Second sync is a no-op (nothing re-embedded)", expected="indexed=0, up_to_date=14",
      type="Integration")
def test_resync_noop(kb, run_db, actual):
    from app.services.rag_service import sync_knowledge_base
    s = run_db(sync_knowledge_base)
    actual(s)
    assert s["indexed"] == 0 and s["up_to_date"] == 14


@case("TC-RAG-03", M, "Chunks are stored in ChromaDB with document metadata",
      expected="each chunk has doc_id, title, section, chunker_version", type="Integration")
def test_metadata(kb, actual):
    meta = _get_collection().get(limit=1, include=["metadatas"])["metadatas"][0]
    actual(meta)
    assert {"doc_id", "title", "section", "chunk_index", "chunker_version"} <= set(meta)


@case("TC-RAG-04", M, "Retrieves the right document for a clear question",
      input='"How can I track my order?"', expected="top passage from 'Orders and Order Management', score >= 0.30",
      type="Integration")
def test_basic_retrieval(kb, actual):
    res = get_retriever().retrieve("How can I track my order?")
    actual([(c.source, c.score) for c in res])
    assert res and res[0].source == "Orders and Order Management"
    assert all(c.score >= settings.RAG_MIN_SCORE * 0.8 for c in res)


@case("TC-RAG-05", M, "Returns at most top-k passages", input="top_k=2", expected="<= 2 passages",
      type="Integration")
def test_top_k(kb, actual):
    res = get_retriever().retrieve("refund policy for damaged items", top_k=2)
    actual(len(res))
    assert 0 < len(res) <= 2


@case("TC-RAG-06", M, "Short follow-up uses the previous question for context",
      input='previous "How long does standard delivery take?" + "And what about express?"',
      expected="Shipping and Delivery passage retrieved", type="Integration")
def test_follow_up(kb, actual):
    res = get_retriever().retrieve("And what about express?",
                                   previous_query="How long does standard delivery take?")
    actual([c.source for c in res])
    assert "Shipping and Delivery" in [c.source for c in res]


@case("TC-RAG-07", M, "Unrelated question gets no strong match (relevance floor)",
      input='"Can you write me a poem?"', expected="top similarity < 0.50 -> not treated as in scope",
      type="Integration")
def test_irrelevant(kb, actual):
    res = get_retriever().retrieve("Can you write me a poem?")
    top = max((c.score for c in res), default=0.0)
    scope = classify_scope("Can you write me a poem?", top)
    actual(f"top={top:.2f}, scope={scope}")
    assert top < 0.50 and scope != IN_SCOPE


@case("TC-RAG-08", M, "New document upload is ingested, searchable, and deletable",
      input="temporary doc about 'drone delivery to Skardu'", expected="ingested -> retrieved first -> deleted -> gone",
      type="Integration")
def test_ingest_delete(kb, actual, tmp_path):
    path = tmp_path / "drone.txt"
    path.write_text("DRONE DELIVERY\n--------------\nDrone delivery to Skardu takes 3 hours and costs Rs. 2500.",
                    encoding="utf-8")
    ing = get_ingester()
    n = ing.ingest("test-drone-doc", str(path), "Drone Delivery", "Shipping")
    first = get_retriever().retrieve("drone delivery to Skardu")[0]
    ing.delete_document("test-drone-doc")
    after = [c.chunk_id for c in get_retriever().retrieve("drone delivery to Skardu")]
    actual(f"chunks={n}, top before delete={first.source}, ids after delete={after}")
    assert n == 1 and first.source == "Drone Delivery"
    assert not any(cid.startswith("test-drone-doc") for cid in after)


@case("TC-RAG-09", M, "Empty file is not indexed", input="empty .txt", expected="0 chunks", type="Integration")
def test_empty_file(kb, actual, tmp_path):
    p = tmp_path / "empty.txt"
    p.write_text("", encoding="utf-8")
    n = get_ingester().ingest("test-empty", str(p), "Empty", "x")
    actual(n)
    assert n == 0


@case("TC-RAG-EVAL", "RAG evaluation set", "Answer's source document is in the top-4 retrieved passages",
      expected="expected source document retrieved", type="Integration")
@pytest.mark.parametrize("row", EVAL_ROWS, ids=[r["id"] for r in EVAL_ROWS])
def test_eval_question(row, kb, actual):
    hit, res = _check(row)
    _hits.append(hit)
    actual(f"{row['id']}: retrieved {[(c.source, round(c.score, 2)) for c in res]}")
    assert hit, f"expected '{row['source_document']}'"


@case("TC-RAG-10", M, "Overall retrieval hit-rate on the evaluation set",
      input=f"{len(EVAL_ROWS)} store questions from kb_question_set.csv",
      expected="hit@4 >= 85%", type="Integration")
def test_eval_hit_rate(kb, actual):
    if len(_hits) < len(EVAL_ROWS):   # run standalone: compute here
        _hits[:] = [_check(row)[0] for row in EVAL_ROWS]
    rate = sum(_hits) / len(_hits)
    actual(f"hit@4 = {sum(_hits)}/{len(_hits)} = {rate:.1%}")
    assert rate >= 0.85
