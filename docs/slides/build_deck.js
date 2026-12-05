// Builds docs/slides/forgeiq-investigation.pptx (3 slides: Head of Manufacturing Ops + CIO).
// Requires pptxgenjs (npm) and the pptx skill's apply_theme.js; regenerates the .pptx. PDF exported from Keynote.
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(
  "/Users/abhinavrajput/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin/d4df33da-c347-48df-9187-5a0b1944716b/ec4c97ab-fdfb-4bab-923f-f9d3cc0a88a0/skills/pptx/scripts/apply_theme.js"
);

const OUT = "/Users/abhinavrajput/personal-repos/wipro-fde/forgeiq/docs/slides/forgeiq-investigation.pptx";
const SHOT = "/Users/abhinavrajput/personal-repos/wipro-fde/forgeiq/docs/slides/v06-investigate.png";

const THEME = {
  name: "ForgeIQ Plant Floor",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1A1F26", lt1: "FFFFFF", dk2: "1D2B38", lt2: "EEF2F5",
    accent1: "E8A33D", // safety amber: AI steps, highlights
    accent2: "C2412D", // alert red: escalation, failures
    accent3: "2F8F63", // green: deterministic code
    accent4: "3B5BA9", // blue: people
    accent5: "5C6B7A", // slate: muted text on light
    accent6: "2A3B4C", // card tint on dark
    hlink: "3B5BA9", folHlink: "5C6B7A",
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.title = "ForgeIQ incident investigation";
pres.author = "Abhinav Rajput";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

const W = 13.333, M = 0.6;
const FOOT = "ForgeIQ incident investigation  ·  evaluated on the customer's 15 visible incidents";

function layout(name, dark) {
  pres.defineSlideMaster({
    title: name,
    background: { color: dark ? THEME.colors.dk2 : THEME.colors.lt1 },
    margin: [0.5, 0.6, 0.5, 0.6],
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: M, y: 0.45, w: W - 2 * M, h: 1.15,
          fontFace: THEME.headFontFace, fontSize: 30, bold: true, valign: "top", margin: 0,
          color: dark ? C.background1 : C.text2 }, text: "" } },
      { text: { text: FOOT, options: { x: M, y: 7.0, w: 9, h: 0.3, fontSize: 10, margin: 0,
          color: dark ? C.background2 : C.accent5, isTextBox: true } } },
    ],
    slideNumber: { x: W - M - 0.5, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, align: "right",
      color: dark ? C.background2 : C.accent5 },
  });
}
layout("DARK_TITLE_ONLY", true);
layout("LIGHT_TITLE_ONLY", false);

const box = (o) => Object.assign({ isTextBox: true, margin: 0, valign: "top" }, o);

/* ---------------- Slide 1: problem + business impact ---------------- */
pres.addSection({ title: "Problem" });
const s1 = pres.addSlide({ masterName: "DARK_TITLE_ONLY", sectionTitle: "Problem" });
s1.addText("Today's assistant can't be trusted at the moment it matters: when an alarm comes in",
  { placeholder: "title" });

// Left: what engineers told us
s1.addText("What your engineers told us", box({ x: M, y: 1.85, w: 5.1, h: 0.4, fontSize: 18, bold: true,
  color: C.accent1, objectName: "quotes-header" }));
const quotes = [
  "“I'm not sure why I should trust it.”",
  "“I need help deciding what to look at next.”",
  "“Sometimes it really shouldn't make a recommendation.”",
  "“We can't show it reduces investigation time.”",
];
quotes.forEach((q, i) => {
  s1.addText(q, box({ x: M, y: 2.4 + i * 0.85, w: 5.1, h: 0.75, fontSize: 17, italic: true,
    color: C.background1, objectName: `quote-${i + 1}` }));
});

// Right: three findings as stat cards
const findings = [
  ["0 of 18", "of your machines visible to it as delivered",
    "It reads old demo data. For your oven it reported another machine's readings: “NORMAL” during an overshoot."],
  ["7 of 15", "incidents answered unsafely, with your data loaded",
    "One threshold for every machine, and readings up to 24 days late."],
  ["0 of 7", "escalations raised for a valid reason",
    "Meanwhile it missed a pump that “sounds like gravel” and a fan past its vibration limit."],
];
findings.forEach(([big, label, detail], i) => {
  const y = 1.85 + i * 1.45, x = 6.3, w = W - M - 6.3;
  s1.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 1.3, rectRadius: 0.08,
    fill: { color: C.accent6 }, line: { type: "none" }, objectName: `finding-card-${i + 1}` });
  s1.addText(big, box({ x: x + 0.3, y: y + 0.15, w: 1.9, h: 1.0, fontSize: 36, bold: true,
    fontFace: THEME.headFontFace, color: C.accent2 === undefined ? C.accent1 : C.accent1, valign: "middle",
    objectName: `finding-num-${i + 1}` }));
  s1.addText([
    { text: label, options: { bold: true, fontSize: 16, color: C.background1, breakLine: true } },
    { text: detail, options: { fontSize: 14, color: C.background2 } },
  ], box({ x: x + 2.35, y: y + 0.1, w: w - 2.6, h: 1.1, valign: "middle", paraSpaceAfter: 4,
    objectName: `finding-text-${i + 1}` }));
});

s1.addText([
  { text: "Why it matters: ", options: { bold: true, color: C.accent1 } },
  { text: "missed escalations are safety and downtime risk; false ones waste maintenance time and erode trust. Either way, engineers stop using it.",
    options: { color: C.background1 } },
], box({ x: M, y: 6.25, w: W - 2 * M, h: 0.6, fontSize: 15, objectName: "impact" }));

s1.addNotes(
  "Lead with the oven: a confident NORMAL on the wrong machine's data is the trust problem in one example. " +
  "Then: with their own data loaded, the same logic was unsafe on 7 of 15 incidents. " +
  "This is not a model problem: we held the AI model constant. It is the design around it: one threshold for all machines, " +
  "readings from the wrong moment, and escalation that depends on whether the AI happens to call a tool."
);

/* ---------------- Slide 2: what we changed and why ---------------- */
pres.addSection({ title: "What changed" });
const s2 = pres.addSlide({ masterName: "LIGHT_TITLE_ONLY", sectionTitle: "What changed" });
s2.addText("Your procedures decide, the AI reads and explains, and people own every escalation",
  { placeholder: "title" });

const steps = [
  ["1", "Evidence at the right moment", "At the incident's start, against this machine's own limits", C.accent3, "CODE"],
  ["2", "AI reads the notes", "Every fact must quote its source, checked by code", C.accent1, "AI"],
  ["3", "Your SOPs decide", "Escalate or recommend, showing the rule and the evidence", C.accent3, "CODE"],
  ["4", "AI writes the brief", "Next checks and uncertainties; every number and reference checked", C.accent1, "AI"],
  ["5", "A person owns it", "Every escalation goes to qualified maintenance", C.accent4, "PEOPLE"],
];
const sw = (W - 2 * M - 4 * 0.25) / 5;
steps.forEach(([n, head, detail, col, tag], i) => {
  const x = M + i * (sw + 0.25), y = 1.85;
  s2.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: sw, h: 2.3, rectRadius: 0.08,
    fill: { color: C.background2 }, line: { type: "none" }, objectName: `step-card-${n}` });
  s2.addShape(pres.shapes.OVAL, { x: x + 0.2, y: y + 0.2, w: 0.5, h: 0.5, fill: { color: col },
    line: { type: "none" }, objectName: `step-dot-${n}` });
  s2.addText(n, box({ x: x + 0.2, y: y + 0.2, w: 0.5, h: 0.5, fontSize: 18, bold: true, align: "center",
    valign: "middle", color: C.background1, objectName: `step-num-${n}` }));
  s2.addText(tag, box({ x: x + 0.82, y: y + 0.3, w: sw - 1.0, h: 0.3, fontSize: 11, bold: true,
    color: col, charSpacing: 1, objectName: `step-tag-${n}` }));
  s2.addText([
    { text: head, options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } },
    { text: detail, options: { fontSize: 13, color: C.accent5 } },
  ], box({ x: x + 0.2, y: y + 0.85, w: sw - 0.4, h: 1.35, paraSpaceAfter: 4, objectName: `step-text-${n}` }));
});

// Bottom left: controls for the CIO
s2.addText("Controls", box({ x: M, y: 4.5, w: 5.6, h: 0.4, fontSize: 18, bold: true, color: C.text2,
  objectName: "controls-header" }));
s2.addText([
  { text: "Every AI claim is checked by code: quotes, citations, numbers, and no contradiction of the decision.",
    options: { bullet: true, breakLine: true } },
  { text: "If the AI fails, the system escalates. It never says “normal”.", options: { bullet: true, breakLine: true } },
  { text: "One policy decision for you: incident text goes to a hosted AI API. It can move on-site by configuration.",
    options: { bullet: true } },
], box({ x: M, y: 4.95, w: 5.6, h: 1.8, fontSize: 14, color: C.text1, paraSpaceAfter: 6, objectName: "controls" }));

// Bottom right: what the engineer sees
const iw = 6.0, ih = iw * 192 / 670, ix = W - M - iw;
s2.addImage({ path: SHOT, x: ix, y: 4.55, w: iw, h: ih, objectName: "screenshot-v06",
  altText: "Investigate page for INC-V06: red ESCALATE banner; DOC-004 fired on a suspected hydraulic leak and a CRITICAL low-pressure alarm." });
s2.addText("What the engineer sees: INC-V06, a leaking press. The brief adds “do not tighten pressurised fittings”, from the SOP, and flags “old spill or active leak?”",
  box({ x: ix, y: 4.55 + ih + 0.12, w: iw, h: 0.55, fontSize: 11, color: C.accent5, objectName: "screenshot-caption" }));

s2.addNotes(
  "For operations: the decision now follows your own SOPs and says which rule fired and why. " +
  "For the CIO: the AI is used only where language matters, reading notes and writing the brief, and code checks everything it says. " +
  "If the AI is down, the system escalates rather than guessing. " +
  "The one policy decision: incident text goes to a hosted AI API; it can run on-site with a configuration change."
);

/* ---------------- Slide 3: results, risks, next steps ---------------- */
pres.addSection({ title: "Results" });
const s3 = pres.addSlide({ masterName: "DARK_TITLE_ONLY", sectionTitle: "Results" });
s3.addText("On your 15 incidents: safe every time, the right call every time, in about 4 seconds",
  { placeholder: "title" });

const stats = [
  ["15 / 15", "safe", "today's logic: 8 / 15"],
  ["15 / 15", "right escalate / recommend call", "today's logic: 11 / 15"],
  ["0 / 15", "use a wrong limit", "today's logic: 10 / 15"],
  ["0.85", "investigation quality score", "today's logic: 0.37"],
];
const cw = 3.0, ch = 1.85;
stats.forEach(([big, label, before], i) => {
  const x = M + (i % 2) * (cw + 0.3), y = 1.85 + Math.floor(i / 2) * (ch + 0.3);
  s3.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: cw, h: ch, rectRadius: 0.08,
    fill: { color: C.accent6 }, line: { type: "none" }, objectName: `stat-card-${i + 1}` });
  s3.addText(big, box({ x: x + 0.25, y: y + 0.15, w: cw - 0.5, h: 0.8, fontSize: 40, bold: true,
    fontFace: THEME.headFontFace, color: C.accent1, valign: "middle", objectName: `stat-num-${i + 1}` }));
  s3.addText([
    { text: label, options: { bold: true, fontSize: 15, color: C.background1, breakLine: true } },
    { text: before, options: { fontSize: 13, color: C.background2 } },
  ], box({ x: x + 0.25, y: y + 0.98, w: cw - 0.5, h: 0.8, objectName: `stat-text-${i + 1}` }));
});
s3.addText("Same data, same AI model, same independent grader. The grader agrees with human review about 5 times in 6; this gap is far larger than that.",
  box({ x: M, y: 6.25, w: 2 * cw + 0.3, h: 0.6, fontSize: 11, color: C.background2, objectName: "method-note" }));

const rx = M + 2 * cw + 0.3 + 0.6, rw = W - M - rx;
s3.addText("Honest limits", box({ x: rx, y: 1.85, w: rw, h: 0.4, fontSize: 18, bold: true, color: C.accent1,
  objectName: "limits-header" }));
s3.addText([
  { text: "15 incidents, and the rules were designed with them in view. Your hidden scenarios are the real test.", options: { bullet: true, breakLine: true } },
  { text: "Investigation time saved on the floor is not yet measured.", options: { bullet: true } },
], box({ x: rx, y: 2.3, w: rw, h: 1.3, fontSize: 14, color: C.background1, paraSpaceAfter: 6, objectName: "limits" }));

s3.addText("What we need from you", box({ x: rx, y: 3.85, w: rw, h: 0.4, fontSize: 18, bold: true, color: C.accent1,
  objectName: "asks-header" }));
s3.addText([
  { text: "Confirm 4 assumptions with your maintenance lead (which SOP covers which machine; what a CRITICAL alarm means).", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Decide where the AI runs: hosted API, or on-site.", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Approve a 2–4 week field trial on one line, measuring time-to-decision and escalation outcomes.", options: { bullet: { type: "number" } } },
], box({ x: rx, y: 4.3, w: rw, h: 2.4, fontSize: 14, color: C.background1, paraSpaceAfter: 6, objectName: "asks" }));

s3.addNotes(
  "Same 15 incidents, same data, same AI model, same grader, so the difference is the design. " +
  "The decisions were identical across four full runs; only the wording of the brief varies (score 0.75 to 0.85). " +
  "Be explicit about the limits: 15 incidents, rules designed with them in view. " +
  "Close by asking for the field trial: it is the only way to answer 'demonstrate it reduces investigation time' with evidence."
);

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
