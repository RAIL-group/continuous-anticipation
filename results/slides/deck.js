// Builds results/slides/iaap_progress.pptx in the style of the RAIL group "IROS to-do" deck:
// Play titles, Arial body, white content slides, the RAIL render on the title slide.
const pptxgen = require("pptxgenjs");
const path = require("path");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const REPO = "/Users/ridwan/work/cont-ap";
const OUT = path.join(REPO, "results/slides/iaap_progress.pptx");
const FIG = (f) => path.join(REPO, "results/slides/figures", f);
const ASSET = (f) => path.join(REPO, "results/slides/assets", f);

const THEME = {
  name: "RAIL IAAP",
  headFontFace: "Play",
  bodyFontFace: "Arial",
  colors: {
    dk1: "000000", lt1: "FFFFFF", dk2: "3E3550", lt2: "F3EFF4",
    accent1: "A3326B", accent2: "2E7D4F", accent3: "D4A72C", accent4: "9A9A9A",
    accent5: "3E3550", accent6: "7A5C8E", hlink: "A3326B", folHlink: "7A5C8E",
  },
};

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5, same 16:9 as the reference deck
pres.title = "CTAP/IAAP research updates";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;
const MAG = C.accent1, GREEN = C.accent2, MUTED = "6B6B6B";

// ---------------------------------------------------------------- layouts
pres.defineSlideMaster({
  title: "TITLE",
  background: { path: ASSET("rail_title_bg.png") },
  objects: [
    { image: { x: 0.33, y: 0.25, w: 1.95, h: 1.27, path: ASSET("gmu_logo.png") } },
    { placeholder: { options: { name: "title", type: "title", x: 4.4, y: 1.15, w: 8.4, h: 2.55,
        fontSize: 42, italic: true, color: C.background1, valign: "middle", align: "left" },
        text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 4.4, y: 3.7, w: 8.4, h: 0.5,
        fontSize: 18, color: C.background1, align: "left" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.75, y: 0.4, w: 11.8, h: 0.95,
        fontSize: 38, color: C.text1, valign: "middle", align: "left" }, text: "" } },
  ],
  slideNumber: { x: 12.4, y: 7.0, w: 0.6, h: 0.3, fontSize: 11, color: "8A8A8A", align: "right" },
});
pres.defineSlideMaster({
  title: "DIVIDER",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 2.0, y: 3.0, w: 9.3, h: 1.2,
        fontSize: 32, color: C.text1, valign: "middle", align: "left" }, text: "" } },
  ],
  slideNumber: { x: 12.4, y: 7.0, w: 0.6, h: 0.3, fontSize: 11, color: "8A8A8A", align: "right" },
});

// ---------------------------------------------------------------- helpers
const body = (s, text, o) =>
  s.addText(text, { isTextBox: true, fontSize: 18, color: C.text1, valign: "top", margin: 0, ...o });

const bullets = (s, items, o) =>
  body(s, items.map((t, i) => {
    const runs = Array.isArray(t) ? t : [{ text: t }];
    return runs.map((r, j) => ({
      text: r.text,
      options: { ...(r.options || {}), ...(j === 0 ? { bullet: { indent: 18 } } : {}),
        breakLine: j === runs.length - 1 && i < items.length - 1, paraSpaceAfter: 8 },
    }));
  }).flat(), o);

const b = (text) => ({ text, options: { bold: true } });
const t = (text) => ({ text });
const m = (text) => ({ text, options: { color: MAG, bold: true } });

// a stat callout: big number, small label
const stat = (s, x, y, w, big, label, color) => {
  s.addText(big, { isTextBox: true, x, y, w, h: 0.9, fontSize: 44, bold: true, color: color || MAG,
    fontFace: "Arial", margin: 0, objectName: "stat " + big });
  s.addText(label, { isTextBox: true, x, y: y + 0.9, w, h: 0.75, fontSize: 14, color: MUTED,
    margin: 0, valign: "top" });
};

// a rounded card on light tint
const card = (s, x, y, w, h, head, text, color) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08,
    fill: { color: C.background2 }, line: { color: C.background2 }, objectName: "card " + head });
  s.addText(head, { isTextBox: true, x: x + 0.25, y: y + 0.2, w: w - 0.5, h: 0.45, fontSize: 18,
    bold: true, color: color || C.text1, margin: 0 });
  s.addText(text, { isTextBox: true, x: x + 0.25, y: y + 0.7, w: w - 0.5, h: h - 0.85, fontSize: 15,
    color: C.text1, margin: 0, valign: "top" });
};

const caption = (s, text, o) =>
  s.addText(text, { isTextBox: true, fontSize: 11, color: MUTED, margin: 0, italic: true, ...o });

// ---------------------------------------------------------------- 1. title
let s = pres.addSlide({ masterName: "TITLE" });
s.addText("Continuous-time Anticipatory Planning (CTAP/IAAP): Where the Rewrite Stands",
  { placeholder: "title" });
s.addText("Formulation · how IA-AP works · first results · search time", { placeholder: "body" });
s.addNotes("Progress on the railroad rewrite of IA-AP: what the model is, how IA-AP differs from " +
  "End-AP and Keep-Free, first numbers on the toys and the household morning, and why IA-AP's " +
  "search is slow.");

// ---------------------------------------------------------------- 2. what we have
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("What we have now", { placeholder: "title" });
stat(s, 0.75, 1.65, 2.8, "12", "modules (M0–M12) built on railroad, each citing the spec");
stat(s, 3.85, 1.65, 2.8, "446", "fast tests passing, plus the slow exactness tests");
stat(s, 6.95, 1.65, 2.8, "3", "domains: toy_oven, toy_cups, household morning");
stat(s, 10.05, 1.65, 2.6, "4 + 1", "planners on one objective, plus the hindsight oracle");
bullets(s, [
  [b("One spec, one objective. "), t("docs/formal_model.md defines every quantity; every planner is the same J(p | ŝ) with a different step cost and end term.")],
  [b("Domain-agnostic framework. "), t("Domains are railroad operators + YAML problems; the framework reads only the robot's free predicate.")],
  [b("Exactness is tested. "), t("Heuristic, dominance, lazy Φ and tie-order speed-ups are checked to return the same J as plain search.")],
  [b("New: household morning. "), t("Pancakes (griddle or oven), dishes (hand-wash or dishwasher), Poisson water requests, set-out glasses.")],
], { x: 0.75, y: 3.75, w: 11.8, h: 3.0 });
s.addNotes("Numbers are from the current working tree (not yet committed past 8f33d80).");

// ---------------------------------------------------------------- 3. formulation 1
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("Problem formulation: a morning with interruptions", { placeholder: "title" });
s.addImage({ path: FIG("fig1_morning_timeline.png"), x: 0.6, y: 1.45, w: 12.1, h: 12.1 / 3.489,
  altText: "Timeline 7:00 to 8:00: pancakes due 7:15, dishes due 8:00, four Poisson water requests; " +
    "the griddle plan holds the robot 7:02 to 7:10 and a request at 7:07 waits." });
card(s, 0.75, 5.15, 3.75, 1.75, "Chores",
  "Known goals with deadlines: pancakes by 7:15, dishes by 8:00.", C.text1);
card(s, 4.8, 5.15, 3.75, 1.75, "Requests",
  "Water at the seat or table, Poisson ≈ 3.5/h. Late from the moment they arrive.", MAG);
card(s, 8.85, 5.15, 3.75, 1.75, "One robot, no preemption",
  "Griddle and hand-wash hold it 8 min; the oven and dishwasher run on their own.", GREEN);
s.addNotes("World seed 6. The first request lands mid-griddle and must wait for the hold to end. " +
  "Durations: mix 2, griddle 8, oven 10 heat + 15 bake, hand-wash 8, dishwasher 90 min.");

// ---------------------------------------------------------------- 4. formulation 2
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("Problem formulation: cost and decisions", { placeholder: "title" });
const eqBox = (x, y, w, head, eq, note) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 2.35, rectRadius: 0.08,
    fill: { color: C.background2 }, line: { color: C.background2 } });
  s.addText(head, { isTextBox: true, x: x + 0.25, y: y + 0.2, w: w - 0.5, h: 0.4, fontSize: 16,
    bold: true, color: MAG, margin: 0 });
  s.addText(eq, { isTextBox: true, x: x + 0.25, y: y + 0.7, w: w - 0.5, h: 0.7, fontSize: 19,
    fontFace: "Cambria Math", color: C.text1, margin: 0, valign: "middle" });
  s.addText(note, { isTextBox: true, x: x + 0.25, y: y + 1.45, w: w - 0.5, h: 0.8, fontSize: 14,
    color: C.text1, margin: 0, valign: "top" });
};
eqBox(0.75, 1.6, 3.75, "Cost: total lateness (Def 3.3)", "Σⱼ max(0, Cⱼ − dⱼ)",
  "Chores and requests count the same; a request's lateness is its wait.");
eqBox(4.8, 1.6, 3.75, "Objective (Def 4.3)", "J(π) = E_N [cost(π, N)]",
  "N ∼ PPP(λ): expected over the Poisson arrivals; the planner never sees future arrivals.");
eqBox(8.85, 1.6, 3.75, "Decisions (§4)", "epochs: robot free",
  "A semi-MDP: decide only when the robot is free; a hold's length sets the next epoch.");
bullets(s, [
  [b("Replanning with a deterministic model (§5). "), t("At each epoch, plan to finish every open task as if nothing more arrives, run the first action, replan.")],
  [b("Arrivals are priced, not simulated. "), t("Each planner adds an expected cost for requests that may come; that price is the only thing that differs between planners.")],
  [b("Exact optimum is out of reach "), t("(continuous time, large state space), so every planner is an approximation; the toys are small enough to measure the gap.")],
], { x: 0.75, y: 4.3, w: 11.8, h: 2.6 });

// ---------------------------------------------------------------- 5. one objective, four planners
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("One objective, four planners", { placeholder: "title" });
s.addText([
  { text: "J(p | ŝ) = ", options: {} },
  { text: "Σ lateness", options: { color: C.text1 } },
  { text: "  +  ", options: {} },
  { text: "∫ λ̂ · price  during the plan", options: { color: MAG } },
  { text: "  +  ", options: {} },
  { text: "Φ  after the plan", options: { color: GREEN } },
], { isTextBox: true, x: 0.75, y: 1.5, w: 11.8, h: 0.7, fontSize: 26, fontFace: "Cambria Math",
  color: C.text1, margin: 0, align: "center" });
const hdr = (x) => ({ text: x, options: { bold: true, color: C.background1, fill: { color: C.text2 } } });
const cell = (x, o) => ({ text: x, options: o || {} });
s.addTable([
  [hdr("planner"), hdr("price of a request during the plan"), hdr("end term Φ"), hdr("what it sees")],
  [cell("Myopic", { bold: true }), cell("0"), cell("0"), cell("only the open tasks")],
  [cell("Keep-Free@c", { bold: true }), cell("constant c while the robot is held"), cell("V_AP(s_g)"),
    cell("busy = bad, by a tuned constant")],
  [cell("End-AP", { bold: true, color: GREEN }), cell("0"), cell("V_AP(s_g) = Σₖ Λₖ(tᵢ, E) · Δₖ^idle(s_g)"),
    cell("where the plan leaves the house")],
  [cell("IA-AP", { bold: true, color: MAG }), cell("Δₖ(ŝ_u): the real extra cost of a request at u", { color: MAG }),
    cell("Σₖ Λₖ(T_p, E) · Δₖ^idle(s_g)"), cell("when the robot is held, and what it holds")],
], { x: 0.75, y: 2.45, w: 11.8, colW: [1.9, 3.8, 3.4, 2.7], fontSize: 15, color: C.text1,
  border: { type: "solid", pt: 0.75, color: "D9D4DC" }, valign: "middle", rowH: 0.62 });
bullets(s, [
  [b("Design rule (§7): "), t("End-AP and IA-AP share the after-plan pricing, so the comparison isolates pricing arrivals during the plan.")],
  [b("Hindsight oracle: "), t("knows the arrivals and solves the deterministic problem; a lower bound on any policy.")],
], { x: 0.75, y: 5.75, w: 11.8, h: 1.2, fontSize: 16 });

// ---------------------------------------------------------------- 6. how IA-AP works
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("How IA-AP prices a request", { placeholder: "title" });
s.addText([
  { text: "Δₖ(ŝ) = V*∅(ŝ + k@t) − V*∅(ŝ)", options: { breakLine: true } },
  { text: "extra lateness one more request adds, re-planning optimally (Def 6.1)",
    options: { fontSize: 13, color: MUTED, fontFace: "Arial" } },
], { isTextBox: true, x: 0.75, y: 1.5, w: 5.6, h: 1.1, fontSize: 22, fontFace: "Cambria Math",
  color: MAG, margin: 0 });
s.addText([
  { text: "D(ŝ) = Σₖ λ̂ₖ(t) · Δₖ(ŝ)", options: { breakLine: true } },
  { text: "expected extra cost per second while in ŝ (Def 6.2)",
    options: { fontSize: 13, color: MUTED, fontFace: "Arial" } },
], { isTextBox: true, x: 6.9, y: 1.5, w: 5.6, h: 1.1, fontSize: 22, fontFace: "Cambria Math",
  color: MAG, margin: 0 });
s.addImage({ path: FIG("fig2_delta_along_plan.png"), x: 0.75, y: 2.6, w: 8.2, h: 8.2 / 2.159,
  altText: "Δ for a seat request along two household plans: jumps to about 8.5 min at the start " +
    "of each 8-minute hold and falls linearly; low (under 1 min) while the robot is free." });
bullets(s, [
  [b("Held robot: "), t("Δ = rest of the hold + service. A request that lands at the start of the griddle costs ≈ 8.5 min.")],
  [b("Free robot: "), t("Δ ≈ 0.5–1.5 min, lowest with a glass already at the seat.")],
  [b("IA-AP's step cost "), t("adds ∫ D over each step, so the area under these curves is the in-plan price.")],
  [b("Exact for holds: "), t("Δ(u) is linear inside a commitment, so no sampling is needed there.")],
], { x: 9.25, y: 2.75, w: 3.4, h: 4.2, fontSize: 15 });

// ---------------------------------------------------------------- 7. different from
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("What makes IA-AP different", { placeholder: "title" });
s.addImage({ path: FIG("fig6_objective_breakdown.png"), x: 0.6, y: 1.55, w: 6.6, h: 6.6 / 2.001,
  altText: "J at 7:00 for two plans. End-AP: griddle first 2.01, glass first 0.61. IA-AP: griddle " +
    "first 5.89 (4.51 in-plan), glass first 4.79 (4.38 in-plan)." });
caption(s, "Household at 7:00, two complete plans priced by the real objectives (no lateness in either).",
  { x: 0.75, y: 4.95, w: 6.3, h: 0.5 });
card(s, 7.55, 1.6, 5.05, 1.6, "End-AP: prices where the plan ends",
  "Charges every request in [tᵢ, E) as if the robot were idle in the final state. An 8-minute hold costs nothing.",
  GREEN);
card(s, 7.55, 3.4, 5.05, 1.6, "Keep-Free: busy = bad, by a constant",
  "A tuned c per held second. It can't tell a griddle by the table from one far away, or see a set-out glass.",
  "8A6A10");
card(s, 7.55, 5.2, 5.05, 1.6, "IA-AP: prices each arrival in place",
  "Δ comes from the model, so holds, distance, clean cups and set-out glasses all enter the price.",
  MAG);
bullets(s, [
  [t("Here both prefer setting a glass first; IA-AP adds the ≈ 4.4 min the griddle and the hand-wash expose.")],
], { x: 0.75, y: 5.55, w: 6.3, h: 1.2, fontSize: 15 });

// ---------------------------------------------------------------- 8. small results
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("First results on the toys", { placeholder: "title" });
s.addImage({ path: FIG("fig3_toy_results.png"), x: 0.6, y: 1.45, w: 8.6, h: 8.6 / 2.56,
  altText: "Mean lateness per episode. toy_oven: Myopic 3.28, Keep-Free 3.28, End-AP 3.12, IA-AP 2.60, " +
    "Oracle 2.13. toy_cups: Myopic 5.78, Keep-Free 5.78, End-AP 2.82, IA-AP 2.82, Oracle 2.06." });
caption(s, "20 worlds per toy, the same worlds for every planner; bars are mean ± 1 s.e. Keep-Free's c tuned on 5 separate worlds.",
  { x: 0.75, y: 4.9, w: 8.3, h: 0.45 });
stat(s, 9.55, 1.6, 3.2, "0.51 min", "IA-AP's paired saving over End-AP on toy_oven (± 0.13), half the gap to the oracle");
stat(s, 9.55, 3.55, 3.2, "= End-AP", "on toy_cups, world by world: pricing the end state was already enough", GREEN);
bullets(s, [
  [b("toy_oven "), t("rewards baking while the robot is free; only IA-AP sees that a hold exposes requests.")],
  [b("Keep-Free = Myopic "), t("on both toys: with the tuned c it scored exactly the same.")],
  [b("Household: "), t("planner comparison is waiting on IA-AP's search time (next slides).")],
], { x: 0.75, y: 5.45, w: 11.8, h: 1.5, fontSize: 16 });

// ---------------------------------------------------------------- 9. search time
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("Search time: where IA-AP stands", { placeholder: "title" });
s.addImage({ path: FIG("fig4_search_time.png"), x: 1.37, y: 1.4, w: 10.6, h: 10.6 / 2.792,
  altText: "Left: planning time per decision on toy_oven: Myopic 1 ms, Keep-Free 3, End-AP 3, IA-AP 55. " +
    "Right: household 7:00 decision: Myopic 0.2 s, End-AP before 27.6 s without proof, End-AP with the " +
    "new bound 0.1 s, IA-AP 844 s with no plan." });
stat(s, 0.75, 5.35, 3.6, "≈ 18×", "IA-AP vs End-AP per decision on the toys");
stat(s, 4.75, 5.35, 3.6, "0.1 s", "End-AP at 7:00, proven optimal (was 27.6 s, unproven)", GREEN);
stat(s, 8.75, 5.35, 3.9, "no plan", "IA-AP at 7:00 after 3,000 expansions (844 s)");

// ---------------------------------------------------------------- 10. why slow
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("Why IA-AP is slow", { placeholder: "title" });
// fan-out diagram
const box = (x, y, w, h, text, fill, color) => s.addText(text, { shape: pres.shapes.ROUNDED_RECTANGLE,
  x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, color: color || C.text1,
  fontSize: 14, align: "center", valign: "middle", margin: 4 });
const arrow = (x1, y1, x2, y2) => s.addShape(pres.shapes.LINE, { x: x1, y: y1, w: x2 - x1, h: y2 - y1,
  line: { color: "8A8A8A", width: 1.5, endArrowType: "triangle" } });
box(0.75, 2.2, 2.4, 1.0, "expand one node of the plan search", C.text2, C.background1);
arrow(3.15, 2.7, 3.7, 2.7);
box(3.7, 2.2, 2.6, 1.0, "price the step: ∫ D over it", C.background2);
arrow(6.3, 2.45, 6.85, 1.85); arrow(6.3, 2.95, 6.85, 3.55);
box(6.85, 1.45, 2.9, 0.85, "hold: Δₖ at its end state × 2 kinds", C.background2);
box(6.85, 3.15, 2.9, 0.85, "idle wait: Δₖ at 3 quadrature points × 2 kinds", C.background2);
arrow(9.75, 1.87, 10.2, 2.45); arrow(9.75, 3.57, 10.2, 2.95);
box(10.2, 2.1, 2.4, 1.2, "each Δₖ = two nested A* searches for V*∅", MAG, C.background1);
stat(s, 0.75, 4.35, 3.6, "≈ 16", "nested searches per expansion (48,567 for 3,000), half answered from the cache");
stat(s, 4.75, 4.35, 3.6, "52 %", "of the time in the nested searches' relaxed-time heuristic; 27 % stepping railroad");
bullets(s, [
  [b("Weak guidance: "), t("the bound knows only the cheapest exposure, so f rises with depth and A* keeps returning to shallow nodes.")],
  [b("Plateaus: "), t("with the oven baking (t = 620 s) a nested search spends its 200k budget without a plan; Δ becomes ∞ − ∞ = NaN.")],
], { x: 8.75, y: 4.35, w: 3.9, h: 2.6, fontSize: 14 });

// ---------------------------------------------------------------- 11. what we did about it
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("Exact speed-ups so far", { placeholder: "title" });
s.addImage({ path: FIG("fig5_heuristic_speedup.png"), x: 0.6, y: 1.45, w: 7.6, h: 7.6 / 2.743,
  altText: "Nodes expanded with h = 0 versus the model heuristic with dominance: 1.4 to 1.5 times " +
    "fewer on toy_cups, 25 to 88 times fewer on toy_oven." });
caption(s, "Same roots, same J on every root (results/m12_speedup.md).", { x: 0.75, y: 4.3, w: 7.3, h: 0.35 });
const rows = [
  ["Model heuristic + idle-slack dominance", "25–88× fewer expansions on toy_oven"],
  ["Lazy Φ: price a finished plan only when it reaches the front", "Φ computed for few goals"],
  ["Joint Φ bound over robot positions", "Φ bound 10.5 → 36.7 s, the optimal Φ at 7:00"],
  ["Newest-first ties on equal f (with the joint bound)", "End-AP: 20,000 → 42 expansions"],
  ["Cached integer relaxed times, fluents read once per node", "IA-AP 55 s → 22 s per 60 expansions"],
];
s.addTable([[hdr("change (all keep J exactly)"), hdr("effect")],
  ...rows.map((r) => [cell(r[0]), cell(r[1], { color: MAG, bold: true })])],
{ x: 8.45, y: 1.5, w: 4.2, colW: [2.35, 1.85], fontSize: 12, color: C.text1,
  border: { type: "solid", pt: 0.75, color: "D9D4DC" }, valign: "middle" });
bullets(s, [
  [b("What remains is IA-AP's guidance, not raw speed: "), t("its heuristic must bound lateness, robot work and the exposure that work causes per way of finishing (griddle vs oven, hand-wash vs dishwasher), not each separately.")],
], { x: 0.75, y: 4.95, w: 7.4, h: 1.9, fontSize: 16 });

// ---------------------------------------------------------------- 12. next
s = pres.addSlide({ masterName: "CONTENT" });
s.addText("Next steps", { placeholder: "title" });
card(s, 0.75, 1.6, 3.75, 2.5, "1 · Per-alternative bound",
  "Lower-bound lateness + work + exposure for each way of finishing, so IA-AP can plan the household.", MAG);
card(s, 4.8, 1.6, 3.75, 2.5, "2 · Fix the NaN price",
  "When a nested V*∅ search exhausts, Δ = ∞ − ∞. Report it as a budget-out and fall back to a bound.", MAG);
card(s, 8.85, 1.6, 3.75, 2.5, "3 · Decisions needed",
  "D5: preparation inside the search or as a policy. Approximations: 1 quadrature point per wait, coarser cache keys.", C.text1);
bullets(s, [
  [b("Then the IROS experiments: "), t("household with all baselines + oracle; lateness, response time, deadline violations, planning time.")],
  [b("Busy can be right: "), t("in the household the griddle beats the oven (oven alone is ≈ 11 min late), the case the to-do list asks to show.")],
  [b("Workload ablations: "), t("early, middle and late demand by changing λ̂(t); the rate is already piecewise in the problem files.")],
], { x: 0.75, y: 4.5, w: 11.8, h: 2.4, fontSize: 17 });

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log(OUT);
})();
