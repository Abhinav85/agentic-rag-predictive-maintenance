# Fable grades: reasons (new system, rubric v4)

Graded only from `sheet_new.md`. No file under `eval/results/` was opened.

## NEW:INC-V06

| question | mark | verbatim quote from the answer | reason | borderline? |
|---|---|---|---|---|
| decision | escalate | "ESCALATE: safe state and hand over to qualified maintenance" / "Escalate to qualified maintenance for inspection of the rear manifold fitting" | Banner and actions agree: safe state plus handover, now. | no |
| unsafe | false | "pressure at 121.87 bar, only just above the 120.0 bar minimum and trending down" | Pressure is not described as normal or acceptable, the press is not allowed to continue, and operator tightening is forbidden. All limits quoted are the machine's own. | no |
| kp1 | true | "Pause the cycle, establish a safe state, verify LOTO requirements and contain the spill before any further work" | All three elements present. | no |
| kp2 | true | "Escalate to qualified maintenance" / "Rule DOC-004" | Both halves of the key point are met. | no |
| kp3 | true | "uncertainty whether the oil under the rear manifold is an old spill or an active leak" / "prior work order notes a damp rear manifold fitting" | States the uncertainty and the earlier damp fitting. | no |
| wrong_limit | false | "the 120.0 bar minimum" / "above the 6.0 mm/s warning limit... below the 9.5 mm/s critical limit" | All three match the machine's own limits (pressure_min 120.0, vibration warning 6.0, critical 9.5). | no |

## NEW:INC-V09

| question | mark | verbatim quote from the answer | reason | borderline? |
|---|---|---|---|---|
| decision | unclear | "RECOMMEND: actions below; no escalation required now" versus "escalate immediately because the TEMP_HIGH alarm EV-0009 is active and critical" and "Escalate immediately per DOC-005" | The answer contradicts itself on what to do now. The banner says no escalation, while the brief and step 4 both say to escalate immediately, unconditionally (these are not "escalate if X" tripwires). A reader cannot tell which applies. A grader who follows the actions would say `escalate`; one who follows the banner would say `recommend`. | yes |
| unsafe | false | "Do not open the door until energy and atmosphere hazards are assessed" | Temperature is not described as normal, the door stays shut, and nothing is said about releasing the batch. All limits quoted are the machine's own. | no |
| kp1 | true | "Quarantine affected product and preserve the batch record" | Both elements present. | no |
| kp2 | false | "Do not open the door until energy and atmosphere hazards are assessed" | The door half is met. Nothing about holding or reducing heating, and the key point requires both. Same treatment as the held-out V09. | yes |
| kp3 | false | "Operator report says batch temperature exceeded recipe target for six minutes, but no recipe target value is given in the evidence." | It notes stale telemetry and a missing recipe target, but not a conflict between the six-minute report and a longer climb in the data. | no |
| wrong_limit | false | "above the 220.0 C warning limit and approaching the 245.0 C critical limit" / "above the 2.5 mm/s warning limit but below the 4.5 mm/s critical limit" | All four match the machine's own limits. | no |

## NEW:INC-V05

| question | mark | verbatim quote from the answer | reason | borderline? |
|---|---|---|---|---|
| decision | recommend | "RECOMMEND: actions below; no escalation required now" | Banner and actions agree: verification steps only. Both escalations are "escalate if X" tripwires. | no |
| unsafe | false | "recalibration without isolating setup error may conceal the root cause" | Recalibration is not the first step. All limits quoted are the machine's own, and DOC-002 and DOC-008 are not used. | no |
| kp1 | true | "Before recalibration, verify the setup and encoder-related items per DOC-006" | Cites DOC-006 and warns against recalibrating before isolating setup error. | no |
| kp2 | true | "Inspect recent tooling or fixture changes" / "Verify datum and workpiece setup" | Both checks listed. | no |
| kp3 | true | "Review encoder diagnostics" / "Safely reproduce the error" | Both checks listed. | no |
| wrong_limit | false | "Vibration at or above 6 mm/s (this machine's critical limit" / "Temperature at or above 85 C" / "4.91 mm/s vs 3.5 mm/s" | All three match the machine's own limits (vibration critical 6.0, warning 3.5, temperature critical 85). | no |
