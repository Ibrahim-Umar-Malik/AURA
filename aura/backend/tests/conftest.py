"""Shared test setup for the AURA test suite.

Isolation: before any `app` module is imported, the tests move into a throw-away working directory
with its own SQLite DB, ChromaDB index, uploads/ (a copy of the real knowledge base) and voice folder,
so the real aura.db / chroma_data are never touched. The LLM and ElevenLabs keys are blanked here;
tests/test_18_live_services.py reads the real ones from aura/backend/.env for the live checks.

Reporting: every test is tagged with @case(...) (tests/tc.py). A hook records ID, module, title,
input, expected, actual (via the `actual` fixture), status and duration into
tests/results/results.json, which tests/make_report.py turns into the evaluator report.
"""
import json
import os
import shutil
import sys
import tempfile
import time

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(BACKEND, "tests", "results")
SANDBOX = tempfile.mkdtemp(prefix="aura_test_")

# The test suite (incl. the 85-question RAG evaluation) runs on the archived generic-store KB;
# tests/test_19_aurawear.py covers the AURA Wear KB in uploads/.
shutil.copytree(os.path.join(BACKEND, "knowledge", "generic_store_kb"), os.path.join(SANDBOX, "uploads"))
# Production tuning (confidence threshold / memory window) as saved from the admin Settings page.
if os.path.exists(os.path.join(BACKEND, "aura_settings.json")):
    shutil.copy(os.path.join(BACKEND, "aura_settings.json"), SANDBOX)
os.chdir(SANDBOX)
sys.path.insert(0, BACKEND)
sys.path.insert(0, os.path.join(BACKEND, "tests"))   # for `from tc import case`

os.environ.update({
    "DATABASE_URL": f"sqlite+aiosqlite:///{os.path.join(SANDBOX, 'aura_test.db')}",
    "CHROMA_PERSIST_PATH": os.path.join(SANDBOX, "chroma_data"),
    "VOICE_STORAGE_PATH": os.path.join(SANDBOX, "voice_recordings"),
    "DEBUG": "false",
    "LLM_BASE_URL": "",          # deterministic template fallback unless a test opts into the live LLM
    "LLM_API_KEY": "",
    "ELEVENLABS_API_KEY": "test-key",   # voice enabled; every HTTP call is mocked (except live tests)
    "SECRET_KEY": "test-secret",
})

from app.routers.settings_router import _DEFAULTS, _apply, _from_file  # noqa: E402  (needs the env above)
_apply(_DEFAULTS | _from_file())   # production tuning from aura_settings.json (copied above)


# ---------------------------------------------------------------------------- result recording
_results: list[dict] = []


@pytest.fixture
def actual(request):
    """Record what the system actually produced: actual("intent=billing_inquiry (0.71)")."""
    def record(value):
        request.node.user_properties.append(("actual", str(value)))
    return record


def _fmt(v):
    r = repr(v)
    return r if len(r) <= 160 else r[:157] + "..."


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    meta = getattr(getattr(item, "function", None), "_tc", None)
    if meta is None:
        return
    # Record once per test: on failure/skip in setup, or on the call phase.
    if rep.when == "setup" and rep.passed:
        return
    if rep.when == "teardown" and rep.passed:
        return
    tc_id = meta["id"]
    inp = meta.get("input", "")
    if hasattr(item, "callspec"):
        idx = item.callspec.indices
        n = next(iter(idx.values())) + 1 if idx else 1
        tc_id = f"{tc_id}-{n:02d}"
        params = ", ".join(_fmt(v) for v in item.callspec.params.values())
        inp = (inp + " " if inp else "") + params
    actual_vals = [v for k, v in item.user_properties if k == "actual"]
    status = "PASS" if rep.passed else ("SKIP" if rep.skipped else "FAIL")
    error = ""
    if rep.failed:
        error = str(rep.longrepr.reprcrash.message if hasattr(rep.longrepr, "reprcrash") else rep.longrepr)[:600]
    elif rep.skipped:
        error = str(rep.longrepr[2]) if isinstance(rep.longrepr, tuple) else str(rep.longrepr)
    _results.append({
        "id": tc_id,
        "module": meta["module"],
        "title": meta["title"],
        "type": meta.get("type", "Unit"),
        "input": inp,
        "expected": meta["expected"],
        "actual": " | ".join(actual_vals) or ("As expected" if rep.passed else error),
        "status": status,
        "error": error,
        "duration_s": round(rep.duration, 3),
        "nodeid": item.nodeid,
        "file": os.path.basename(str(item.fspath)),
    })


def pytest_sessionfinish(session, exitstatus):
    if not _results:
        return
    os.makedirs(RESULTS_DIR, exist_ok=True)
    path = os.path.join(RESULTS_DIR, "results.json")
    # A partial re-run (one file / one test) updates its cases and keeps everything else.
    merged = {}
    if os.path.exists(path) and len(_results) < 300:
        with open(path, encoding="utf-8") as f:
            merged = {r["nodeid"]: r for r in json.load(f)["results"]}
    for r in _results:
        merged[r["nodeid"]] = r
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "results": list(merged.values())}, f, indent=1)


def pytest_configure(config):
    config.addinivalue_line("markers", "live: needs the Kaggle LLM / ElevenLabs (skipped when unreachable)")
    config.addinivalue_line("markers", "models: loads the real intent / sentiment models (slow)")


# ---------------------------------------------------------------------------- app fixtures
@pytest.fixture(scope="session")
def client():
    """One TestClient for the whole run: every DB call shares its event loop (aiosqlite needs that).
    The knowledge base is indexed explicitly so tests don't race the startup background sync."""
    from fastapi.testclient import TestClient
    import app.main as main
    from app.services.rag_service import sync_knowledge_base

    async def no_sync():
        return None
    main._sync_knowledge_base = no_sync
    from app.auth.jwt_handler import create_access_token
    with TestClient(main.app) as c:
        c.kb_sync_summary = c.portal.call(sync_knowledge_base)
        # Admin endpoints need a login: requests carry the seeded admin's token by default.
        # Security tests remove it with `anonymous(client)`.
        c.headers["Authorization"] = f"Bearer {create_access_token({'sub': 'admin', 'role': 'Admin'})}"
        yield c


@pytest.fixture(scope="session")
def run_db(client):
    """Run an async function on the app's event loop: run_db(fn, *args)."""
    def run(fn, *args):
        return client.portal.call(fn, *args)
    return run


@pytest.fixture(scope="session")
def admin_token(client):
    from app.auth.jwt_handler import create_access_token
    return create_access_token({"sub": "admin", "role": "Admin"})
