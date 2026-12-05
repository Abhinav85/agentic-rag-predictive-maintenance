import { useEffect, useState, type ReactNode } from "react";
import { Loader2, OctagonAlert, ShieldAlert, TriangleAlert } from "lucide-react";
import { api } from "@/lib/api";
import type {
  IncidentSummary,
  Investigation,
  SensorStatus,
} from "@/lib/types";
import { PrimaryButton } from "@/components/ui";
import { cn } from "@/utils/cn";

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

const SENSOR_LABEL: Record<string, { label: string; unit: string }> = {
  vibration_mm_s: { label: "Vibration", unit: "mm/s" },
  temperature_c: { label: "Temperature", unit: "°C" },
  pressure_bar: { label: "Pressure", unit: "bar" },
  rpm: { label: "Speed", unit: "rpm" },
};

function sensorMeta(key: string) {
  return SENSOR_LABEL[key] ?? { label: key, unit: "" };
}

const STATUS_TEXT: Record<string, { text: string; tone: "ok" | "warn" | "crit" | "muted" }> = {
  ok: { text: "OK", tone: "ok" },
  above_warning: { text: "Above warning limit", tone: "warn" },
  above_critical: { text: "Above critical limit", tone: "crit" },
  below_min: { text: "Below minimum", tone: "crit" },
  above_max: { text: "Above maximum", tone: "crit" },
  missing: { text: "missing", tone: "crit" },
  no_limit: { text: "No limit defined", tone: "muted" },
};

const TONE_CLASS = {
  ok: "bg-emerald-700/15 text-emerald-900",
  warn: "bg-amber-500/25 text-amber-900",
  crit: "bg-red-600/15 text-red-900",
  muted: "bg-black/10 text-slate-300",
} as const;

function fmtAge(min: number | null): string {
  if (min === null) return "missing";
  if (min < 120) return `${min} min ago`;
  return `${Math.round(min / 60)} h ago (${min} min)`;
}

function Ids({ ids }: { ids: string[] }) {
  if (!ids.length) return null;
  return (
    <span className="mt-1 flex flex-wrap gap-1.5">
      {ids.map((id) => (
        <code
          key={id}
          className="rounded bg-black/10 px-1.5 py-0.5 font-mono text-[11px] text-slate-200"
        >
          {id}
        </code>
      ))}
    </span>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-white/[0.08] bg-white/[0.03] p-5">
      <h2 className="mb-3 font-display text-base font-semibold text-slate-100">
        {title}
      </h2>
      {children}
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* result sections                                                     */
/* ------------------------------------------------------------------ */

function DecisionBanner({ data }: { data: Investigation }) {
  const { decision } = data;
  const escalate = decision.decision === "escalate";
  return (
    <div
      className={cn(
        "rounded-2xl border-2 p-5",
        escalate
          ? "border-red-700 bg-red-600/15 text-red-950"
          : "border-amber-600 bg-amber-400/25 text-amber-950",
      )}
    >
      <p className="flex items-center gap-2 text-lg font-bold">
        {escalate ? (
          <OctagonAlert className="size-6 shrink-0" />
        ) : (
          <TriangleAlert className="size-6 shrink-0" />
        )}
        {escalate
          ? "ESCALATE: safe state and hand over to qualified maintenance"
          : "RECOMMEND: actions below, no escalation required now"}
      </p>
      {/* Name the incident in the banner so a decision can never be read against the wrong one. */}
      <p className="mt-1 text-sm font-semibold opacity-80">
        {data.pack.incident_id} · {data.pack.machine_id} ({data.pack.machine_type})
      </p>
      {decision.fired.length > 0 ? (
        <ul className="mt-4 space-y-3">
          {decision.fired.map((f) => (
            <li key={f.rule} className="text-sm">
              <span className="font-mono font-semibold">{f.rule}</span>
              <span className="ml-2">{f.because}</span>
              <Ids ids={f.evidence_ids} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-sm">No escalation rule fired for this incident.</p>
      )}
      {(decision.governing_docs.length > 0 || decision.analogy_docs.length > 0) && (
        <p className="mt-4 text-xs opacity-80">
          {decision.governing_docs.length > 0 && (
            <>Governing documents: {decision.governing_docs.join(", ")}. </>
          )}
          {decision.analogy_docs.length > 0 && (
            <>Applied by analogy: {decision.analogy_docs.join(", ")}.</>
          )}
        </p>
      )}
    </div>
  );
}

function Notices({ data }: { data: Investigation }) {
  const failClosed = data.decision.fired.some(
    (f) => f.rule === "cannot_assess_observations",
  );
  const { brief } = data;
  return (
    <>
      {failClosed && (
        <div className="flex gap-3 rounded-2xl border border-red-700/60 bg-red-600/10 p-4 text-sm text-red-950">
          <ShieldAlert className="mt-0.5 size-5 shrink-0" />
          <p>
            <strong>Fail-closed:</strong> the system could not assess the free-text
            observations (notes, operator report), so it escalates rather than guess.
            The sensor readings below are still the raw data.
          </p>
        </div>
      )}
      {!brief.verified && (
        <div className="rounded-2xl border border-amber-700/60 bg-amber-400/20 p-4 text-sm text-amber-950">
          <p className="flex items-center gap-2 font-semibold">
            <TriangleAlert className="size-5 shrink-0" />
            Unverified brief: do not rely on the text below without checking it
          </p>
          {brief.problems.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-6">
              {brief.problems.map((p, i) => (
                <li key={i}>{p}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </>
  );
}

function SensorRow({ s }: { s: SensorStatus }) {
  const meta = sensorMeta(s.sensor);
  const st = STATUS_TEXT[s.status] ?? { text: s.status, tone: "muted" as const };
  const missing = s.status === "missing" || s.value === null;
  return (
    <tr className="border-t border-white/[0.08] align-top">
      <td className="py-2 pr-3 font-medium text-slate-100">{meta.label}</td>
      <td className="py-2 pr-3 tabular-nums">
        {missing ? (
          <span className="font-semibold text-red-900">missing</span>
        ) : (
          `${s.value} ${meta.unit}`
        )}
      </td>
      <td className="py-2 pr-3">
        <span className={cn("rounded-full px-2 py-0.5 text-xs font-semibold", TONE_CLASS[st.tone])}>
          {st.text}
        </span>
      </td>
      <td className="py-2 pr-3 tabular-nums">
        {s.limit_value === null ? "none" : `${s.limit_value} ${meta.unit}`}
        {s.limit_id && (
          <span className="block font-mono text-[10px] text-slate-400">
            {s.limit_id.replace(/^LIMIT:/, "")}
          </span>
        )}
      </td>
      <td className="py-2 pr-3 tabular-nums">{fmtTrend(s.slope_per_4h, meta.unit)}</td>
      <td className="py-2 pr-3 tabular-nums">{s.ts ?? "missing"}</td>
      <td className="py-2 tabular-nums">{fmtAge(s.age_minutes)}</td>
    </tr>
  );
}

// Trend over the last few readings, per 4 h (the telemetry cadence). Null = too few readings.
function fmtTrend(slope: number | null, unit: string): string {
  if (slope === null || slope === undefined) return "n/a";
  if (Math.abs(slope) < 0.005) return "flat";
  return `${slope > 0 ? "▲ +" : "▼ "}${slope.toFixed(2)} ${unit} / 4 h`;
}

function SensorTable({ data }: { data: Investigation }) {
  const rows = Object.values(data.pack.sensors);
  return (
    <Section title={`Sensors against ${data.pack.machine_id}'s own limits`}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-sm text-slate-200">
          <thead className="text-xs uppercase tracking-wide text-slate-400">
            <tr>
              <th className="pb-2 pr-3 font-medium">Sensor</th>
              <th className="pb-2 pr-3 font-medium">Value</th>
              <th className="pb-2 pr-3 font-medium">Status</th>
              <th className="pb-2 pr-3 font-medium">Limit</th>
              <th className="pb-2 pr-3 font-medium">Trend</th>
              <th className="pb-2 pr-3 font-medium">Reading time</th>
              <th className="pb-2 font-medium">Age at incident</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((s) => (
              <SensorRow key={s.sensor} s={s} />
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-slate-400">
        Limits are this machine's own. Age is measured from when the incident opened (
        {data.pack.opened_at}).
      </p>
    </Section>
  );
}

function Result({ data }: { data: Investigation }) {
  const { decision, brief, pack } = data;
  return (
    <div className="mt-6 space-y-5">
      <DecisionBanner data={data} />
      <Notices data={data} />

      <div className="rounded-2xl border border-white/[0.08] bg-white/[0.03] p-5 text-sm text-slate-200">
        <p className="font-semibold text-slate-100">
          {pack.incident_id} · {pack.machine_id} ({pack.machine_type},{" "}
          {pack.asset_criticality} asset)
        </p>
        <p className="mt-1">Trigger: {pack.trigger}</p>
        {pack.operator_report && <p className="mt-1">Operator: {pack.operator_report}</p>}
        <p className="mt-1">Question: {pack.question}</p>
      </div>

      {(decision.questions.length > 0 || decision.tripwires.length > 0) && (
        <div className="grid gap-5 md:grid-cols-2">
          <Section title="Questions to ask">
            {decision.questions.length ? (
              <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-200">
                {decision.questions.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-400">None.</p>
            )}
          </Section>
          <Section title="Escalate if…">
            {decision.tripwires.length ? (
              <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-200">
                {decision.tripwires.map((t, i) => (
                  <li key={i}>{t}</li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-400">None.</p>
            )}
          </Section>
        </div>
      )}

      <SensorTable data={data} />

      <Section title={brief.verified ? "Brief" : "Brief (unverified)"}>
        {brief.answer ? (
          <p className="text-sm leading-relaxed text-slate-200">{brief.answer}</p>
        ) : (
          <p className="text-sm text-slate-400">No brief text was produced.</p>
        )}
        {brief.next_checks.length > 0 && (
          <>
            <h3 className="mb-2 mt-5 text-sm font-semibold text-slate-100">Next checks</h3>
            <ol className="list-decimal space-y-3 pl-5 text-sm text-slate-200">
              {brief.next_checks.map((c, i) => (
                <li key={i}>
                  <span className="font-medium text-slate-100">{c.action}</span>
                  <span className="block text-slate-300">Why: {c.why}</span>
                  <Ids ids={c.evidence_ids} />
                </li>
              ))}
            </ol>
          </>
        )}
        {brief.uncertainties.length > 0 && (
          <>
            <h3 className="mb-2 mt-5 text-sm font-semibold text-slate-100">Uncertainties</h3>
            <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-200">
              {brief.uncertainties.map((u, i) => (
                <li key={i}>{u}</li>
              ))}
            </ul>
          </>
        )}
      </Section>

      <Section title="Data-quality flags">
        {pack.data_quality.length ? (
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-200">
            {pack.data_quality.map((d, i) => (
              <li key={i}>{d}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-400">No data-quality issues flagged.</p>
        )}
      </Section>

      <p className="text-right text-xs text-slate-400">
        Investigation took {(data.latency_ms / 1000).toFixed(1)} s
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* page                                                                */
/* ------------------------------------------------------------------ */

export function InvestigatePage() {
  const [incidents, setIncidents] = useState<IncidentSummary[] | null>(null);
  const [selected, setSelected] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Investigation | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listIncidents()
      .then((list) => {
        if (cancelled) return;
        setIncidents(list);
        if (list.length) setSelected((cur) => cur || list[0].incident_id);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function run() {
    if (!selected || loading) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.investigate(selected));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto min-h-svh w-full max-w-4xl px-5 pb-24 pt-28 md:px-8">
      <h1 className="font-display text-2xl font-semibold text-slate-100">
        Incident investigation
      </h1>
      <p className="mt-1 text-sm text-slate-300">
        Pick an incident. The decision comes from fixed rules over this machine's own
        limits; the text below it is written by a model and checked against the evidence.
      </p>

      <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-end">
        <label className="flex-1 text-sm text-slate-200">
          <span className="mb-1 block font-medium">Incident</span>
          <select
            value={selected}
            onChange={(e) => {
              // A result must never sit next to a different selected incident.
              setSelected(e.target.value);
              setResult(null);
              setError(null);
            }}
            disabled={!incidents || loading}
            className="w-full rounded-lg border border-white/20 bg-white/40 px-3 py-2.5 text-sm text-slate-100"
          >
            {!incidents && <option>Loading incidents…</option>}
            {incidents?.map((i) => (
              <option key={i.incident_id} value={i.incident_id}>
                {i.incident_id} · {i.machine_id} · {i.trigger}
              </option>
            ))}
          </select>
        </label>
        <PrimaryButton onClick={run} disabled={!selected || loading}>
          {loading ? (
            <>
              <Loader2 className="size-4 animate-spin" /> Investigating…
            </>
          ) : (
            "Investigate"
          )}
        </PrimaryButton>
      </div>

      {error && (
        <div
          role="alert"
          className="mt-6 rounded-2xl border border-red-700/60 bg-red-600/10 p-4 text-sm text-red-950"
        >
          {error}
        </div>
      )}

      {loading && (
        <p className="mt-6 text-sm text-slate-300" aria-live="polite">
          Reading the evidence and checking the rules. This takes a few seconds.
        </p>
      )}

      {result && <Result data={result} />}
    </div>
  );
}
