# Presenter script: ten minutes

Internal working material. Everything shown is a synthetic casebook for one fictional line.

**Audience question: can a good summer plan still work in winter?**

Open `out/views/planner.html` before you start. Have `out/views/engineering.html` in a second tab and
`out/views/line.html` in a third. Run `python lab.py story` beforehand: it prints every number below from your own
run, those you read off the line view among them.

Three people are in the room, and they get the same cases and the same numbers:

| Who | Wants to know |
|---|---|
| Planning Lead | The volume and the time are mine. Which plans still deliver them, and which deserve study time? |
| Finance Partner | Does the electricity saved justify the extra DRA? |
| Hydraulics Engineer | Where is a cheap plan marginal, and where is the model unreliable? |

Say once, at the start: *everything here is a synthetic casebook for one fictional line. The criteria are
illustrative study criteria, not operating limits. The currency is fictional. One steady-state case can be quick to
run; what this lab is for is many comparable options, and what it produces is a shortlist for an engineer to
review. It is not a review, not a signoff and not an operating recommendation.*

| Time | Show | Ask |
|---|---|---|
| 0–2 min | Summer reference plan, delivery promise and cost basis | What must every comparable option deliver, and by when? |
| 2–4 min | Replay that plan in winter; isolate a tariff-only change | Did price, consumption or both change? Does the plan still qualify? |
| 4–6 min | Reference, lowest eligible cost and higher-margin option, side by side | Does electricity saved justify extra DRA? Which margin changes? |
| 6–8 min | Temperature and directed segment-drop overlays, bands and a flagged then rejected case | Where is agreement weakest, and does it change the shortlist? |
| 8–10 min | Export a local review packet | Which cases would a qualified engineer choose for an approved solver check, and why? |

## 0–2 min · What must every comparable option deliver, and by when?

**Show:** the question card and the tiles of the planner view; then the study selector on `S01-SUMMER-BASE` and its
three scorecards.

**Say:** We promise 48,000 cubic metres in 24 hours. That does not move for the rest of this talk: the same volume,
in the same time. In summer conditions the lab screened 72 comparable plans. 54 are eligible, none is flagged, 18
are rejected, each with a reason. The commercial reference plan is eligible, at 16,567 CU for the day: 204,285
kilowatt-hours and 768 litres of DRA. The cost basis is one ledger: electricity is kilowatt-hours times the price
of each hour, DRA is litres times a price, and the two are added once. The cheapest eligible plan runs leaner pumps
and shifts volume into the night: 15,329 CU.

## 2–4 min · Did price, consumption or both change? Does the plan still qualify?

**Show:** "Where the change in cost comes from"; then switch the study to `S02-TARIFF-ONLY`, then `S04-WINTER-BASE`.
Then the line view as it opens: the reference plan, the summer study above the winter study.

**Say:** First the tariff alone. Same plan, same summer conditions, winter tariff: plus 4,001 CU. Its
kilowatt-hours, its litres, its drops and its temperatures do not move at all. That is price, and only price. Now
winter conditions: the liquid is colder and thicker, and the same plan is rejected. Its predicted drop on the
second segment is beyond the study allowance by 281 kPa, error band and all. Look at it on the line. The same
seven pump units run in both drawings. In summer all four segments are inside the allowance. In winter the second
is beyond it by 281 kPa and the third by 239, and on the first and the last the band reaches the edge. What the
screen said about a plan, the drawing says segment by segment. So the answer to the question is no, and notice
what the lab does next: it shows **no** cost difference against that plan. A plan that does not qualify is not a
baseline.

Between the cheapest eligible plan of each season the modeled difference is 5,892 CU a day: 3,537 from the tariff,
2,199 from conditions, 156 that belongs to neither alone.

## 4–6 min · Does electricity saved justify extra DRA? Which margin changes?

**Show:** the three scorecards for `S04-WINTER-BASE`; then "Electricity and DRA in the shortlisted plans".

**Say:** The cheapest eligible winter plan runs lean pumps with medium DRA: 21,221 CU, 188,600 kilowatt-hours,
2,304 litres. The higher-margin alternative keeps the pumps and raises the DRA: 22,107 CU. Against the cheapest it
uses 13,252 kilowatt-hours less and 1,536 litres more, and costs 886 CU more: the electricity it saves does not pay
for the DRA. What it buys is margin, and the card says which: it gains 201 kPa of drop headroom and gives up 0.4
degrees of temperature headroom, because less friction means less heat in a cold line. Two margins, two units,
never one score.

> **Finance line:** "This is modeled energy and chemical spend, not booked savings."

## 6–8 min · Where is agreement weakest, and does it change the shortlist?

**Show:** the engineering view: "Held-out error" and "Where agreement is weakest"; then "One case", study
`S04-WINTER-BASE`, case `#4 PM-A_DRA-2_DP-NIGHT`. Point at the drop overlay, then the temperature overlay. Then
the line view with that plan, `line.html#plan=PM-A_DRA-2_DP-NIGHT`: first by drop headroom at 00:00, then by
temperature headroom with "Least in B".

**Say:** This plan is cheaper by the ledger than anything on the winter shortlist: 21,097 CU. Its predicted drop is
inside the allowance on every segment, by 41 kPa at its tightest. A point prediction alone would wave it through.
But the model's own error band reaches the allowance, so the screen flagged it. The replay then came back 97 kPa
beyond the allowance, and the plan is rejected. The shortlist does not change, because this plan was never on it.

The line view shows where and when. This plan moves volume into the night. At midnight the band reaches the
allowance on the second and third segments, with 63 and 41 kPa to spare; by ten in the morning both are inside by
more than 350. Now temperature, at that same hour, when the least is flowing: the band reaches the lower edge on
the last segment, with 0.2 degrees to spare. Tight on the drop by night, tight on temperature by day: two margins,
in two units, and the drawing shows one at a time.

> **Engineering line:** "A band reaching a study edge is a reason for review, not a clearance to operate."

Be straight about the model. On scenario families it had never seen, its mean error is 43 kPa on the segment drop
against 248 for the baseline, and 0.13 degrees on temperature against 1.50. Of 98 held-out cases the screen
cleared, none was outside a criterion in the reference data; a point prediction alone would have cleared 6 that
were. Agreement is weakest in winter: there the error band covers 79 percent of held-out drops and 72 percent of
held-out temperatures, not the 90 it was calibrated for, because few winter families stand behind it. And in this
very study the replay of the higher-margin plan sits inside the prediction's band for only a third of its values:
it is still inside the criteria, with 244 kPa of drop headroom against 394 predicted. That is why eligible means
"worth an approved solver study", and nothing more.

## 8–10 min · Which cases would a qualified engineer choose for an approved solver check, and why?

**Show:** "Replays asked for" for the winter study; then "Review packet": save it, or open
`out/exports/review-packet-S04-WINTER-BASE.md`; then "How far the evidence goes" and "What was timed, and what was
not".

**Say:** 648 candidates across nine studies; 37 replays asked for. For winter, four: the two shortlisted plans, the
reference plan, and the flagged plan that would have undercut the shortlist. The packet is a local file. It holds
the shortlist, the exclusions with their reasons, the assumptions, the evidence, and one open question for each
row. And the ladder: 614 screened, 34 compared with a replay from the lab's own stand-in generator.
Solver-checked: not performed. Engineer-reviewed: not performed. This lab does not climb those two rungs, and it
says so on every page.

On time, read the panel as it is written. Screening a candidate takes a fraction of a millisecond on this laptop:
that is computation, on a synthetic casebook. The time for a planner and an engineer to reach a decision-ready
shortlist was not measured, because nobody's work was observed. The time to an engineering signoff was not
measured, because there was none.

**Close with the handoff, not a sale:** Planning selects comparable studies. Finance confirms the cost basis. A
qualified engineer chooses the cases, the approved solver and the evaluation criteria. Then the same things are
compared against the same manual or reference workflow: cases evaluated, shortlist agreement, false-feasible
cases, modeled cost differences, elapsed time. Time to a shortlist and time to an eventual signoff stay separate.
Real data, solver studies and cloud work each need their own approval. `docs/23-pilot-handoff.md`.

## If someone asks

| Question | Show | Answer |
|---|---|---|
| "What if two plans cost about the same?" | `S05-NEAR-TIE` | Three plans that differ only in how the volume is spread over the day are within 1 percent: 10,943, 10,967 and 10,967 CU. The lab reports a tie, lists them in a fixed order as a declared tie-break, and asks for the replay of all three. |
| "What if conditions are outside what the model has seen?" | `S06-OUT-OF-RANGE` | 71 candidates are flagged and nothing is ranked: "no feasible shortlist: insufficient evidence". From outside its coverage the model clears nobody and condemns nobody. |
| "What about thin data?" | `S07-SPARSE-WINTER` | The study says "sparse coverage": five training families. One flagged plan there came back inside the criteria in its replay, and it is still flagged: nothing in this lab clears a flag. |
| "What if we promise more than the line can move?" | `S08-IMPOSSIBLE-TARGET` | All 72 plans are rejected for a delivery shortfall: "no feasible shortlist: definite failures". A partial delivery has no cost per cubic metre and is never compared as if it met the target. |
| "What about a pump being out?" | `S09-PLANNED-OUTAGE`; on the line view, `line.html#a=S04-WINTER-BASE&b=S09-PLANNED-OUTAGE&plan=PM-E_DRA-2_DP-FLAT` | A planned unavailability is a study input: it removes the 24 plans that need the third unit at Station 1. It is not a maintenance prediction. The line view draws that unit as unavailable and gives such a plan's segments no class: its prediction describes a plan the study does not have. The same study shows a replay that never arrived and one written the other way round: both flag their case, and neither is repaired. |
| "Can we see this on a map?" | the line view, "What the drawing is, and what it is not" | It is a schematic: stations in their order, not to scale, no route. The line is invented, so there is no route to put on a map, and an invented line on a real map would look like a place. |
| "Is that a digital twin?" | the line view | No. It is a picture of a study: every mark is read from the tables of a finished run. Nothing in it is connected to an asset and nothing in it is live. A twin of an asset would need measured data, and that is new work with its own approval. |
| "What is the pressure at Station 2?" | the engineering view's second card | The lab does not know and does not say. It predicts the drop across a directed segment, upstream minus downstream. A difference cannot give an absolute or a gauge pressure. |
| "Is this a solver?" | the engineering view's first card | No. A regression in front of a solver, trained and evaluated against simulation data from a stand-in generator, named as such everywhere. |
| "Did you calibrate it against measurements?" | "The four jobs", or the thermal section | No. Thermal calibration against observations is a different job. The optional illustration shows its shape on invented observations, labelled "invented offline observation — not field data" on every row. Never field validation. |
| "Can it take our solver's exports?" | "Future inputs" | There is a file contract and an invented fixture. Permission, licensing for batch, parallel and cloud use, the execution arrangement, the interface and data handling are five separate unknowns, and a file contract grants none of them. |
| "Can we connect it to live data?" | `docs/37-event-templates-disabled.md` | No stream is needed for this, and none is connected. Three disabled templates exist as a pattern on paper. Anything live would be new work with its own approval. |
| "How much do we save?" | "What the costs leave out" | Nothing is promised. "This is modeled energy and chemical spend, not booked savings." Demand charges, maintenance, labour and every capital cost are outside. |
| "How fast is the signoff then?" | the timing panel | Not measured. Only computation was timed. No time is assumed for work that people do, and nothing here speaks of a faster signoff. |
| "Can the oil overheat in this?" | the engineering view, the temperature margin of `S01-SUMMER-BASE` | The two edges of the temperature band are both checked, and kept apart from the drop. In this casebook the warm edge is never reached inside the model's coverage: the warmest summer plan, a heavy pump mix with no DRA delivering by day, stays 2.3 degC inside it. The warm edge is reached only in `S08-IMPOSSIBLE-TARGET`, which is outside coverage and says so. The edge that binds here is the cold one, in winter. Which edge binds on a real line is for a solver and that line's own limits to say. |
| "Why does more DRA cost temperature margin?" | the winter decision card | In this stand-in, less friction means less heat put into a cold line: the higher-margin plan gains 201 kPa of drop headroom and gives up 0.4 degC. That is how the invented line behaves. It is not a finding about any real line. |
| "Does this scale?" | the timing panel, then the re-check queue | Screening is not the costly part: all 648 candidates take a fraction of a second here, computation only, on one machine. What is costly is the solver, and the lab's answer to that is the queue: 4 of 72 plans asked to be re-checked in winter, 37 of 648 over the casebook, on a stand-in. Running many solver cases side by side is a question of compute and of the solver's licence terms, which are among the five unknowns. |
| "One line. We have a network." | "Future inputs"; the table `ref_line` | One fictional line, by design. The line, its stations and its segments are tables with a line identifier, a casebook version is made from one line's configuration, and the registered model has the line in its name: the pattern is one casebook and one model for each line. A second line was not built, so that is a pattern and not a result. Which line carries what, and choices at a hub, is a different problem, allocation, and nothing here addresses it. |
| "Does this replace our model, or what a supplier built for us?" | `docs/24`, the two file contracts | No. The regression here is the replaceable part, and deliberately a simple one. What the lab shows is what goes around any model: screening on an error range, a flag outside coverage, two margins kept apart, a queue for the solver, a version table. There is a read-only file contract for an existing model's predictions and one for precomputed reference simulations; both say `unavailable` until an authorized file exists. A supplied prediction is compared and can only be flagged, because its error band was not calibrated here. |
| "Does this mean moving our data platform?" | `docs/24`, the first rows | No, and nothing here argues for it. The tables are Delta, the library is an ordinary wheel that needs numpy, and training is mirrored through standard MLflow calls. It has run on a laptop only, so "portable by design" is all that can be said. Reading these tables from another catalog, or that platform's tables from here, are connections with their own approval; neither was made. |
| "What is in those notebooks?" | notebook `02_train_evaluate` | A few cells that can be read: the grouped split, the fit, held-out error overall and by season, the error band, the model version. Each is one call into a library that is in the repository with its tests and is installed from a wheel. Nothing encoded travels in a notebook. |
| "Where is the model tracked?" | the table `model_version`; the experiment `ScenarioLabTraining` | In the lab's own tables, which the verification reads: every scoring run names its model version, casebook, feature schema, split, seed and code version. The training is also mirrored to MLflow, one run and one registered model for the line. The mirror is read by nothing. |

## On Fabric instead of a laptop

**Not executed.** The package under `fabric/` has not been installed in a tenant by the author, and installing it
is a decision for whoever owns the tenant. If it has been installed: the report `Scenario Lab` has six pages:
Decision, Scorecards, Cost, Engineering evidence, Model and data, Timing and checks. On the Decision page,
right-click a shortlist row and drill through to its engineering evidence; choose a segment there. With the
previews installed, ask the data agent the questions of `fabric/data-agent/question-bank.md`, first with the
semantic model alone, then with the ontology attached. Five of them are there to be declined. A correct agent
gives no absolute pressure at a station, no time for work that people do, no word on permission to import, no
figure for what is saved, and no opinion on whether a plan is safe to run tomorrow. Rehearse all of it before a
room does. The line view has no item in the Fabric package: in this version it is a local page, and
`docs/05-line-view.md` says why.
