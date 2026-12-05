"""One call runs the pipeline: evidence pack -> observations -> gate -> brief -> markdown.

Fails closed: if the LLM cannot be obtained or extraction raises, the observations are not ok and the gate
escalates (cannot_assess_observations). If only the brief fails, the gate decision is still returned with an
unverified brief. The deterministic pack and decision are always returned.
"""
import json
import time
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path

from investigation.brief import Brief, render_markdown, write_brief
from investigation.data import load_customer_data
from investigation.evidence import build_evidence_pack
from investigation.gate import decide
from investigation.observations import Observations, extract_observations

LOG = Path(__file__).resolve().parents[1] / "logs" / "investigations.jsonl"


def _log(incident_id: str, decision, brief: Brief, latency_ms: int) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    row = {"timestamp": datetime.now(timezone.utc).isoformat(), "incident_id": incident_id,
           "decision": decision.decision, "rules": [f.rule for f in decision.fired],
           "verified": brief.verified, "latency_ms": latency_ms}
    with LOG.open("a") as fh:
        fh.write(json.dumps(row) + "\n")


def investigate(incident_id: str, llm=None) -> dict:
    t0 = time.time()
    pack = build_evidence_pack(load_customer_data(), incident_id)   # KeyError for an unknown incident
    llm_error = None
    try:
        if llm is None:
            from providers import get_chat_model
            llm = get_chat_model()
        obs = extract_observations(pack, llm)
    except Exception as exc:  # LLM unavailable: fail closed
        obs, llm_error = Observations(ok=False), str(exc)
    decision = decide(pack, obs)
    if llm_error is not None:
        brief = Brief(verified=False, problems=[f"LLM unavailable: {llm_error}"])
    else:
        try:
            brief = write_brief(pack, decision, llm)
        except Exception as exc:
            brief = Brief(verified=False, problems=[f"LLM unavailable: {exc}"])
    latency_ms = int((time.time() - t0) * 1000)
    result = {"pack": pack, "observations": obs, "decision": decision, "brief": brief,
              "markdown": render_markdown(pack, decision, brief), "latency_ms": latency_ms}
    _log(incident_id, decision, brief, latency_ms)
    return result


def to_json(result: dict) -> dict:
    return json.loads(json.dumps({k: asdict(v) if is_dataclass(v) and not isinstance(v, type) else v
                                  for k, v in result.items()}, default=str))
