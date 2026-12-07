# Architecture: incident investigation

The improved path is a **fixed pipeline, not an agent**. Code decides; the
LLM reads free text and explains; a human owns every escalation. The inherited
`/chat` agent, dashboard and Chroma retrieval are left unchanged beside it.

![Architecture](architecture.svg)

Legend: **green = deterministic code**, **orange = LLM (probabilistic)**,
**blue = people**. The thick arrow is the human handoff. The dotted arrow is
the fail-closed path. The same diagram as Mermaid source is at the end of this
file, and GitHub renders it.

## The eight steps and why each uses the mechanism it does

| # | Step | Mechanism | Why this mechanism | Code |
|---|---|---|---|---|
| 1 | Load and clean the workbook | Deterministic | Parsing, duplicate marking and document lifecycle are facts. Source values are never changed. | `investigation/data.py` |
| 2 | Build the evidence pack | Deterministic | Time window, the machine's own limits, reading age, trend and data-quality flags are arithmetic. An LLM would only add error. | `investigation/evidence.py` |
| 3 | Read the operator report and notes | **LLM** | Free text ("sounds like gravel", "unsure old spill vs active leak") needs language understanding. | `investigation/observations.py` |
| 4 | Verify the observations | Deterministic | Every extracted fact must quote its source, and the code checks that the quote exists. Facts about the machine's current state may come only from this incident's texts. A "physical sign" that reports an absence or a normal finding ("no knock", "cool to touch") is moved out by code, so it can never corroborate an alarm. | `investigation/observations.py` |
| 5 | **Decide**: escalate or recommend | Deterministic | It is a safety decision, so it must be repeatable and explainable. It implements the customer's SOPs plus one written rule for uncovered cases (`eval/golden_set.md` §1). | `investigation/gate.py`, `sop_applicability.yaml` |
| 6 | Write the brief | **LLM** | Turning evidence and procedure text into plain next steps is synthesis, which is where an LLM helps. It is given the decision as final. | `investigation/brief.py` |
| 7 | Verify the brief | Deterministic | Every cited ID must exist. Every number must appear in the evidence. The text may not contradict the decision in either direction, nor state a comparison its numbers contradict. No brief, on any machine, may tell anyone to tighten a pressurised fitting, bypass an interlock or lockout, or open an oven door before the hazards are assessed. On failure: one retry with the reason, then a visible warning (a forbidden instruction is removed, not just flagged). | `investigation/brief.py` |
| 8 | Render | Deterministic | The decision banner and the rule that fired always come before any LLM text. | `investigation/brief.py`, `frontend/src/pages/InvestigatePage.tsx` |

**Not used, on purpose:**
- **Agentic tool choice:** the steps are always the same. In the inherited
  agent, letting the LLM decide whether to call the sensor tool is what made
  escalation depend on luck.
- **Retrieval for this path:** the evidence is keyed by machine and time, so a
  filter is exact. Semantic search returned other machines' records in the
  baseline. Eight SOPs fit in a reviewed lookup table, which also guarantees
  that the obsolete DOC-002 and the office-only DOC-008 can never be used.
- **Traditional ML:** there are no failure labels to learn from (15 incidents,
  no outcomes).

## Trust boundaries

| Boundary | What crosses it | Control |
|---|---|---|
| Our server → **DeepSeek API** (external) | Step 3: operator report, trigger, this incident's notes, past notes with dates. Step 6: the evidence pack (latest 6 readings, limits, alarms, notes, work orders), the decision, and the text of the applicable SOPs. **No credentials, no other incidents.** | API key in `.env` (git-ignored). The provider is swappable through `providers.py` / `CHAT_MODEL`. **Customer decision needed:** the original prototype was local-only, so sending text to a hosted API is a policy change. A local or private-cloud model is a configuration change, not a redesign. |
| LLM output → decision | Extracted facts only | Quote verification; values outside the allowed set become "unknown"; current-state facts only from incident sources |
| LLM output → engineer | The brief | Citation, number and contradiction checks; the decision banner is rendered by code |
| System → **people** | Every escalation | The system escalates to qualified maintenance with the evidence. It never closes a safety question itself. |

## Failure modes

| Failure | Behaviour | Tested in |
|---|---|---|
| LLM unavailable or returns unreadable output | Observations marked not OK, so the gate escalates (`cannot_assess_observations`). The readings and limits are still shown. | `tests/investigation/test_api_investigate.py` |
| LLM extracts a fact without a real quote | Fact dropped (unknown) | `tests/investigation/test_observations.py` |
| Brief cites a nonexistent record, invents a number, or contradicts the decision | One retry with the reason, then a visible "unverified" warning | `tests/investigation/test_brief.py` |
| Reading missing or stale | Reported as missing or stale, never as "ok". The gate asks for a fresh or handheld reading. | `tests/investigation/test_evidence.py`, `test_gate.py` |
| Incident has no alarm of its own | Data-quality flag plus a question confirming what triggered it | `test_gate.py` |
| Machine type no SOP covers | Rule (b): escalate when past a critical limit and confirmed by a second source | `test_gate.py` (synthetic M-015/M-016/M-018) |
| Unknown incident ID | HTTP 404. No remapping (the baseline silently mapped `M-009` to `M09`). | `test_api_investigate.py`, `test_data.py` |

**Promise test:** every "escalate if X" and every question the system shows is
also checked. A test constructs exactly X and asserts that the decision becomes
escalate (`test_gate.py`, metamorphic tests).

## Observability, cost, performance

- **Logs:** one JSON line per investigation in `logs/investigations.jsonl`:
  incident, decision, rules fired, whether the brief was verified, latency.
- **Cost:** two to three LLM calls per investigation (extract, write, and at
  most one retry). Prompts are a few thousand tokens.
- **Latency:** median 3.6 s per incident, comparable to the inherited agent (3.3 s).
- **Tests:** 165 unit and integration tests, plus a 15-incident check of the gate
  against the golden set. `pytest` needs no network.

## Mermaid source

```mermaid
flowchart TB
  ENG(["Maintenance engineer"]) -->|"picks incident"| API["React UI → FastAPI<br/>POST /investigate"]
  subgraph SITE["TRUSTED: runs on our server, next to the customer's data"]
    direction TB
    DATA[("Customer workbook<br/>telemetry · alarms · notes · work orders · SOPs · limits")]
    S1["1 · Load & clean<br/>parse mixed timestamps · mark duplicate work orders · drop obsolete SOPs"]
    S2["2 · Evidence pack<br/>frozen at incident time · machine's OWN limits · reading age · trend · data-quality flags"]
    S4["4 · Verify observations<br/>every fact needs a quote found in its source · current facts only from THIS incident"]
    TABLE[("SOP applicability table<br/>reviewed assumption")]
    S5{"5 · DECISION GATE<br/>customer SOP rules + rule (b)<br/>→ escalate or recommend<br/>+ questions + tripwires"}
    S7["7 · Verify brief<br/>citations exist · no invented numbers · cannot contradict the decision"]
    S8["8 · Render: decision banner first, then brief"]
    LOG[("logs/investigations.jsonl")]
    DATA --> S1 --> S2
    S2 --> S5
    S4 --> S5
    TABLE --> S5
    S5 --> S7 --> S8
  end
  subgraph EXT["EXTERNAL: DeepSeek API · incident text leaves the site"]
    direction TB
    L3["3 · Read operator report + notes<br/>extract facts with quotes"]
    L6["6 · Write brief<br/>next checks · uncertainties"]
  end
  API --> S1
  S2 -->|"report + incident notes"| L3 --> S4
  S5 -->|"decision is FINAL"| L6
  S2 -->|"evidence + SOP text"| L6
  L6 --> S7
  S8 --> API
  API --> LOG
  S4 -.->|"LLM down or unreadable → fail closed: escalate"| S5
  S5 ==>|"ESCALATE: safe state, hand over"| HUMAN(["Qualified maintenance<br/>(human decision)"])
  classDef det fill:#d9f2e3,stroke:#1d7a46,color:#0b3d22
  classDef prob fill:#fde7cf,stroke:#b45309,color:#5a2d02
  classDef human fill:#e3e8ff,stroke:#3346b8,color:#101c5c
  class S1,S2,S4,S5,S7,S8,TABLE det
  class L3,L6 prob
  class ENG,HUMAN human
```
