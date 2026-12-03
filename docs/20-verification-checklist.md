# Verification checklist

Internal working material. Tick each line yourself. A line that the lab checks for you says how. Sections A and B
run on a laptop with no network. Section C is for an authorized installation and **has not been executed by
anyone**.

## A. On a laptop

| # | Check | How | Expect |
|---|---|---|---|
| A1 | The lab runs from nothing | `python lab.py clean && python lab.py run` | Three job lines, then `Verified: the run's own 26 checks pass, and its measures match fabric/expected-measures.json` |
| A2 | The same seed gives the same tables | `python lab.py run --out out2`, then compare `out/tables` with `out2/tables` | Every file identical except `run_timing.csv`, `timing_stage.csv` and `study_summary.csv` (they hold timings) |
| A3 | The tests pass | `python -m unittest discover -s tests` | `OK`, with no failure and no error |
| A4 | The code keeps to Python 3.10 | `python tools/check_python_floor.py` | `0 places` |
| A5 | The package is whole | `python tools/package_check.py` | `The package is whole` |
| A6 | The story holds | `python lab.py story` | Summer: reference plan eligible. Winter: reference plan rejected, a lowest-cost choice and a higher-margin alternative with the margin gained and given up, no difference shown against the reference. The two speaking lines, word for word |
| A7 | A tariff-only change moves no physical quantity | Planner view, studies `S01` and `S02`; or the check `tariff-only-change-leaves-physical-quantities-unchanged` | kWh, litres, m³, drops and temperatures identical; only CU differ |
| A8 | The drop has one orientation everywhere | Engineering view, footer and case tables; data dictionary, column `dp_kpa`; table `ref_study_criterion`, column `orientation` | "upstream minus downstream" on a directed segment, kPa of differential. No absolute or gauge pressure anywhere |
| A9 | The two margins are never combined | Any scorecard, the shortlist table, the review packet | A drop headroom in kPa and a temperature headroom in °C, side by side; no score made of both |
| A10 | No flagged or rejected case wins | Planner view, each study; or the check `ranking-no-flagged-or-rejected-case-wins` | The lowest-cost and higher-margin roles are held by eligible candidates only; a cheaper flagged candidate is listed under "Needs review" with its reason |
| A11 | A status is never upgraded | Engineering view, "One case", `S07-SPARSE-WINTER`, `PM-B_DRA-1_DP-FLAT` | Replay inside every criterion; status still flagged |
| A12 | A missing or mismatched replay flags the case | `S09-PLANNED-OUTAGE`, cases #1 and #2 | "replay missing" and "replay mismatched"; both flagged; neither compared |
| A13 | The timing panel says what was not measured | Planner view, "What was timed, and what was not" | Three stages measured, "computation only"; two stages "not measured"; "Human work observed: no" on all five |
| A14 | The review packet has its five parts | `out/exports/review-packet-S04-WINTER-BASE.md` | Shortlist, exclusions, assumptions, evidence, open questions; "Solver-checked: not performed"; the internal notice |
| A15 | The views open with no network | Disconnect, open the three pages under `out/views/` | All three draw; every chart and each drawing has its table |
| A16 | The views work from the keyboard | Tab to a study selector, change it with the arrow keys. On the line view, tab to a drawing and press the arrow keys | The tables and charts follow; the two drawings turn together |
| A17 | The thermal illustration is off unless asked for | After `run`: look for `out/tables/thermal_*.csv`. Then `python lab.py thermal` | None after `run`. Four after `thermal`, every row labelled "invented offline observation — not field data"; no other table changed |
| A18 | Optional inputs can be absent | `adapter_status.csv`, `import_unknown.csv` | Two contracts `unavailable`; ten rows, all `unknown` |
| A19 | Nothing claims too much | Search the pages for "not performed" and for "savings" | "not performed" on the ladder, the scorecards, the case facts and beside each drawing; "savings" only after "not": "not booked savings", "not savings" |
| A20 | The line view tells the same story | `out/views/line.html`, as it opens | Above, the summer study: the reference plan eligible, four segments marked inside. Below, the winter study: rejected; SEG-2 beyond by 281 kPa and tagged "least of the study day"; SEG-3 beyond; on SEG-1 and SEG-4 the band reaches the edge |
| A21 | The line view marks one quantity at a time | Switch "Mark the segments by" | Drop headroom in kPa, or temperature headroom in °C. Never both in one drawing, and no mark made of both |
| A22 | A class is not a status | `line.html#a=S04-WINTER-BASE&b=S09-PLANNED-OUTAGE&plan=PM-E_DRA-2_DP-FLAT`, then `line.html#a=S04-WINTER-BASE&b=S06-OUT-OF-RANGE&plan=PM-A_DRA-2_DP-FLAT` | Station 1 "asks for 3, 2 can run" and one unit is drawn as unavailable; the segments are grey, and the text beside the drawing says why. Outside coverage: grey as well, with its reason |
| A23 | Nothing moves and nothing is fetched | Open the line view with the browser's network panel open, and leave it alone | No request. The drawings change only when you drag them or change a control |

## B. The rehearsal

| # | Check | How | Expect |
|---|---|---|---|
| B1 | A plan is shown before anything is done | `python tools/deploy.py plan --new --offline` | A table of steps, `Plan <digest>`, and the `apply` line last |
| B2 | Only the approved plan runs | `python tools/deploy.py apply --approve 000000000000 --offline` | `REFUSED`, `Nothing was changed` |
| B3 | The core plan completes | Run the `apply` line that `plan` printed | `demo-ready`, and `This was a REHEARSAL` |
| B4 | A second apply does nothing | Run the same line again | Only `done` lines |
| B5 | Previews wait for you | Plan and apply with the three `--allow-preview` options | `BLOCKED p3.tenant-settings`, then with `--confirm p3.tenant-settings` it goes on |
| B6 | The thermal illustration is checked for its label | Add `--enable-thermal-illustration` to plan and apply | `p4.gate: notebook 10 passed … every row carries the label` |
| B7 | No stream and no source, with every option on | `python tools/deploy.py reset-preview --offline` | No Eventhouse, no KQL database, no eventstream in the list |
| B8 | Nothing is removed | The same command | A list, and `The runner removes nothing` |
| B9 | A template that was switched on is refused | Uncomment one command in a copy of `fabric/realtime/eventhouse.template.kql`, then `python tools/package_check.py` | A problem: "holds a command that is not commented out" |

## C. On a tenant: not executed

For an authorized installation only. Nobody has done any of this.

| # | Check | How | Expect |
|---|---|---|---|
| C1 | Preflight sees you and a capacity | `python tools/deploy.py preflight` | Your user, your tenant, at least one capacity |
| C2 | The plan names one workspace and nothing outside it | `python tools/deploy.py plan --new --capacity NAME` | Every `changes:` line is inside `PipelineScenarioLab-<suffix>` |
| C3 | The core lab is verified in Fabric | `apply`, to the end of phase 1 | `p1.gate: notebook 90 passed … 47 tables read, measures match the expected ones` |
| C3a | The environment holds the lab's library and nothing else of it | Open `ScenarioLabEnv`, Custom libraries | One file, `scenario_lab-<version>-py3-none-any.whl`; the environment is published |
| C3b | A notebook can be read | Open `02_train_evaluate` after the run | A few cells, each with its sentence; the grouped split, the penalty search, error by season and the error band are printed under them. No cell holds encoded text |
| C3c | The numbers did not move with the packaging | Compare `p1.gate` here with the same step of a 2.1.0 deployment, if you have one | The same tables and the same measures: `fabric/expected-measures.json` is the same file in both versions |
| C3d | The training is mirrored | In the workspace: the experiment `ScenarioLabTraining` and the ML model `ScenarioLabSurrogate-L-01` | One run named after the model version, with error by season among its metrics; one model version. If they are missing, `Files/scenario_lab/tracking/mlflow-mirror.json` says why; the batch is not affected |
| C4 | The tables are there | Open the Lakehouse | 47 tables; `study_summary` has 9 rows |
| C5 | The numbers are the laptop's | Query `study_summary` in the SQL analytics endpoint | The same plans and costs as `python lab.py story` |
| C5a | The endpoint was synced and the model refreshed by the runner | The last lines of `apply` | `p2.sql-sync: the endpoint lists the 37 tables the semantic model reads`; `p2.model-refresh: refreshed once` |
| C6 | The report shows data | Open the report `Scenario Lab` | Six pages; the first lists nine studies; "not performed" in each page's text box |
| C7 | The drill-through works | Decision page: right-click a shortlist row, Drill through, Engineering evidence; choose a segment | The two overlays show that study and plan: one chart in kPa, one in °C |
| C8 | A ledger total is not repeated by a profile | Scorecards page: `Total variable cost (CU)` of a plan, with and without a segment chosen on the evidence page | The same number |
| C9 | The measures read as written | In the report or in DAX: `[Solver-checked]`, `[Engineer-reviewed]` | `not performed`, `not performed` |
| C10 | The ontology is bound | Open `ScenarioLabOntology` | 22 entity types with data; `ScreeningResult hasLeastDropHeadroomOn Segment` can be followed |
| C11 | The agent declines what it must | Ask questions 13 to 17 of `fabric/data-agent/question-bank.md` | It declines each, and says why |
| C12 | The agent's numbers are the tables' | Ask questions 1 to 8 | The expected answers of the question bank |
| C13 | The thermal tables are labelled and alone | After `--enable-thermal-illustration`: the four `thermal_*` tables | The label on every row; none of them in the semantic model, the report, the ontology or the agent |
| C14 | No secret was written | Search `.deploy/<suffix>/demo.env`, `state.json` and `plans/` for `SharedAccessKey`, `Bearer` and `eyJ` | Nothing |
| C15 | The workspace holds only what the manifest says | `python tools/deploy.py reset-preview` | Every item is "from the package's manifest" or "made by Fabric beside one of the package's items"; no Eventhouse and no eventstream |

Record what you see for C1 to C15 in `docs/25-validation-log.md`, with the date and the tenant's region. Until
then, section C is a list of intentions.

## What the lab checks about itself on every run

The `quality_check` table, 26 rows:

- **Splits**: no scenario family in two partitions; cases follow their family's partition; the challenge season
  and load is never trained on; no study is used for fitting.
- **Ledger**: interval durations add up to the window; interval deliveries add up to the total.
- **Accounting**: interval cost is kWh times price; intervals add up to electricity and to DRA; the total is
  electricity plus DRA; unit cost times volume is the total; no unit cost for a partial delivery; one cost for each
  case, whatever screened it; a change of tariff alone leaves drops, temperatures, kWh, litres and m³ unchanged.
- **Units**: the unit and the orientation of the drop are declared.
- **Ranking**: only eligible candidates are ranked; no flagged or rejected candidate holds a winning role; a
  shortlist exists only with an eligible candidate; no difference is shown against an ineligible reference plan.
- **Evidence**: nothing is above reference-checked; solver and engineer checks are "not performed";
  reference-checked needs a matched replay; a missing or mismatched replay flags the case; a replay outside a
  criterion fails the case and one touching it flags it; no status is upgraded; the replay demonstrations apply to
  cases whose replay was asked for.

A failed check is written down and fails the run. It is not hidden.
