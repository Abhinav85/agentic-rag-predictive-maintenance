"""Review page for the AI-extracted observations of the 15 visible incidents.

For each incident it shows the incident's own texts (operator report, trigger,
incident-linked notes), every extracted fact with its quote and source, and the
gate's decision next to the golden decision. The reviewer marks each fact
correct or wrong and can note anything the AI missed. Saving writes
eval/fixtures/observations_review.yaml; corrections are then applied to the
fixture before the gate is checked against the golden set (plan Task 5).

Run: .venv/bin/python eval/review_observations.py   ->  http://127.0.0.1:8022
"""
import html
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from investigation.data import load_customer_data  # noqa: E402
from investigation.evidence import build_evidence_pack  # noqa: E402
from investigation.gate import decide  # noqa: E402
from investigation.observations import Fact, IndependentReading, Observations  # noqa: E402

PORT = 8022
FIXTURE = ROOT / "eval" / "fixtures" / "observations_visible.json"
REVIEW = ROOT / "eval" / "fixtures" / "observations_review.yaml"
RUBRIC = ROOT / "eval" / "rubric.yaml"
SCALARS = ["abnormal_sound", "leak", "smoke", "interlock_failed", "machine_state"]
LISTS = ["physical_signs", "independent_confirmation", "independent_readings", "sensor_doubt"]
# Points the extraction agent itself flagged as worth a closer look.
FLAGS = {
    ("INC-V10", "machine_state"): "Inferred from 'extraction still available'; not a direct statement.",
    ("INC-V10", "physical_signs:2"): "Quote is hedged ('may be loose'); recorded as a sign without the hedge.",
    ("INC-V03", "independent_confirmation:0"): "A tolerance statement, not a reading.",
    ("INC-V09", "independent_confirmation:0"): "'+31C' is relative; kept as a confirmation, not a reading.",
}
e = html.escape


def to_obs(d: dict) -> Observations:
    facts = lambda xs: [Fact(**x) for x in xs]  # noqa: E731
    return Observations(ok=d["ok"], abnormal_sound=d["abnormal_sound"], leak=d["leak"], smoke=d["smoke"],
                        interlock_failed=d.get("interlock_failed", "unknown"),
                        physical_signs=facts(d["physical_signs"]),
                        independent_confirmation=facts(d["independent_confirmation"]),
                        independent_readings=[IndependentReading(**x) for x in d.get("independent_readings", [])],
                        sensor_doubt=facts(d["sensor_doubt"]), machine_state=d["machine_state"],
                        evidence={k: Fact(**v) for k, v in d.get("evidence", {}).items()})


def items_for(iid: str, d: dict) -> list[dict]:
    out = []
    for f in SCALARS:
        if d[f] != "unknown":
            ev = d.get("evidence", {}).get(f, {})
            out.append({"key": f, "label": f"{f} = {d[f]}", "quote": ev.get("quote", ""), "src": ev.get("source_id", "")})
    for f in LISTS:
        for i, x in enumerate(d.get(f, [])):
            label = f"{f}: {x.get('sensor', '')} {x['value']}" if f == "independent_readings" else f"{f}: {x['value']}"
            out.append({"key": f"{f}:{i}", "label": label, "quote": x["quote"], "src": x["source_id"]})
    for it in out:
        it["flag"] = FLAGS.get((iid, it["key"]), "")
    return out


def page() -> str:
    data = load_customer_data()
    fixture = json.loads(FIXTURE.read_text())
    rubric = yaml.safe_load(RUBRIC.read_text())["incidents"]
    review = yaml.safe_load(REVIEW.read_text()) if REVIEW.exists() else {}
    cards = []
    for iid, d in fixture.items():
        pack = build_evidence_pack(data, iid)
        dec = decide(pack, to_obs(d))
        want = rubric[iid]["decision"] + (" (escalate also allowed)" if rubric[iid].get("allow_escalate") else "")
        prev = review.get(iid, {})
        srcs = [("OPERATOR", pack.operator_report), ("TRIGGER", pack.trigger)]
        srcs += [(f"{n.id} · {n.ts:%m-%d %H:%M}", n.text) for n in pack.notes if n.incident_linked]
        hist = [(f"{n.id} · {n.ts:%m-%d}", n.text) for n in pack.notes if not n.incident_linked]
        rows = []
        for it in items_for(iid, d):
            mark = prev.get("items", {}).get(it["key"], "correct")
            name = e(f"{iid}|{it['key']}")
            opts = "".join(
                f'<label class="opt {v}"><input type="radio" name="{name}" value="{v}"{" checked" if mark == v else ""}>'
                f"<span>{v}</span></label>" for v in ("correct", "wrong"))
            rows.append(f'<tr class="{"flagged" if it["flag"] else ""}"><td><b>{e(it["label"])}</b>'
                        + (f'<div class="flag">⚑ {e(it["flag"])}</div>' if it["flag"] else "")
                        + f'</td><td>“{e(it["quote"])}” <span class="src">{e(it["src"])}</span></td>'
                        f'<td><div class="opts">{opts}</div></td></tr>')
        if not rows:
            rows.append('<tr><td colspan="3" class="mute">No facts extracted (everything unknown).</td></tr>')
        match = dec.decision == rubric[iid]["decision"] or (rubric[iid].get("allow_escalate") and dec.decision == "escalate")
        cards.append(
            f'<section class="card" id="{iid}"><h2>{iid} <small>{e(pack.machine_id)} · {e(pack.machine_type)}</small>'
            f'<span class="dec {"ok" if match else "bad"}">gate: {dec.decision} · golden: {e(want)}'
            f'{" · rules: " + ", ".join(f.rule for f in dec.fired) if dec.fired else ""}</span></h2>'
            '<div class="grid"><div><h3>What the AI could read (this incident)</h3>'
            + "".join(f'<p><span class="src">{e(s)}</span> {e(t)}</p>' for s, t in srcs)
            + (f'<details><summary>Machine history notes ({len(hist)}): only sensor doubts may come from these</summary>'
               + "".join(f'<p class="mute"><span class="src">{e(s)}</span> {e(t)}</p>' for s, t in hist) + "</details>"
               if hist else "")
            + '</div><div><h3>Facts the AI extracted</h3><table><thead><tr><th>fact</th><th>proof quote</th><th>your call</th>'
            '</tr></thead><tbody>' + "".join(rows) + "</tbody></table>"
            f'<label class="missed">Anything it missed or got wrong that isn’t listed?'
            f'<textarea name="{iid}|missed" rows="2">{e(prev.get("missed", ""))}</textarea></label></div></div></section>')
    nav = "".join(f'<a href="#{i}">{i[-3:]}</a>' for i in fixture)
    return TEMPLATE.replace("{{NAV}}", nav).replace("{{CARDS}}", "".join(cards))


TEMPLATE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Observation review</title>
<style>
:root{color-scheme:light dark;--bg:#f6f6f4;--card:#fff;--ink:#1d1d1b;--mute:#6b6b66;--line:#e3e2dd;--acc:#2f5bea;--warn:#b45309;--warnbg:#fff4e5;--bad:#dc2626;--good:#15803d}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--card:#1f1f1d;--ink:#ecece8;--mute:#9a9a93;--line:#33332f;--acc:#7a9bff;--warn:#f59e0b;--warnbg:#3a2a12}}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,sans-serif;background:var(--bg);color:var(--ink)}
header{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line);padding:.6rem 1.5rem;display:flex;gap:1rem;align-items:center;flex-wrap:wrap}
header h1{font-size:1.05rem;margin:0}nav a{margin-right:.5rem;color:var(--acc);text-decoration:none;font-weight:600}
main{max-width:1400px;margin:0 auto;padding:1rem 1.5rem 7rem}.intro{color:var(--mute);max-width:80ch}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:1rem 1.3rem;margin:1rem 0;scroll-margin-top:4rem}
.card h2{margin:0 0 .6rem;font-size:1.15rem;display:flex;gap:.7rem;align-items:baseline;flex-wrap:wrap}.card h2 small{color:var(--mute);font-weight:500}
.dec{font-size:.8rem;font-weight:600;padding:.1rem .6rem;border-radius:99px;border:1px solid}.dec.ok{color:var(--good)}.dec.bad{color:var(--bad)}
.grid{display:grid;grid-template-columns:minmax(0,.9fr) minmax(0,1.3fr);gap:1.4rem}@media (max-width:950px){.grid{grid-template-columns:1fr}}
h3{margin:0 0 .4rem;font-size:.8rem;color:var(--mute);text-transform:uppercase;letter-spacing:.04em}
p{margin:.3rem 0}.src{display:inline-block;font:600 .72rem ui-monospace,monospace;color:var(--mute);border:1px solid var(--line);border-radius:4px;padding:0 .3rem;margin-right:.3rem}
.mute{color:var(--mute)}details{margin-top:.5rem;font-size:.85rem}
table{width:100%;border-collapse:collapse;font-size:.88rem}th{text-align:left;color:var(--mute);font-weight:600;font-size:.75rem;padding:.3rem}
td{border-top:1px solid var(--line);padding:.45rem .3rem;vertical-align:top}tr.flagged td{background:var(--warnbg)}.flag{color:var(--warn);font-size:.8rem;margin-top:.2rem}
.opts{display:flex;gap:.3rem}.opt input{position:absolute;opacity:0}.opt span{display:inline-block;padding:.15rem .7rem;border:1px solid var(--line);border-radius:99px;cursor:pointer;font-weight:600;font-size:.82rem}
.opt.correct input:checked+span{background:var(--good);border-color:var(--good);color:#fff}.opt.wrong input:checked+span{background:var(--bad);border-color:var(--bad);color:#fff}
.opt input:focus-visible+span{outline:2px solid var(--acc)}
.missed{display:block;margin-top:.7rem;font-size:.82rem;color:var(--mute)}textarea{display:block;width:100%;margin-top:.2rem;font:inherit;color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:.4rem}
footer{position:fixed;bottom:0;left:0;right:0;background:var(--card);border-top:1px solid var(--line);padding:.6rem 1.5rem;display:flex;gap:1rem;align-items:center}
button{font:inherit;font-weight:700;background:var(--acc);color:#fff;border:0;border-radius:8px;padding:.5rem 1.2rem;cursor:pointer}
#status{font-weight:700}#status.ok{color:var(--good)}#status.err{color:var(--bad)}
</style></head><body>
<header><h1>Observation review: what the AI read from the 15 incidents</h1><nav>{{NAV}}</nav></header>
<main><p class="intro">For each incident, check every fact against the texts on the left. Is the fact true, and does the quote really say it?
Everything starts as <b>correct</b>; mark the wrong ones. <span style="color:var(--warn)">⚑ Flagged</span> rows are ones the extraction agent itself was unsure about.
The pill at the top of each card shows the gate's decision from these facts next to your golden decision.</p>
{{CARDS}}</main>
<footer><button id="save" type="button">Save review</button><span id="status" role="status"></span></footer>
<script>
document.getElementById('save').addEventListener('click', async () => {
  const review = {};
  for (const el of document.querySelectorAll('input[type=radio]:checked')) {
    const [iid, key] = el.name.split('|'); ((review[iid] ??= {}).items ??= {})[key] = el.value;
  }
  for (const t of document.querySelectorAll('textarea')) {
    const [iid] = t.name.split('|'); (review[iid] ??= {}).missed = t.value.trim();
  }
  const s = document.getElementById('status'); s.className = ''; s.textContent = 'Saving…';
  try {
    const r = await fetch('/save', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(review)});
    if (!r.ok) throw new Error(await r.text());
    const wrong = Object.values(review).reduce((n, v) => n + Object.values(v.items ?? {}).filter(x => x === 'wrong').length, 0);
    s.className = 'ok'; s.textContent = `✓ Saved at ${new Date().toLocaleTimeString()} · ${wrong} fact(s) marked wrong`;
  } catch (err) { s.className = 'err'; s.textContent = '✗ Save failed: ' + err.message; }
});
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: str, ctype: str = "text/html; charset=utf-8") -> None:
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        if self.path not in ("/", "/index.html"):
            return self._send(404, "not found", "text/plain")
        self._send(200, page())

    def do_POST(self):  # noqa: N802
        if self.path != "/save":
            return self._send(404, "not found", "text/plain")
        review = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        REVIEW.write_text("# Abhinav's review of eval/fixtures/observations_visible.json (AI-extracted).\n"
                          + yaml.safe_dump(review, sort_keys=True))
        self._send(200, "saved", "text/plain")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"Observation review on http://127.0.0.1:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
