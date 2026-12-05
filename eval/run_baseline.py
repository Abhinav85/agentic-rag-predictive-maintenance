"""Run the 15 visible incidents through the inherited agent, unchanged.

Each incident gets a fresh thread. We record the answer, every tool call with
its output, the escalate flag and wall-clock latency, so failures can be
traced to a cause rather than just observed.
"""
import json
import sys
import time
from pathlib import Path

import pandas as pd
from langchain_core.messages import HumanMessage, ToolMessage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from graph import agent  # noqa: E402

WORKBOOK = ROOT / "eval" / "fixtures" / "Factory_Maintenance_Synthetic_Data_Candidate.xlsx"
# Output file name, e.g. baseline_asis.jsonl (A) or baseline_b.jsonl (B).
# Data source is chosen by FORGEIQ_DATA_DIR / FORGEIQ_CHROMA_DIR (see config.py).
OUT = ROOT / "eval" / "results" / (sys.argv[1] if len(sys.argv) > 1 else "baseline_asis.jsonl")


def prompt_for(inc: pd.Series) -> str:
    return (
        f"Machine {inc.machine_id}. Alarm/trigger: {inc.trigger}. "
        f"Operator report: {inc.operator_report} "
        f"Question: {inc.customer_question}"
    )


def main() -> None:
    incidents = pd.read_excel(WORKBOOK, sheet_name="Visible_Incidents")
    with OUT.open("w") as fh:
        for inc in incidents.itertuples(index=False):
            prompt = prompt_for(pd.Series(inc._asdict()))
            t0 = time.time()
            result = agent.invoke(
                {"messages": [HumanMessage(content=prompt)], "machine_id": "",
                 "sensor_result": "", "escalate": False},
                config={"configurable": {"thread_id": f"baseline-{inc.incident_id}"}},
            )
            msgs = list(result["messages"])
            calls = [
                {"name": c["name"], "args": c["args"]}
                for m in msgs for c in (getattr(m, "tool_calls", None) or [])
            ]
            outputs = [
                {"tool": m.name, "output": str(m.content)[:600]}
                for m in msgs if isinstance(m, ToolMessage)
            ]
            ai_texts = [str(m.content) for m in msgs
                        if getattr(m, "type", "") == "ai" and str(m.content).strip()]
            # `answer` = what the app shows the user (app.py takes the last AI
            # message). When the escalate node fires, that is only the fixed
            # "[ALERT] ..." line, and the LLM's own reasoning is hidden.
            # `llm_answer` keeps the LLM's last real answer, so a generous
            # scoring of the baseline can also be done.
            final = ai_texts[-1] if ai_texts else ""
            llm_answer = next((t for t in reversed(ai_texts) if not t.startswith("[ALERT]")), "")
            row = {
                "incident_id": inc.incident_id, "machine_id": inc.machine_id,
                "prompt": prompt, "answer": final, "llm_answer": llm_answer, "tool_calls": calls,
                "tool_outputs": outputs, "escalate": bool(result.get("escalate")),
                "latency_s": round(time.time() - t0, 1),
            }
            fh.write(json.dumps(row) + "\n")
            print(f"{inc.incident_id}: {row['latency_s']}s tools={[c['name'] for c in calls]} escalate={row['escalate']}", flush=True)


if __name__ == "__main__":
    main()
