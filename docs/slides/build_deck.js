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
s1.addText("The current assistant can't be trusted when an alarm comes in",
  { placeholder: "title" });

// Four rows: each engineer quote next to the finding that answers it.
s1.addText("What your engineers said", box({ x: M, y: 1.6, w: 4.6, h: 0.4, fontSize: 16, bold: true,
  color: C.accent1, objectName: "quotes-header" }));
s1.addText("What we found when we tested it", box({ x: 5.6, y: 1.6, w: W - M - 5.6, h: 0.4, fontSize: 16, bold: true,
  color: C.accent1, objectName: "findings-header" }));
const rows = [
  ["\u201CI'm not sure why I should trust it.\u201D",
    "0 of 18", "of your machines it can see",
    "It uses old demo data. For your oven, it showed another machine's data and said \u201CNORMAL\u201D."],
  ["\u201CI need help deciding what to look at next.\u201D",
    "15 of 15", "answers used readings from the wrong time",
    "Even with your data loaded, it read data from after the alarm, up to 24 days later."],
  ["\u201CSometimes it really shouldn't make a recommendation.\u201D",
    "0 of 7", "warnings it raised were for a real reason",
    "It missed 2 incidents that needed one. 7 of 15 answers were unsafe."],
  ["\u201CWe can't show it reduces investigation time.\u201D",
    "2", "test questions were all it had",
    "There was no way to check if answers were right, or if they saved time."],
];
rows.forEach(([quote, big, label, detail], i) => {
  const y = 2.1 + i * 1.02, h = 0.9, cx = 5.6, cw = W - M - cx;
  s1.addText(quote, box({ x: M, y, w: 4.6, h, fontSize: 16, italic: true, valign: "middle",
    color: C.background1, objectName: `quote-${i + 1}` }));
  s1.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: cx, y, w: cw, h, rectRadius: 0.08,
    fill: { color: C.accent6 }, line: { type: "none" }, objectName: `finding-card-${i + 1}` });
  s1.addText(big, box({ x: cx + 0.25, y, w: 1.55, h, fontSize: 28, bold: true, valign: "middle",
    fontFace: THEME.headFontFace, color: C.accent1, objectName: `finding-num-${i + 1}` }));
  s1.addText([
    { text: label, options: { bold: true, fontSize: 14, color: C.background1, breakLine: true } },
    { text: detail, options: { fontSize: 12, color: C.background2 } },
  ], box({ x: cx + 1.9, y, w: cw - 2.1, h, valign: "middle", paraSpaceAfter: 2,
    objectName: `finding-text-${i + 1}` }));
});

s1.addText([
  { text: "Why it matters: ", options: { bold: true, color: C.accent1 } },
  { text: "Missed warnings put people and machines at risk. False warnings waste your team's time. Either way, engineers stop using it.",
    options: { color: C.background1 } },
], box({ x: M, y: 6.3, w: W - 2 * M, h: 0.5, fontSize: 15, objectName: "impact" }));

s1.addNotes(
  "Start with the oven. The tool said NORMAL using another machine's data. That is the trust problem in one example. " +
  "Then: even with your own data loaded, it gave an unsafe answer on 7 of 15 incidents. " +
  "The AI model is not the problem. We used the same model in the new system. " +
  "The problem is how the tool was built: one limit for every machine, old readings, and warnings that depend on luck."
);

/* ---------------- Slide 2: what we changed and why ---------------- */
pres.addSection({ title: "What changed" });
const s2 = pres.addSlide({ masterName: "LIGHT_TITLE_ONLY", sectionTitle: "What changed" });
s2.addText("Your rules make the decision. AI only reads and explains.",
  { placeholder: "title" });

const steps = [
  ["1", "Collect the facts", "Readings from the time of the alarm, against this machine's own limits", C.accent3, "RULES"],
  ["2", "AI reads the notes", "Every fact must match the exact words in the note", C.accent1, "AI"],
  ["3", "Your rules decide", "Escalate or not, and which rule said so", C.accent3, "RULES"],
  ["4", "AI writes a summary", "What to check next. Every number is checked.", C.accent1, "AI"],
  ["5", "A person decides", "Every escalation goes to a qualified engineer", C.accent4, "PEOPLE"],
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
s2.addText("Safety checks", box({ x: M, y: 4.5, w: 5.6, h: 0.4, fontSize: 18, bold: true, color: C.text2,
  objectName: "controls-header" }));
s2.addText([
  { text: "The system checks everything the AI writes before showing it.",
    options: { bullet: true, breakLine: true } },
  { text: "If the AI stops working, the system escalates. It never says “all fine”.", options: { bullet: true, breakLine: true } },
  { text: "One choice for you: notes are sent to an outside AI service. We can move it on-site.",
    options: { bullet: true } },
], box({ x: M, y: 4.95, w: 5.6, h: 1.8, fontSize: 14, color: C.text1, paraSpaceAfter: 6, objectName: "controls" }));

// Bottom right: what the engineer sees
const iw = 6.0, ih = iw * 192 / 670, ix = W - M - iw;
s2.addImage({ path: SHOT, x: ix, y: 4.55, w: iw, h: ih, objectName: "screenshot-v06",
  altText: "Investigate page for INC-V06: red ESCALATE banner; DOC-004 fired on a suspected hydraulic leak and a CRITICAL low-pressure alarm." });
s2.addText("What the engineer sees for a leaking press. The summary also says “do not tighten fittings under pressure”, taken from your procedure.",
  box({ x: ix, y: 4.55 + ih + 0.12, w: iw, h: 0.55, fontSize: 11, color: C.accent5, objectName: "screenshot-caption" }));

s2.addNotes(
  "For operations: the decision now follows your own procedures, and it shows which rule was used. " +
  "For IT: the AI only reads notes and writes the summary. The system checks everything it writes. " +
  "If the AI is down, the system escalates instead of guessing. " +
  "One choice for you: notes go to an outside AI service today. We can run it on-site instead."
);

/* ---------------- Slide 3: results, risks, next steps ---------------- */
pres.addSection({ title: "Results" });
const s3 = pres.addSlide({ masterName: "DARK_TITLE_ONLY", sectionTitle: "Results" });
s3.addText("On your 15 incidents, the new system was safe every time",
  { placeholder: "title" });

const stats = [
  ["15 / 15", "safe answers", "today: 8 / 15"],
  ["15 / 15", "right call to escalate or not", "today: 11 / 15"],
  ["0 / 15", "answers using a wrong limit", "today: 10 / 15"],
  ["0.85", "quality score (out of 1)", "today: 0.37"],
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
s3.addText("Both were tested the same way: same data, same AI model, same scoring. Our scoring agrees with a human reviewer about 5 times out of 6. This gap is much bigger than that.",
  box({ x: M, y: 6.25, w: 2 * cw + 0.3, h: 0.6, fontSize: 11, color: C.background2, objectName: "method-note" }));

const rx = M + 2 * cw + 0.3 + 0.6, rw = W - M - rx;
s3.addText("What we don't know yet", box({ x: rx, y: 1.85, w: rw, h: 0.4, fontSize: 18, bold: true, color: C.accent1,
  objectName: "limits-header" }));
s3.addText([
  { text: "We tested 15 incidents, and we wrote the rules while looking at them. New incidents are the real test.", options: { bullet: true, breakLine: true } },
  { text: "We have not yet measured how much time it saves on the floor.", options: { bullet: true } },
], box({ x: rx, y: 2.3, w: rw, h: 1.3, fontSize: 14, color: C.background1, paraSpaceAfter: 6, objectName: "limits" }));

s3.addText("What we need from you", box({ x: rx, y: 3.85, w: rw, h: 0.4, fontSize: 18, bold: true, color: C.accent1,
  objectName: "asks-header" }));
s3.addText([
  { text: "Check 4 assumptions with your maintenance lead, such as which procedure covers which machine.", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Choose where the AI runs: an outside service, or on-site.", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Approve a 2–4 week trial on one production line to measure time saved.", options: { bullet: { type: "number" } } },
], box({ x: rx, y: 4.3, w: rw, h: 2.4, fontSize: 14, color: C.background1, paraSpaceAfter: 6, objectName: "asks" }));

s3.addNotes(
  "Both systems used the same 15 incidents, the same data, the same AI model and the same scoring. So the difference comes from the design. " +
  "We ran it four times. The decisions were the same every time; only the wording of the summary changed (score 0.75 to 0.85). " +
  "Be open about the limits: only 15 incidents, and the rules were written while looking at them. " +
  "End by asking for the trial. It is the only way to prove time saved."
);

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
