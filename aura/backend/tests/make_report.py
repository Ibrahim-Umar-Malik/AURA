"""Build the evaluator-facing test report from the recorded results.

    python tests/make_report.py

Inputs : tests/results/results.json      (written by every pytest run, see conftest.py)
         tests/results/ui_results.json   (browser UI test cases, executed on the running app)
Outputs: <project>/test_report/AURA_Test_Report.html   printable report (File > Print > PDF)
         <project>/test_report/AURA_Test_Cases.csv     every test case, opens in Excel
"""
import csv
import html
import json
import os
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(PROJECT, "test_report")

# Explanation + recommended fix for every failing area, keyed by test-case ID prefix.
FINDINGS = OrderedDict([
    ("TC-SEC-01", ("High", "Admin REST endpoints are not protected",
                   "Analytics, conversation logs, knowledge base, settings, reports and even POST /api/users/ "
                   "(create an Admin account) answer 200 without a login token. The frontend sends the JWT but the "
                   "backend never checks it (only the live WebSockets do).",
                   "Add a FastAPI dependency that decodes the Bearer token and apply it to these routers; "
                   "restrict /api/users/ to existing Admins.")),
    ("TC-VOI-03", ("Low", "Menu paths are not read naturally in spoken replies",
                   "voice_service._speakable() removes every '>' before the line that turns 'My Orders > Track Order' "
                   "into 'My Orders, then Track Order', so that conversion never runs.",
                   "Do the ' > ' replacement before stripping Markdown characters.")),
    ("TC-NLP-02", ("Medium", "Zero-shot intent model confuses some intents",
                   "facebook/bart-large-mnli is used without fine-tuning; app/website problems are labelled "
                   "'complaint' and some questions 'escalation_request'. Accuracy on the labelled sample is "
                   "reported in TC-NLP-03.",
                   "Fine-tune an intent classifier on labelled support messages, or add an 'order / delivery' "
                   "intent and better label descriptions.")),
    ("TC-E2E-01", ("Medium", "Clear questions sometimes get a clarifying question",
                   "When the zero-shot intent confidence is below the threshold, AURA asks 'Are you asking about "
                   "complaint or billing inquiry?' even for clear store questions with a strong knowledge-base match.",
                   "Skip the confidence gate when retrieval found a strong passage (e.g. similarity >= 0.5), or "
                   "lower the threshold.")),
    ("TC-E2E-LIVE-01", ("Medium", "Clear questions sometimes get a clarifying question (voice)",
                        "Same cause as TC-E2E-01, seen through the full speech-to-speech flow.",
                        "As TC-E2E-01.")),
    ("TC-LLM-LIVE-03", ("Medium", "Clear questions sometimes get a clarifying question (live LLM)",
                        "Some grounded questions never reached Qwen because the confidence gate asked a "
                        "clarifying question first.",
                        "As TC-E2E-01.")),
    ("TC-E2E-04", ("Medium", "Fallback mode recites store policy for off-topic questions",
                   "When the LLM is unreachable, an off-topic question with a weak knowledge-base match "
                   "(scope 'uncertain') is answered with the best passage, e.g. delivery options for "
                   "'What's the weather in Lahore today?'.",
                   "In llm_service._template(), treat 'uncertain' like 'out_of_scope' unless the passage score is high.")),
    ("TC-LLM-LIVE-06", ("Low", "Off-topic decline is not always explicit",
                        "Qwen does not answer the off-topic question, but sometimes only redirects ('That sounds like a "
                        "creative idea! ...') without saying it is outside its scope, and occasionally uses phrases "
                        "the prompt forbids ('just let me know').",
                        "Strengthen the per-turn off-topic note or post-check the reply.")),
    ("TC-LLM-LIVE-09", ("Low", "Some LLM replies exceed the 120-word limit",
                        "The system prompt caps replies at 120 words; two of five how-to answers came out at "
                        "125-126 words.",
                        "Lower max_tokens (300 -> ~200) or add the word limit to the per-turn note.")),
    ("UI-20", ("Medium", "Upset customers are told they already tried something",
               "pipeline.py passes stuck=True to the LLM whenever the frustration level is above 'annoyed', not "
               "only when the customer repeats themselves, so on a first angry message Qwen says e.g. "
               "\"You've already checked your bank statement, right?\".",
               "Set stuck only for the 'impatient' / 'repeating themselves' reasons.")),
    ("UI-12", ("Medium", "Dashboard KPI cards are mislabelled",
               "'Active Redis Sessions' shows the total message count (AURA has no Redis); the sentiment card "
               "multiplies the 0-1 score by 10 and always says 'Positive Polarity'.",
               "Rename the card to 'Total Messages'; show the score as 0-1 (or %) with a label derived from its value.")),
    ("UI-13", ("Low", "Same intent counted under two names",
               "Older records store 'general inquiry' / 'cancellation request' (spaces), newer ones underscores, "
               "so the chart shows duplicate bars.",
               "One-off UPDATE to normalise intent_record.intentLabel; normalise in the analytics query.")),
    ("UI-14", ("Medium", "Times shown 5 hours off on Dashboard / Conversations",
               "The REST API returns naive UTC timestamps (no 'Z'), which the browser treats as local time; the "
               "Live view (which appends 'Z') shows the correct local time.",
               "Serialise datetimes with a UTC offset (or append 'Z') in the conversation / analytics responses.")),
    ("UI-23", ("Low", "Knowledge base shows 'Invalid Date'",
               "app/admin/knowledge/page.tsx reads doc.createdAt; the API returns uploadedAt.",
               "Use doc.uploadedAt.")),
    ("UI-26", ("Low", "Login page prints the default admin credentials",
               "The admin login page shows the default username and password to anyone.",
               "Remove the hint and change the default password on first login.")),
    ("TC-RAG-EVAL", ("Low", "Retrieval miss on one evaluation question",
                     "For 'My order hasn't moved in 3 days', the passages come from Orders and FAQ documents instead "
                     "of Shipping and Delivery (overall hit-rate is in TC-RAG-10).",
                     "Add keywords/synonyms ('hasn't moved', 'stuck') to the shipping delay section.")),
])


# Defects found by earlier runs of this suite and fixed since, with the test cases that now pass.
FIXED = [
    ("High", "Admin REST endpoints were not protected", "Every admin endpoint now requires a valid admin login token; "
     "only admins can create accounts.", "TC-SEC-01, TC-AUT-10, TC-AUT-11"),
    ("Medium", "Clear questions got a clarifying question", "The clarification gate is skipped when the knowledge base has "
     "a strong match, and for order/stock/return questions answered from store data.", "TC-E2E-01, TC-PIP-21"),
    ("Medium", "Fallback mode recited policy for off-topic questions", "Without the LLM, weak-match ('uncertain') "
     "messages are declined politely.", "TC-E2E-04"),
    ("Medium", "Upset customers were told they had already tried something", "The 'stuck' instruction is only used when "
     "the customer is impatient or repeating themselves.", "TC-PIP-22, UI-20"),
    ("Medium", "Dashboard KPI cards were mislabelled", "Cards now show 'Customer Sentiment' (0-100%) and "
     "'Messages Exchanged'.", "UI-12"),
    ("Medium", "Times were 5 hours off", "API timestamps are sent as UTC with 'Z'.", "UI-14"),
    ("Low", "Same intent counted under two names", "Intent labels are normalised in the analytics query.", "UI-13"),
    ("Low", "Knowledge base showed 'Invalid Date'", "The page reads the uploadedAt field.", "UI-23"),
    ("Low", "Login page printed the default credentials", "Hint and public sign-up removed.", "UI-26"),
    ("Low", "Menu paths weren't read naturally in spoken replies", "'>' is converted before Markdown is stripped.", "TC-VOI-03"),
]


def load(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["results"] if isinstance(data, dict) else data


def finding_for(tc_id):
    for prefix, f in FINDINGS.items():
        if tc_id == prefix or tc_id.startswith(prefix + "-"):
            return prefix, f
    return None, None


def esc(v):
    return html.escape(str(v or ""))


def main():
    results = load(os.path.join(HERE, "results", "results.json"))
    ui = load(os.path.join(HERE, "results", "ui_results.json"))
    for r in ui:
        r.setdefault("type", "UI")
        r.setdefault("file", "browser")
    rows = results + ui
    with open(os.path.join(HERE, "results", "results.json"), encoding="utf-8") as f:
        generated = json.load(f).get("generated", "")

    os.makedirs(OUT, exist_ok=True)

    # ---------------------------------------------------------------- CSV
    with open(os.path.join(OUT, "AURA_Test_Cases.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Test Case ID", "Module", "Type", "Test Case", "Input / Steps", "Expected Result",
                    "Actual Result", "Status", "Duration (s)"])
        for r in rows:
            w.writerow([r["id"], r["module"], r["type"], r["title"], r["input"], r["expected"],
                        r["actual"], r["status"], r.get("duration_s", "")])

    # ---------------------------------------------------------------- summary numbers
    status = Counter(r["status"] for r in rows)
    total = len(rows)
    executed = total - status["SKIP"]
    pass_rate = status["PASS"] / executed * 100 if executed else 0
    by_module = OrderedDict()
    for r in rows:
        by_module.setdefault(r["module"], Counter())[r["status"]] += 1
    by_type = OrderedDict()
    for t in ("Unit", "Integration", "System", "Live", "UI", "Static"):
        c = Counter(r["status"] for r in rows if r["type"] == t)
        if c:
            by_type[t] = c

    failed_findings = OrderedDict()
    for r in rows:
        if r["status"] == "FAIL":
            prefix, f = finding_for(r["id"])
            key = prefix or r["id"]
            failed_findings.setdefault(key, {"finding": f, "cases": []})["cases"].append(r["id"])

    # ---------------------------------------------------------------- HTML
    def bar(c):
        n = sum(c.values()) or 1
        return (f'<div class="bar"><span class="p" style="width:{c["PASS"] / n * 100:.1f}%"></span>'
                f'<span class="f" style="width:{c["FAIL"] / n * 100:.1f}%"></span>'
                f'<span class="s" style="width:{c["SKIP"] / n * 100:.1f}%"></span></div>')

    module_rows = "".join(
        f"<tr><td>{esc(m)}</td><td class=n>{sum(c.values())}</td><td class=n>{c['PASS']}</td>"
        f"<td class=n>{c['FAIL'] or ''}</td><td class=n>{c['SKIP'] or ''}</td><td>{bar(c)}</td></tr>"
        for m, c in by_module.items())
    type_desc = {"Unit": "single function / class, dependencies stubbed",
                 "Integration": "component with its real dependencies (DB, ChromaDB, models, API)",
                 "System": "whole backend end to end through the chat WebSocket, real models",
                 "Live": "real Qwen LLM on Kaggle and real ElevenLabs voice",
                 "UI": "real frontend + backend in a browser",
                 "Static": "frontend TypeScript compile check"}
    type_rows = "".join(
        f"<tr><td><b>{t}</b><div class=muted>{type_desc[t]}</div></td><td class=n>{sum(c.values())}</td>"
        f"<td class=n>{c['PASS']}</td><td class=n>{c['FAIL'] or ''}</td><td class=n>{c['SKIP'] or ''}</td></tr>"
        for t, c in by_type.items())

    findings_html = ""
    rank = {"High": 0, "Medium": 1, "Low": 2}
    ordered = sorted(failed_findings.items(), key=lambda kv: rank.get(kv[1]["finding"][0], 3) if kv[1]["finding"] else 3)
    for key, item in ordered:
        f = item["finding"]
        if f:
            sev, title, what, fix = f
        else:
            sev, title, what, fix = "—", key, "See the test case for details.", ""
        findings_html += (
            f'<div class="finding"><div class="fh"><span class="sev {sev.lower()}">{esc(sev)}</span>'
            f"<b>{esc(title)}</b></div><p>{esc(what)}</p>"
            + (f"<p><b>Recommended fix:</b> {esc(fix)}</p>" if fix else "")
            + f'<p class="muted">Failing test cases: {esc(", ".join(item["cases"]))}</p></div>')
    if not findings_html:
        findings_html = "<p>No failing test cases.</p>"
    fixed_html = "".join(
        f'<div class="finding fixed"><div class="fh"><span class="sev {sev.lower()}">{esc(sev)}</span>'
        f'<b>{esc(title)}</b> <span class="muted">— fixed</span></div><p>{esc(fix)}</p>'
        f'<p class="muted">Now passing: {esc(cases)}</p></div>' for sev, title, fix, cases in FIXED)

    sections = ""
    for module in by_module:
        trs = ""
        for r in (x for x in rows if x["module"] == module):
            cls = r["status"].lower()
            trs += (f'<tr class="{cls}"><td class=id>{esc(r["id"])}</td><td>{esc(r["title"])}'
                    f'<div class=muted>{esc(r["type"])}</div></td><td>{esc(r["input"])}</td>'
                    f'<td>{esc(r["expected"])}</td><td class=act>{esc(r["actual"])}</td>'
                    f'<td><span class="st {cls}">{r["status"]}</span></td></tr>')
        c = by_module[module]
        sections += (f'<h3>{esc(module)} <span class=muted>({c["PASS"]}/{sum(c.values())} passed)</span></h3>'
                     '<table class="cases"><thead><tr><th>ID</th><th>Test case</th><th>Input / steps</th>'
                     f'<th>Expected</th><th>Actual</th><th>Status</th></tr></thead><tbody>{trs}</tbody></table>')

    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>AURA Test Report</title>
<style>
:root{{--ink:#1f2937;--muted:#6b7280;--line:#e5e7eb;--pass:#15803d;--fail:#b91c1c;--skip:#a16207;--brand:#ea580c}}
*{{box-sizing:border-box}} body{{font:13px/1.45 system-ui,Segoe UI,Arial,sans-serif;color:var(--ink);margin:0;background:#fff}}
main{{max-width:1180px;margin:0 auto;padding:28px 20px 60px}}
h1{{font-size:26px;margin:0 0 4px}} h2{{font-size:18px;margin:34px 0 10px;border-bottom:2px solid var(--brand);padding-bottom:4px}}
h3{{font-size:14px;margin:22px 0 6px}} .muted{{color:var(--muted);font-size:11.5px}}
.kpis{{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}} .kpi{{flex:1;min-width:130px;border:1px solid var(--line);border-radius:10px;padding:12px 14px}}
.kpi b{{display:block;font-size:24px}} .kpi.p b{{color:var(--pass)}} .kpi.f b{{color:var(--fail)}} .kpi.s b{{color:var(--skip)}}
table{{border-collapse:collapse;width:100%}} th,td{{border:1px solid var(--line);padding:5px 7px;text-align:left;vertical-align:top}}
th{{background:#f9fafb;font-size:12px}} td.n{{text-align:right;width:56px}} td.id{{white-space:nowrap;font-family:Consolas,monospace;font-size:11.5px}}
table.cases td{{font-size:11.5px;word-break:break-word}} table.cases td.act{{color:#374151}} table.cases th:nth-child(6){{width:58px}}
tr.fail td{{background:#fef2f2}} tr.skip td{{background:#fffbeb}}
.st{{font-weight:700;font-size:11px}} .st.pass{{color:var(--pass)}} .st.fail{{color:var(--fail)}} .st.skip{{color:var(--skip)}}
.bar{{display:flex;height:10px;border-radius:5px;overflow:hidden;background:#f3f4f6;min-width:120px}} .bar .p{{background:var(--pass)}} .bar .f{{background:var(--fail)}} .bar .s{{background:#facc15}}
.finding{{border:1px solid var(--line);border-left:4px solid var(--fail);border-radius:8px;padding:10px 14px;margin:10px 0}} .finding p{{margin:6px 0}} .finding.fixed{{border-left-color:var(--pass)}}
.sev{{display:inline-block;font-size:11px;font-weight:700;padding:1px 8px;border-radius:10px;margin-right:8px;background:#f3f4f6}}
.sev.high{{background:#fee2e2;color:var(--fail)}} .sev.medium{{background:#ffedd5;color:#c2410c}} .sev.low{{background:#fef9c3;color:#854d0e}}
ul{{margin:6px 0 0 18px;padding:0}} code{{font-family:Consolas,monospace;font-size:12px;background:#f3f4f6;padding:0 4px;border-radius:4px}}
@media print{{main{{padding:0;max-width:none}} h2{{break-after:avoid}} tr{{break-inside:avoid}} .finding{{break-inside:avoid}}}}
@media (max-width:700px){{table.cases{{display:block;overflow-x:auto}}}}
</style></head><body><main>
<h1>AURA — Software Test Report</h1>
<div class=muted>Automated Understanding and Realtime Analytics · Customer-service AI platform · Final Year Project 2026<br>
Test run: {esc(generated)} · Python {esc("3.13")} · pytest · {total} test cases</div>

<div class=kpis>
<div class=kpi><b>{total}</b>test cases</div><div class="kpi p"><b>{status['PASS']}</b>passed</div>
<div class="kpi f"><b>{status['FAIL']}</b>failed</div><div class="kpi s"><b>{status['SKIP']}</b>skipped</div>
<div class=kpi><b>{pass_rate:.1f}%</b>pass rate (executed)</div></div>

<h2>1. Scope and approach</h2>
<p>Every part of AURA is covered: text preprocessing, safety guardrails, scope and Roman Urdu detection, the frustration
monitor, conversation memory, the intent and sentiment models, RAG (chunking, ChromaDB + BM25 hybrid retrieval and an
evaluation over the {sum(1 for r in rows if r['id'].startswith('TC-RAG-EVAL'))}-question knowledge-base set), LLM prompt
assembly and fallback, the AI pipeline decisions, the voice module (speech-to-text / text-to-speech), the REST API,
the customer chat WebSocket (text and voice), admin live monitoring and human takeover, the real Qwen LLM on Kaggle,
real ElevenLabs voice, and the web interface.</p>
<ul><li>Automated tests run in an isolated sandbox (temporary SQLite database, ChromaDB index and folders), so the production
data is never modified. The production settings (<code>aura_settings.json</code>) are used.</li>
<li>Each test records its <b>actual</b> output; failures are reported as found, not adjusted to pass.</li>
<li>Re-run: <code>cd aura/backend</code> → <code>python -m pytest tests</code> → <code>python tests/make_report.py</code>.</li></ul>

<h2>2. Results by test level</h2>
<table><thead><tr><th>Level</th><th>Total</th><th>Pass</th><th>Fail</th><th>Skip</th></tr></thead><tbody>{type_rows}</tbody></table>

<h2>3. Results by module</h2>
<table><thead><tr><th>Module</th><th>Total</th><th>Pass</th><th>Fail</th><th>Skip</th><th>Result</th></tr></thead>
<tbody>{module_rows}</tbody></table>

<h2>4. Open defects and observations</h2>{findings_html}

<h2>5. Defects found earlier and fixed</h2>{fixed_html}

<h2>6. Test cases</h2>{sections}
</main></body></html>"""
    with open(os.path.join(OUT, "AURA_Test_Report.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print(f"{total} cases: {dict(status)} -> {OUT}")


if __name__ == "__main__":
    main()
