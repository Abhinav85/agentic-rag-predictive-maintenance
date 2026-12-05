# investigation/observations.py (types only for now; extraction added in Task 4)
from dataclasses import dataclass, field

# Allowed values for each scalar field. Anything else (wrong case is fixed first) becomes "unknown",
# so an unexpected word such as "active" can never be read as a definite answer.
ALLOWED = {
    "abnormal_sound": {"yes", "no", "unknown"},
    "leak": {"confirmed", "suspected", "none", "unknown"},
    "smoke": {"yes", "no", "unknown"},
    "interlock_failed": {"yes", "no", "unknown"},
    "machine_state": {"running", "stopped", "paused", "isolated", "unknown"},
}

# Short names an extractor may use for a sensor -> the evidence pack's sensor keys.
SENSOR_ALIASES = {"vibration": "vibration_mm_s", "temperature": "temperature_c",
                  "pressure": "pressure_bar", "speed": "rpm"}


@dataclass
class Fact:
    value: str
    quote: str
    source_id: str           # note_id, or "OPERATOR" for the operator report


@dataclass
class IndependentReading:
    """A number from a handheld meter, probe or local gauge, quoted from a note or the operator report."""
    sensor: str              # vibration_mm_s / temperature_c / pressure_bar / rpm
    value: float
    quote: str
    source_id: str

    def __post_init__(self):
        name = str(self.sensor).strip().lower()
        self.sensor = SENSOR_ALIASES.get(name, name)
        self.value = float(self.value)


@dataclass
class Observations:
    ok: bool
    abnormal_sound: str = "unknown"          # yes / no / unknown
    leak: str = "unknown"                    # confirmed / suspected / none / unknown
    smoke: str = "unknown"                   # yes / no / unknown
    interlock_failed: str = "unknown"        # yes / no / unknown
    physical_signs: list[Fact] = field(default_factory=list)
    independent_confirmation: list[Fact] = field(default_factory=list)
    independent_readings: list[IndependentReading] = field(default_factory=list)
    sensor_doubt: list[Fact] = field(default_factory=list)
    machine_state: str = "unknown"           # running / stopped / paused / isolated / unknown
    evidence: dict = field(default_factory=dict)   # field -> Fact backing a non-list value

    def __post_init__(self):
        self.ok = self.ok is True            # anything but a real True (e.g. the string "false") fails closed
        for name, allowed in ALLOWED.items():
            value = getattr(self, name)
            value = value.strip().lower() if isinstance(value, str) else "unknown"
            setattr(self, name, value if value in allowed else "unknown")
