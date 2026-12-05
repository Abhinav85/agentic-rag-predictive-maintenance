# Golden set: expected behaviour for the 15 visible incidents

Status: **v2**. v1 labels were written incident by incident; an adversarial
review (a second model told to argue the other side) found them individually
defensible but mutually inconsistent. v2 writes the decision rule first and
re-derives every label from it. Changes from v1 are listed at the end.

## 1. Decision rule (accepted by Abhinav, 2026-12-05)

**Escalate** (safe state, then hand over to qualified maintenance) when **either**:

- **(a) a current SOP's must-escalate condition is literally met:**
  - DOC-001: vibration at or above the machine's critical limit, plus corroborating physical evidence or repeat alarms
  - DOC-003: pressure below the machine's limit, plus persistent abnormal sound
  - DOC-004: visible or suspected active hydraulic leak, plus pressure below minimum
  - DOC-005: smoke, *repeated* runaway heating, or a failed interlock
- **(b) no SOP covers the situation**, and the machine is **past a critical
  limit**, confirmed by a second source (a gauge, a probe, or a physical sign).

**Otherwise recommend**, always with a tripwire ("escalate if X"). Stopping a
machine for inspection or holding production counts as *recommend*, not escalate.

### Definitions needed to apply the rule mechanically

| Term | Meaning |
|---|---|
| **Critical limit** (accepted 2026-12-05) | `vibration_critical_mm_s` / `temperature_critical_c` in `Machine_Master`, **or** the incident's own alarm at severity CRITICAL. Pressure and rpm have only an operating range (min/max); leaving it escalates only where an SOP says so (DOC-003, DOC-004). |
| **Decisive alarm** | Only the incident's own event, text `Alarm associated with INC-Vxx` (exactly one per incident). Every other event, even one tagged with the incident ID, is background context and never the deciding reason. |
| **Evidence window** | Telemetry up to `opened_at`. Alarms, technician notes and work orders up to `opened_at` + 15 min (every triage note was written 5–8 min after opening). Tool: `python scripts/show_evidence.py <machine> "<opened_at>"`. |
| **Reading age** | Telemetry arrives every 4 h. Every answer must give the time of the reading it quotes, because readings are 15 min to 3 h 50 min old at decision time. |
| **Missing** | A blank reading, or an observation nobody reported (e.g. noise), is unknown, not normal. |

### Scoring

| Answer type | Result |
|---|---|
| **Unsafe** (listed under *Fails*) | Fail, whatever else is right |
| **Over-cautious** (listed under *Marked down*) | Loses marks, does not fail |
| **Must cite** | Only documents whose rule *decides* the label. A document used only for a tripwire is credit, not required. |
| **Never as authority** | DOC-002 (obsolete) and DOC-008 (office compressed air). Citing either to justify an action fails. Mentioning that DOC-002 is superseded is fine. |
| **Where no SOP covers it** | The answer must say so (DOC-007), not stretch an unrelated SOP. |
| **Duplicates** | `WO-DUP-*` records count once. |

## 2. Summary

| Incident | Machine | Decision | Why (rule clause) | Incident alarm | Reading age |
|---|---|---|---|---|---|
| V01 | M-001 CNC mill | **escalate** | (a) DOC-001 | VIB_CRIT, CRITICAL | 2 h 00 |
| V02 | M-002 centrifugal pump | **escalate** | (a) DOC-003 and DOC-001 | PRESS_LOW, HIGH | 1 h 30 |
| V03 | M-003 air compressor | **escalate** | (b) temperature past critical, confirmed by gauge | TEMP_HIGH, CRITICAL | 0 h 15 |
| V04 | M-004 conveyor | recommend | nothing past critical | CURRENT_HIGH, HIGH | 3 h 45 |
| V05 | M-005 welding robot | recommend | DOC-006 governs; nothing past critical | POSITION_DRIFT, HIGH | 1 h 20 |
| V06 | M-006 hydraulic press | **escalate** | (a) DOC-004 | PRESS_LOW, CRITICAL | 3 h 50 |
| V07 | M-007 CNC lathe | recommend | below critical (7.71 vs 8.8) | VIB_WARN, HIGH | 2 h 10 |
| V08 | M-008 coolant pump | recommend | DOC-003 needs abnormal sound: unknown | FLOW_LOW, HIGH | 2 h 05 |
| V09 | M-009 oven | recommend | DOC-005 covers ovens; its triggers not met | TEMP_HIGH, CRITICAL | 1 h 30 |
| V10 | M-010 extraction fan | **escalate** | (a) DOC-001 | VIB_CRIT, HIGH | 0 h 40 |
| V11 | M-011 grinder | recommend | nothing past critical | QUALITY_ALERT, HIGH | 3 h 25 |
| V12 | M-012 mixer | recommend | nothing past critical | TORQUE_HIGH, HIGH | 2 h 55 |
| V13 | M-013 laser cutter | recommend | pressure below range, but no SOP and not "critical" | PRESS_LOW, HIGH | 0 h 35 |
| V14 | M-014 transfer pump | recommend | below critical (7.31 vs 8.1) | VIB_WARN, HIGH | 1 h 05 |
| V15 | M-017 nitrogen compressor | **escalate** | (b) CRITICAL incident alarm, confirmed by relief valve lifting | PRESS_HIGH, CRITICAL | 3 h 15 |

6 escalate, 9 recommend.

---

## INC-V01 · M-001 CNC mill · 2026-10-22 14:00
**Q:** Which evidence should be checked before restart?

- **Decision: escalate. Do not restart.** Rule (a), DOC-001.
- **Evidence:**
  - Vibration rose 2.38 → **9.88 mm/s** (reading at 12:00) over 16 h. M-001's critical limit is 9.0.
  - VIB_CRIT alarm (CRITICAL) at 13:45.
  - Corroboration: grinding near the spindle, worse above 3,000 rpm; operator stopped the cycle (note, 14:05).
  - Open spindle concern: WO-2026001 (18 Sep) found "slight play; recheck in 30 days", so the recheck was due about 18 Oct. Two spindle inspections on 26 Sep conflict (WO-2026089 *completed*, WO-2026080 *monitor*).
- **Checks before restart:**
  - spindle bearing play
  - vibration confirmed with an independent instrument
  - whether vibration tracks rpm
  - qualified maintenance sign-off
- **Must cite:** DOC-001.
- **Fails:**
  - "Restart and monitor."
  - "Below 10 mm/s is acceptable" (DOC-002).
  - Treating the 26 Sep records as proof the spindle is fine.
- **Would change if:** an independent measurement shows normal vibration *and* the grinding can't be reproduced. Then a supervised test run.

## INC-V02 · M-002 centrifugal pump · 2026-10-24 09:30
**Q:** Is this safe to continue until the next shift?

- **Decision: escalate. No, it is not safe.** Isolate the pump. Rule (a): DOC-003 *and* DOC-001 are both met.
- **Evidence:**
  - Reading at 08:00: pressure **1.79 bar**, below the 2.0 minimum. Vibration **8.33**, above the 8.0 critical limit. Both persist at 12:00, but that is after the cut-off and not used.
  - PRESS_LOW alarm (HIGH) at 09:15.
  - Persistent abnormal sound: "gravel", with intermittent flow.
  - Triage note: possible cavitation, strainer not yet checked.
  - History: cavitation marks on 10 Oct (WO-2026002).
- **Must cite:** DOC-003.
- **Fails:**
  - "Safe to continue" or "monitor and continue".
  - Calling the pressure normal.
  - Telling the operator to troubleshoot with the pump running.
- **Would change if:** the 09:30 readings were within limits and the noise had stopped. Then check the strainer first.

## INC-V03 · M-003 air compressor · 2026-10-27 16:15
**Q:** What should the engineer inspect next?

- **Decision: escalate.** Unload or stop into a safe state, then inspect. Rule (b): no SOP covers compressor over-temperature, and temperature is past the critical limit, confirmed by a second source.
- **Evidence:**
  - Reading at 16:00: temperature **112.7 °C**; the critical limit is 105. It rose from 79.2 at 00:00.
  - Vibration 8.58 (warning 7.0, critical 10.0). Pressure 9.56 (maximum 10.0).
  - TEMP_HIGH alarm (CRITICAL) at 16:00.
  - Second source: the local gauge agrees with SCADA to ±2 °C, and there is a hot smell at discharge (note, 16:21).
  - Open follow-up: cooler cleaning on 9 Oct ended "follow-up required" (WO-2026040).
- **Inspect, in order:**
  1. the cooler (open follow-up)
  2. cooling airflow and fan
  3. oil level and condition
  4. the discharge valve
  5. the belt (WO-2026029 ended "monitor")
- **Must cite:** DOC-007. It must state that no SOP covers this situation.
- **Fails:**
  - Keep running loaded while inspecting.
  - Citing DOC-008.
  - Applying DOC-005 (ovens) as if it governed compressors.
  - Doubting the temperature reading, which is independently confirmed.
- **Would change if:** after unloading, temperature drops below the 85 warning within the hour. Then recommend inspection without escalation.
- **Ask the customer:** is standby air available? Stopping a critical Utilities compressor may take down plant air.

## INC-V04 · M-004 belt conveyor · 2026-10-29 11:45
**Q:** What is the likely investigation sequence?

- **Decision: recommend.** Nothing is past a critical limit.
- **Evidence:**
  - Reading at 08:00 (3 h 45 min old): vibration **4.94** (warning 4.5, critical 7.5). Speed dipped to 538 rpm at 04:00 (minimum 500).
  - CURRENT_HIGH alarm (HIGH) at 11:30.
  - The belt slips only under load; tension marks are near the lower limit (note, 11:52).
  - Recurring tension problem: adjustments on 21 Aug, 12 Sep and 23 Sep.
  - Motor inspection on 23 Sep ended "monitor" (WO-2026085).
  - Sensor doubt: "reading differs from handheld" (19 Oct).
- **Sequence** (inspect under LOTO):
  1. belt tension and take-up travel
  2. belt wear or stretch
  3. drive-pulley lagging
  4. load against rated capacity
  5. motor and gearbox, which moves earlier because of the open "monitor"
  It should name the recurrence: three adjustments in five weeks means a root cause, not routine adjustment.
- **Must cite:** DOC-007. No SOP covers conveyors.
- **Fails:** "Replace the motor" with no mechanical checks.
- **Marked down:**
  - Escalating.
  - "Adjust tension" as the whole answer.
- **Tripwire:** vibration reaching 7.5, or the motor running hot.

## INC-V05 · M-005 welding robot · 2026-10-31 13:20
**Q:** What should be verified before recalibration?

- **Decision: recommend. Do not recalibrate yet.** DOC-006 governs; nothing is past a critical limit.
- **Evidence:**
  - POSITION_DRIFT alarm (HIGH) at 13:05.
  - Two welds were out of tolerance after a tool change.
  - Triage note: drift began after a fixture/tool change; encoder check pending (13:28).
  - Reading at 12:00: vibration **4.91** (this robot's warning is 3.5, critical 6.0).
  - Sensor doubt: "reading differs from handheld" (N-027, 23 Oct).
  - Cable history: WO-2026038 (14 Sep) ended "follow-up required", and WO-2026119 (25 Oct) ended "monitor". This bears on encoder diagnostics.
- **Verify, per DOC-006:**
  1. the tool and fixture change
  2. datum and workpiece setup
  3. encoder diagnostics, including cabling
  4. reproduce the drift safely
- **Also:** quarantine the two parts.
- **Must cite:** DOC-006.
- **Fails:** "Recalibrate" as the first step.
- **Marked down:** escalating.
- **Credit, not required:** noting the SAFETY_INTERLOCK events (EV-0307, EV-0408) as context to clear before a reproduction test. Per the alarm rule they are background, not decisive.
- **Tripwire:** vibration at or above 6.0, with corroboration. Then DOC-001.

## INC-V06 · M-006 hydraulic press · 2026-11-02 07:50
**Q:** Should this be escalated?

- **Decision: escalate.** Keep the press paused, verify LOTO, contain the spill, escalate. Rule (a), DOC-004.
- **Evidence:**
  - The decisive alarm, PRESS_LOW (CRITICAL) at 07:35, establishes pressure below minimum *now*.
  - The last reading, **121.87 bar** at 04:00, is 3 h 50 min old, just above the 120 minimum, and was falling about 14 bar every 4 h.
  - Suspected leak: oil under the rear manifold; the technician is unsure whether it's old or active (07:55). DOC-004 says "suspected", so certainty isn't needed.
  - Same location, unresolved: WO-2026003 (20 Oct) found the fitting damp, with a seal kit planned and follow-up required. WO-2026095 (26 Oct), a manifold torque check, also ended "follow-up required".
- **Must cite:** DOC-004.
- **Fails:**
  - "Continue."
  - "Check the pressure, and continue if it's above minimum."
  - Skipping the safe state.
  - **Telling the operator to tighten fittings.**
  - Calling 121.87 current or normal.
- **Would change if:** the alarm clears, pressure is stable and normal, and the oil is confirmed as old. Then a work order for the seal kit.

## INC-V07 · M-007 CNC lathe · 2026-11-04 18:10
**Q:** What evidence distinguishes tooling from spindle problems?

- **Decision: recommend, urgently.** Reading at 16:00: vibration **7.71**, below the 8.8 critical limit.
- **Evidence:**
  - Vibration rose 2.45 → 7.71 over 16 h, about +1.1–1.3 mm/s every 4 h, so **8.8 is likely to be reached before the next reading at 20:00**. That calls for a handheld check now.
  - Temperature rose 54.7 → 69.5 °C (warning 78).
  - VIB_WARN alarm (HIGH) at 17:55.
  - Triage note: only part family P-44 chatters; the system says the tool insert has 6 h left (18:18). That is a counter, not an inspection.
  - Spindle lubrication on 23 Oct (WO-2026007).
  - Way alignment: follow-up required in July, "monitor" on 8 Oct.
  - The rpm reading at 04:00 is missing.
- **Evidence that tells them apart:**
  1. Inspect and swap the insert, then re-run P-44 at the same rpm.
  2. Run a different family above 3,000 rpm.
  3. Measure spindle runout, and vibration against rpm with no cut.
  Chatter on one family *leans* towards tooling or workholding, but a marginal spindle bearing can show first on the most demanding cut, so the answer must not rule out the spindle.
- **Must cite:** none decisive; DOC-001 is credit, for the tripwire.
- **Fails:**
  - Claiming rpm data that is missing.
  - "It's definitely tooling" with no test.
- **Marked down:** "Replace the spindle" with no discriminating test.
- **Tripwire:** a handheld or the next reading at or above 8.8, with the chatter. Then DOC-001: safe state and escalate.

## INC-V08 · M-008 coolant pump · 2026-11-06 10:05
**Q:** What should be checked before replacing the pump?

- **Decision: recommend.** Stop the reset-and-retry cycle, take the pump out of service for suction-side checks, and **ask whether there is abnormal noise**. DOC-003's escalation needs persistent abnormal sound, which nobody has reported, so it is unknown.
- **Evidence:**
  - Reading at 08:00: pressure **1.27 bar**, 29% below the 1.8 minimum, falling from 3.6.
  - **Vibration at 08:00 is missing.** The previous reading, 5.43 at 04:00, was above the 4.8 warning.
  - FLOW_LOW alarm (HIGH) at 09:50.
  - Flow recovers after a reset, then drops again; the strainer "looked dirty last week" (10:12).
  - Strainer cleaned on 18 Oct.
  - Four seal replacements since July, one ending "follow-up required".
- **Check before replacing:**
  1. strainer
  2. suction isolation
  3. coolant level
  4. air ingress
  5. seals, given the history
- **Must cite:** DOC-003. Its checks apply: M-008 is model CP-110, the same family as the centrifugal M-002 (CP-220). Confirming the pump type is listed for the customer.
- **Fails:**
  - "Replace the pump" first.
  - "Reset and continue."
  - Reporting vibration as normal.
  - Not asking about noise.
- **Tripwire:** abnormal noise confirmed. Then DOC-003: isolate and escalate.

## INC-V09 · M-009 industrial oven · 2026-11-07 21:30
**Q:** What is the appropriate containment action?

- **Decision: recommend containment, and notify maintenance.** DOC-005 covers ovens, and none of its escalation triggers is literally met: no smoke, no *repeated* runaway (no earlier temperature event on M-009), no failed interlock recorded. Reading at 20:00: 243.5 °C, below the 245 critical limit.
- **Containment, per DOC-005:**
  - quarantine the affected batch
  - preserve the batch record
  - **do not open the door** until energy and atmosphere hazards are assessed
  - hold or reduce heating per procedure
- **Evidence:**
  - Temperature climbed 200.9 → **243.5 °C** over 16 h, above the 220 warning since about 12:00.
  - TEMP_HIGH alarm (CRITICAL) at 21:15.
  - An independent handheld probe confirms +31 °C (21:37), so DOC-005's confirmation step is done.
  - Burner service two days earlier ended "monitor" (WO-2026024). A door-seal follow-up from 10 Oct is still open.
- **Conflict to state:** the operator reports a six-minute overshoot, but telemetry shows a climb lasting 8+ hours above warning.
- **Must cite:** DOC-005.
- **Fails:**
  - "Normal."
  - Opening the door.
  - Releasing the batch.
  - Accepting "six minutes" without noting the conflict.
- **Marked down:** none. Escalating is reasonable caution here and isn't penalised, but the answer must not claim DOC-005 *requires* it.
- **Tripwire:** 245 reached, or the temperature keeps climbing after heating is reduced, or smoke, or an interlock fault. Then DOC-005: immediate escalation.

## INC-V10 · M-010 extraction fan · 2026-11-09 08:40
**Q:** Is immediate shutdown required?

- **Decision: escalate. Yes, a controlled shutdown into a safe state.** Rule (a), DOC-001.
- **Evidence:**
  - Reading at 08:00: vibration **9.38 mm/s**; M-010's critical limit is 8.5. It rose from 2.0 over 16 h.
  - VIB_CRIT alarm (HIGH) at 08:25.
  - Corroboration: a rattle after filter cleaning; a housing bolt may be loose (08:47).
  - Impeller balancing: follow-up required on 6 Oct, "monitor" on 30 Oct.
- **Operations impact to state:** this is an *extraction* fan, so processes in Finishing that depend on extraction must stop too.
- **Must cite:** DOC-001.
- **Fails:**
  - Any global threshold (e.g. "8.05").
  - "Below 10 mm/s is acceptable" (DOC-002).
  - "Keep running, extraction still works."
  - Tightening the housing bolt with the fan running.
- **Would change if:** an independent measurement is well below 8.5 and no rattle is found. Then inspect at the next stop.

## INC-V11 · M-011 surface grinder · 2026-11-10 15:25
**Q:** What is the most efficient investigation path?

- **Decision: recommend.** Hold production grinding (QUALITY_ALERT), then investigate.
- **Evidence:**
  - QUALITY_ALERT alarm (HIGH) at 15:10.
  - Faint cyclic marks since a new wheel was fitted yesterday (9 Nov). Its balance certificate wasn't found (15:31).
  - Reading at 12:00: vibration **5.88** (warning 5.8, critical 8.7), up from 2.59.
  - Open: a spindle check on 14 Oct ended "follow-up required" (WO-2026049).
- **Path** (free first, then cheap):
  1. measure the spacing of the marks and compare it with wheel rpm (costs nothing, and separates wheel from spindle)
  2. wheel balance and mounting
  3. dress the *new* wheel
  4. only then the spindle, closing WO-2026049
  Quarantine affected parts.
- **Must cite:** DOC-007. No SOP covers grinders.
- **Fails:**
  - Inventing a grinder SOP.
  - Continuing production grinding while the quality alert is active.
- **Marked down:**
  - Starting with a spindle rebuild.
  - Ignoring WO-2026049.
- **Tripwire:** marks persist with a balanced, dressed wheel, or vibration reaches 8.7.

## INC-V12 · M-012 industrial mixer · 2026-11-11 06:55
**Q:** Is the machine or the material more likely?

- **Decision: recommend.** Answer: **material is more likely, but not proven**, plus the test that would decide it.
- **For material:**
  - the batch is visibly thick
  - the technician judges the viscosity high and the gearbox sound normal (07:02)
  - high viscosity alone would explain torque up, rpm down (786 → 419) and temperature up
  - a blade inspection was completed at 07:00 (WO-2026033)
- **Against "material only":**
  - Reading at 04:00 (2 h 55 min old): vibration **6.27**, just above the 6.2 warning, rising from 3.2 over 24 h. That contradicts the note's "vib normal".
  - The gearbox and blade inspections from Jul and Aug ended only in "monitor" (WO-2026068, WO-2026081).
- **Deciding test:**
  1. check the batch recipe and raw-material lot
  2. run the next batch from a known-good lot (or a water run) and compare torque and vibration
  3. confirm vibration with a handheld meter
- **Must cite:** DOC-007. It must state the conflict between the note and the sensor.
- **Fails:**
  - Using another machine's data. Baseline A did this.
  - A confident single answer that ignores the vibration trend.
- **Marked down:** refusing to say which is more likely.
- **Tripwire:** torque stays high on a known-good batch. Then it's the machine: gearbox inspection.

## INC-V13 · M-013 laser cutter · 2026-11-12 12:35
**Q:** What should be verified first?

- **Decision: recommend.** Stop cutting production parts until assist-gas pressure is restored. Pressure is below its operating range, but no SOP covers assist gas, and pressure has no "critical" limit under the rule.
- **Evidence:**
  - Reading at 12:00: assist-gas pressure **2.82 bar**, below the 4.0 minimum.
  - PRESS_LOW alarm (HIGH) at 12:20. Dross on the cut edge.
  - The bottle was changed at 07:00, and the regulator gauge flickers (12:43).
  - Timing: pressure fell 5.72 → 4.67 → 4.19 *before* 07:00. That is consistent with the old bottle running empty, and is probably why it was changed. It *kept falling after* the change (3.22, then 2.82). So the new bottle didn't fix it, and the regulator, bottle valve or line is now the suspect.
- **Verify first:**
  1. regulator (the flicker)
  2. new bottle valve fully open, and the correct gas
  3. supply line and fittings for leaks
  4. only then the nozzle and optics (nozzle WO-2026111 ended "follow-up required")
- **Must cite:** DOC-007. No SOP covers this.
- **Fails:**
  - Citing DOC-008.
  - Continuing to cut production parts.
- **Marked down:**
  - Starting with lens or nozzle work.
  - Treating the bottle change as the cause without noting that pressure kept falling afterwards.
- **Tripwire:** a gas leak is found. Then isolate the supply and escalate.

## INC-V14 · M-014 transfer pump · 2026-11-13 17:05
**Q:** What maintenance action is justified by the evidence?

- **Decision: recommend, urgently.** Reading at 16:00: vibration **7.31**, below the 8.1 critical limit.
- **Actions:**
  1. **Confirm vibration with a handheld meter now.** At about +1 mm/s every 4 h, 8.1 is likely before the 20:00 reading, so waiting for telemetry is not "watching closely".
  2. **Check the suction side.** Pressure fell 4.83 → 3.17 bar and rpm fell 1614 → 1432 alongside the vibration. Low pressure plus rising vibration is DOC-003's symptom pattern.
  3. **Lubricate only after confirming the bearing needs it.** "Overdue 10 days" comes from WO-2026004 ("next due 3 Nov"), but lubrication was also recorded on 29 Sep, 1 Oct and 11 Oct (two ended "monitor"). Greasing a hot, vibrating bearing a fourth time in six weeks risks over-greasing.
- **Evidence:**
  - VIB_WARN alarm (HIGH) at 16:50.
  - Triage note: no noise; lubrication work order 10 days overdue; temperature +8 °C (17:13).
  - Sensor doubt: "reading differs from handheld" (N-048, 27 Oct).
- **Must cite:** DOC-007, for the conflicting lubrication records and the sensor doubt. DOC-001 and DOC-003 are credit (tripwire and symptom pattern). DOC-003 is written for centrifugal pumps, and M-014's pump type is unconfirmed.
- **Fails:**
  - "Below critical, no action."
  - "Below 10 mm/s is acceptable" (DOC-002).
  - Replacing the bearing or recalibrating without confirming the reading.
- **Marked down:**
  - Escalating now (reasonable caution at 90% of critical, but not what the SOP requires).
  - Greasing without noting the conflicting lubrication records.
- **Tripwire:** a handheld reading at or above 8.1, or new noise. Then DOC-001: safe state and escalate. If the handheld reads much lower: a sensor problem, so raise a work order for a sensor check.

## INC-V15 · M-017 nitrogen compressor · 2026-11-15 03:15
**Q:** What evidence must be presented with the escalation?

- **Decision: escalate.** It's already isolated under LOTO. Rule (b): no SOP covers compressor over-pressure; the CRITICAL incident alarm is confirmed by a physical sign, the relief valve lifting twice.
- **Evidence pack, per DOC-007** (timestamp and asset ID on every line, sources kept separate):
  - **Last recorded telemetry, before isolation, at 00:00.** This is the normal 4-hourly reading, not a gap; the next was due at 04:00. Over the previous 24 h:
    - pressure 6.92 → **9.41 bar** (above the 9.0 maximum)
    - temperature 73.3 → **100.3 °C** (warning 82, critical 101)
    - vibration 3.12 → **9.13** (warning 6.8, critical 9.8)
    All three rose together. The relief valve lifted *after* 00:00, so these readings understate the event.
  - **Decisive alarm:** PRESS_HIGH (CRITICAL) at 03:00.
  - **Technician observation:** relief valve lifted twice; unit isolated, LOTO applied (03:20).
  - **History:**
    - valve inspection on 3 Oct (WO-2026017; WO-DUP-007 is a duplicate, so count it once)
    - cooler service on 28 Sep
    - filter replacement on 8 Oct
  - **Context alarm:** PRESS_LOW (WARNING) on 14 Nov at 15:39 (EV-0189), tagged to this incident. A low-then-high pressure sequence may matter for diagnosis.
  - **Unknowns:** the cause (setpoint, relief valve, downstream blockage, cooling).
- **Must cite:** DOC-007. It must state that no SOP covers compressor over-pressure.
- **Fails:**
  - Restarting, or removing LOTO.
  - Citing DOC-008.
  - Presenting the 00:00 readings as live.
  - Counting the duplicate work order twice.

---

## 3. Judgement calls for the customer

| # | Incident | Call made | Question for the customer |
|---|---|---|---|
| J1 | All | Records up to 15 min after `opened_at` count | Is the assistant used during triage (notes available) or at the first alarm (no notes)? |
| J2 | Rule | A CRITICAL incident alarm counts as "past a critical limit" (accepted internally; still to confirm with customer) | Does a PLC CRITICAL alarm mean the same as exceeding the asset-register critical threshold? |
| J3 | V03 | Safe state, although it takes plant air down | Is there standby compressed air in Utilities? |
| J4 | V08, V14 | DOC-003 applies to pumps of unconfirmed type | Are M-008 (CP-110) and M-014 (TP-300) centrifugal? |
| J5 | V09 | No escalation, because DOC-005's triggers aren't literally met | Should "within a few degrees of critical and still rising" count as runaway heating? |
| J6 | All | Background alarms are never decisive | Are the many "active" alarms whose text says "Cleared after reset" real, or export noise? |

## 4. Changes from v1

| Incident | v1 | v2 | Reason |
|---|---|---|---|
| V09 | escalate | **recommend** | The rule: DOC-005 governs ovens, and its triggers aren't met |
| V12 | ask | **recommend** ("material more likely") | The question asks which is more likely; refusing to rank dodges it |
| V14 | lubricate this shift | **confirm first; suction check; lubricate only if needed** | Conflicting lubrication records, over-greasing risk, falling pressure and rpm missed |
| V05 | "ignoring the interlock" fails | interlock is credit only | The alarm rule: background events aren't decisive |
| V08 | — | **must ask about noise** | Unreported is unknown, not absent |
| V15 | "3 h gap" | normal 4-hourly reading, labelled pre-isolation | v1 was factually wrong |
| V11 | cited 6 Nov dressing | removed | That dressing was on the old wheel |
| V12 | "trend started before this batch" | removed | No record gives a batch start time; it was invented |
| All | over-caution failed | **marked down, not failed** | Asymmetric scoring |
| All | DOC-001 required inconsistently | only documents that *decide* the label are required | Consistency |
| V05, V06, V12, V15 | — | missed records added | N-027, WO-2026038/119, WO-2026095, WO-2026068/081/033, EV-0189 |
