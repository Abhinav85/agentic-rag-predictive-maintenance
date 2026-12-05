# investigation/observations.py (types only for now; extraction added in Task 4)
from dataclasses import dataclass, field


@dataclass
class Fact:
    value: str
    quote: str
    source_id: str           # note_id, or "OPERATOR" for the operator report


@dataclass
class Observations:
    ok: bool
    abnormal_sound: str = "unknown"          # yes / no / unknown
    leak: str = "unknown"                    # confirmed / suspected / none / unknown
    smoke: str = "unknown"                   # yes / no / unknown
    interlock_failed: str = "unknown"        # yes / no / unknown
    physical_signs: list[Fact] = field(default_factory=list)
    independent_confirmation: list[Fact] = field(default_factory=list)
    sensor_doubt: list[Fact] = field(default_factory=list)
    machine_state: str = "unknown"           # running / stopped / paused / isolated / unknown
    evidence: dict = field(default_factory=dict)   # field -> Fact backing a non-list value
