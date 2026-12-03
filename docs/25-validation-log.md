# Validation log

Internal working material. What was run, where, and what came out. An entry is added when something is run, not
when it is planned.

**Nothing in this log was run in a tenant. Cloud installation and verification: not executed.**

## Version 2.2.0 · 2 December 2026 · the same machine

Readable notebooks, the library as a wheel in a Fabric environment, a mirror of the training to MLflow, and two
runner steps that 2.1.0 left to a person. It answers a review of 2.1.0 made before any installation. Nothing was run
in a tenant.

### What changed from version 2.1.0

| | Version 2.1.0 | Version 2.2.0 |
|---|---|---|
| How a notebook gets the library | Inside itself: one cell of about 650,000 characters, an encoded archive that the cell decoded, checked against a hash, unpacked to a temporary folder and imported | **From the environment it is attached to.** The library is one wheel, `fabric/environment/scenario_lab-2.2.0-py3-none-any.whl`, built by `tools/build_fabric.py` without a build tool. The setup cell imports it and stops if its version or its content digest is not the one the notebook names |
| What a notebook shows | One call: `job_train.run(cfg, target)` | **The job's steps, one cell each**, each with a sentence before it and a table after it: the grouped split, the penalty search, held-out error overall and by season, the half-width of the error band, each study after the screen. The five notebooks are 5 to 7 thousand characters each |
| The jobs in the library | Three functions | Three classes with four named steps each (`CasebookJob`, `Training`, `Screening`); `run()` calls the steps in their order. A test runs a job a step at a time and compares every table with the whole run's |
| Model tracking | The lab's own tables: `model_version`, `scoring_run` | The same tables, which stay the record. **And a mirror to MLflow** from the last cell of notebook `02`: one run in the experiment `ScenarioLabTraining`, one registered model `ScenarioLabSurrogate-L-01`. Nothing reads it back, and a failure does not stop the batch (`scenario_lab/tracking.py`) |
| The runner | 23 steps | **26.** `p1.environment` creates the environment, sends the wheel and publishes. `p2.sql-sync` asks the SQL analytics endpoint to sync and checks its answer table by table. `p2.model-refresh` asks Power BI for one refresh of the semantic model and waits. Each has a way by hand and `--confirm` |
| What the runner talks to | The Fabric API and OneLake | Also the Power BI API, for that one refresh, with a token of its own audience |
| The data agent's documents | "No endpoint for an outside agent is written down" | **Corrected.** A published data agent also answers as an MCP server to callers who hold a Fabric token and permission. `docs/33` and `docs/24` now say so, and what follows from it. The runner's behaviour did not change: it publishes the agent when you opt in |
| The presenter script | | Nine more answers under "If someone asks": the warm edge of the temperature band, the DRA trade as the stand-in's, scale, one line and a network, an existing model and a supplier's system, the data platform, the notebooks, model tracking |
| The Fabric package | 164 generated files | 166: the wheel and `environment.json` are new. Fourteen items in the manifest (the environment is new) and two more that come beside them (the experiment and the registered model) |
| The calculation | `scenario-lab-code-2.0.0` | **Unchanged, and shown to be:** `fabric/expected-measures.json` is byte for byte the file of 2.1.0, with the same model version `mv-2d22e0a92a27` and the same casebook `cb-1d36342830df` |

Against the archive of 2.1.0: 5 files added, 46 changed, none removed. Of the 24 modules the library had, 17 are
byte for byte those of 2.1.0; the seven that changed are the three jobs (now steps), the timer, the two that find
files, and the one that holds the version. Three modules are new. The five notebooks together went from 3.6 million
characters to 41 thousand.

### What was run

| # | What | Result |
|---|---|---|
| 1 | `python lab.py run`, `thermal`, `expected`, then a byte comparison of `fabric/expected-measures.json` with the file of 2.1.0 | Verified; **identical** |
| 2 | The tests, on Python 3.13.18 with numpy 2.5.3 and on Python 3.11.18 with numpy 1.26.4 | 162 tests, OK on both |
| 3 | The wheel, built twice | The same bytes. 34 files: 27 modules, 3 files they read, 4 of its own description. Every hash in its `RECORD` holds |
| 4 | The wheel unpacked to an empty folder and imported by a fresh interpreter that could see nothing else of the repository | The same version and the same content digest as the checkout; it reads its own configuration and finds its own invented file |
| 5 | Each job run a step at a time into one store, against the whole run in another | Every table byte-identical, except the tables that hold wall time |
| 6 | The notebooks' own cells, run from the wheel that the runner sent to the stand-in environment | Verification passes: 47 tables, measures match |
| 7 | The MLflow mirror against a recorder that loads the model from its own file before registering it | Recorded; the loaded model predicts as the fitted one to 1e-9; 40 metrics, among them error and band coverage by season |
| 8 | The mirror with a recorder that refuses the experiment, and one that refuses the model | "not recorded" and "run recorded, model not registered", each with its reason; nothing raised |
| 9 | The offline rehearsal, core, then every option | `demo-ready` both times; `p1.environment`, `p2.sql-sync` and `p2.model-refresh` each `done` with what they checked |
| 10 | The rehearsal with the stand-in told to fail: a publish that ends `Failed`; a table the endpoint cannot sync; a table it does not list; a refresh that ends `Failed`; a foreign build of the library in the environment | Exit 1, 3, 4, 3 and 3 in that order, each with Fabric's words and a way by hand. After the cause is removed the same apply continues. Through all of it the batch ran once and nothing was created twice |
| 11 | A notebook's cells without an environment | It stops in its setup cell and says which environment to attach. Nothing is written |
| 12 | `python tools/package_check.py` | Whole: 166 generated files; the wheel holds the library of the repository and nothing else. Package `970c4aee48acd058` |
| 13 | The architecture document's nine figures, rendered again | All render; figures 1, 2, 3 and 9 changed |
| 14 | The archive itself, extracted into an empty folder | `Verified`; 162 tests, OK, on both pairings; the package is whole. The scan for names: nothing found. One more general acronym is in the documents than before, MCP, as the name of a protocol that Microsoft documents for the data agent |

### What this does not settle

Everything a tenant would have to say. In the order a first installation would meet it:

1. Whether Fabric takes the wheel through the upload call as written, and how long the publish takes. The calls follow
   Microsoft's reference as read on 2 December 2026; nobody here has made them. Nothing can run before this step.
2. Whether a notebook definition with an environment in its metadata is attached on import.
3. Whether the session's MLflow takes the Python model as the recorder did. If it does not, the batch still passes.
4. The shape of the endpoint's answer to the sync request, and whether Power BI takes the refresh from this user.
5. Session start with the environment: longer than before. Not measured.

And one thing the review asked that this version does not do: it adds no second line and no notebook that scores in
parallel. Screening all 648 candidates takes 17 milliseconds here; the costly part of the real problem is the
solver, and what the lab has to say about that is its re-check queue.

## Version 2.1.0 · 2 December 2026 · the same machine

A third local view, the line view, and what it needs. Nothing was run in a tenant, and nothing was added to the
Fabric package.

### What changed from version 2.0.1

| | Version 2.0.1 | Version 2.1.0 |
|---|---|---|
| Local views | Two: planner and engineering evidence | **Three.** `out/views/line.html` draws the invented line as a schematic in three dimensions, with one plan under two studies: the pump units the plan runs, the units a study takes away, and every directed segment marked by how its prediction stands against a study criterion, for one quantity and one interval at a time. `docs/05-line-view.md` |
| Who decides what is drawn | | `scenario_lab/lineview.py`, new and tested: the class of every point by the screen's own comparisons, the units of every station, which candidates carry no class. `scenario_lab/assets/line.js` only draws, with a projection of its own onto SVG: no library, no network, no map, no clock |
| A drawing in this repository | A test refused the very word for one, because the brief says not to carry over the sister demo's scenes | The test now refuses that demo's content (its machines, its forecasts, its alerts, its command path) and no longer a drawing as such. The line view is this lab's own picture of its own invented line, read from its own tables |
| `python lab.py story` | The numbers of the planner and engineering views | Also what the line view shows for the reference plan and for the plan that was flagged and then rejected, from one function that the tests check |
| Documents | 21 | 23: `docs/04-technical-architecture.md` (the technical architecture, nine figures) and `docs/05-line-view.md`. The presenter script uses the line view in minutes 2 to 4 and 6 to 8; the checklist has A20 to A23 |
| The Fabric package | 164 generated files | The same 164. The five notebooks carry the library with one more module and the new version number; `fabric/manifest.json` says 2.1.0. **No item was added: the line view has no item in Fabric** |
| The calculation | `scenario-lab-code-2.0.0` | **Unchanged.** Of the 23 modules of the library, 21 are byte-for-byte those of 2.0.1; `__init__.py` has the version and `views.py` writes one more page. `fabric/expected-measures.json` is byte-for-byte that of 2.0.1. Nothing under `tools/` changed, the runner included |

Against the archive of 2.0.1: 5 files added, 24 changed, none removed.

### What was run

| # | What | Result |
|---|---|---|
| 1 | The clean-copy path of version 2.0.0 (entries 1 to 7 and 9 to 13 below), on Python 3.13.18 with numpy 2.5.3 and again on Python 3.11.18 with numpy 1.26.4 | `Verified` on both; **135 tests, OK, on both** (85 for the lab, 50 for the package, the runner and the documents); 44 of the 47 tables byte-identical between two runs; 37 of the 44 reproducible tables byte-identical between the two pairings, as before; 164 generated files, 0 differ; package `ed8437ab7faba420`; the rehearsal ends `demo-ready`, with every option as well; a wrong digest is refused |
| 2 | The line view's classes against the screen | For all 648 candidates and both quantities, 1,296 comparisons: the classes of a profile, taken together, are the standing in `case_screening`. No difference. Part of the 135 |
| 3 | The line view's data on the two pairings | Profiles, classes, units and candidates identical. Only the timings inside the study rows differ, as they do between any two runs |
| 4 | The three pages in a headless Chromium 158, driven by Playwright 1.63, light and dark | No console error and no network request on any of them. The planner and engineering pages draw as in 2.0.1 |
| 5 | The line view, by a script | Opened at 1440, 760 and 420 px. Eight states opened by address in light and in dark: as it opens, by temperature, the flagged plan at 00:00, the same plan by temperature at 12:00, a planned unavailability, out of range, an impossible target, a tariff-only change. Dragged, moved with Shift, made larger and smaller, turned with the arrow keys; quantity switched; interval moved by button, by slider key and by a cell of the study day; tips read for a segment, a unit, a station and a cell. No error |
| 6 | Redraw time in that headless browser, software rendering | About 17 ms a frame while turning, 510 shapes in each of the two drawings; about 40 ms for a change of interval, which redraws both drawings, both grids and every table. Measured locally, on one machine: it says nothing about another device |
| 7 | The screenshots | Looked at by the author, one by one. Nobody else has seen the drawing |
| 8 | The archive itself, extracted into an empty folder | `Verified`; 135 tests, OK, on both pairings; the package is whole. The scan for names: nothing found, after finding 5 below was put right |

### What looking at it changed

1. **A plan that cannot be run was first drawn in green.** In the study with a planned unavailability, a plan that
   asks for the missing unit still has a prediction, and its four segments were marked inside while its status said
   rejected. Its segments now carry no class, with the reason beside the drawing, like a prediction from outside
   coverage. A test holds both cases.
2. **The winter reference plan fails on two segments, not one.** The screen names the least headroom: 281 kPa
   beyond the allowance on SEG-2. The drawing also shows SEG-3 beyond by 239 kPa, and the band reaching the edge on
   SEG-1 and SEG-4. The presenter script said "the second segment" and was right; it now says what the room sees.
3. **Turned far enough, the line is seen end-on** and its tags pile up. Turning stops at about 60 degrees to
   either side, and a tag whose station or segment is out of the picture is not drawn.
4. **For a plan that delivers evenly, moving the interval changes no class.** That is what independent
   steady-state slices at one flow mean, and the page says so. The ledger of the interval is shown below each
   drawing, so that the tariff of the hour is what moves.
5. **The scan for names found two things in the first archive.** A new test listed mapping products by name to
   prove that none is used, and one of those names also occurs in the working brief; and the drawing code used a
   constant whose two letters the brief uses as a name. The test now looks for what a map would need (tiles,
   coordinates) instead of for products, the constant is written another way, and the archive was built again.

### What this does not settle

- **Not tested:** any other browser, a touch screen, a screen reader, a high-contrast setting, printing.
- **Not executed:** anything in Fabric, as before. The line view has no item there, by decision: the core
  installation should run once on a tenant before anything is added to it.
- The two things a first installation is most likely to need a hand with are unchanged and still done by hand:
  the SQL analytics endpoint listing the tables, and a first refresh of the semantic model
  (`docs/04-technical-architecture.md`, section 11, R3 and R4).

## Version 2.0.1 · 2 December 2026 · the same machine

One correction to the runner and to three documents, found while the technical architecture was being written.
Nothing was run in a tenant.

| | Version 2.0.0 | Version 2.0.1 |
|---|---|---|
| The Plan item and its region | The runner carried a list of fourteen regions where the Plan item was said to be unavailable, among them East US, East US 2 and South Central US, and **blocked `p3.plan`** on a capacity in any of them. `docs/34` and `docs/24` repeated the list "as read on 1 December 2026" | **The list was stale.** Microsoft's Plan regions page, fetched on 2 December 2026 and last updated on 31 August 2026, says planning is available in all Fabric supported regions; a search engine's copy of the same page still shows the old list. The runner now keeps no list and blocks no region: where the item cannot be created, Fabric says so and the step reports its words. The documents say what was read, and when |

Nothing else changed. The library's code version is still `scenario-lab-code-2.0.0`; the tables, the measures, the
views and the review packets are those of 2.0.0. The five notebooks differ only in the version they print.

| # | What | Result |
|---|---|---|
| 1 | The clean-copy path of entries 1 to 7 and 9 to 13 below, on Python 3.13.18 with numpy 2.5.3 and again on Python 3.11.18 with numpy 1.26.4 | `Verified` on both; 123 tests, OK, on both; 164 generated files, 0 differ; package `a76c83f2bb128c3f`; the rehearsal with every option ends `demo-ready`, with `p3.plan` done |
| 2 | A test that the runner holds no list of regions | Part of the 123 |
| 3 | The archive itself, extracted into an empty folder | `Verified`; 123 tests, OK. The scan for names: nothing found |

What this does not settle: whether a Plan item can be created on any particular capacity. Nobody has tried.

## Version 2.0.0 · 2 December 2026 · author's machine (Linux, no tenant, no sign-in)

### What changed from version 1.0.0

Version 1.0.0 was handed over on 2 December. The same day the brief was revised, and the lab was rebuilt on it.

| | Version 1.0.0 | Version 2.0.0 |
|---|---|---|
| The claim | Screening in front of a solver | **A shortlist, not a faster single run.** One steady-state case can be quick; the bottleneck is many comparable options |
| What is predicted | Pressures at stations, and temperature | The **signed drop on a directed segment** (upstream minus downstream, kPa of differential) and the temperature at its outlet. No absolute or gauge pressure is reconstructed, scored or charted |
| Cost | Electricity and DRA for each case | One **interval ledger** of volume, kWh and DRA litres, known before anything is simulated and priced once, whichever estimator or replay judged the case |
| Statuses | eligible, flagged, disqualified | eligible, flagged, **rejected**. A replay outside a criterion rejects, one touching it flags, a missing or mismatched one flags. Nothing clears a flag |
| Margins | Margins to study bands at stations | **Two, never combined**: drop headroom in kPa and temperature headroom in °C, each on a directed segment. A higher-margin alternative names what it gains and what it gives up |
| Evidence | Screened and reference-checked; solver-checked and engineer-reviewed "not performed" | The same ladder. What a replay found (inside, touching, outside) now reaches the status, and never upgrades it |
| Scope | Implicit | **Four jobs** named: thermal calibration (optional illustration), steady-state idea comparison (the lab), transient studies (outside), routine batch planning (a distinct job) |
| Something that plays | An optional playback through an eventstream into an Eventhouse | **Retired.** No Eventhouse, no eventstream, no source, no client package. An optional **thermal illustration** reads an invented file from disk. Three disabled event templates remain as a pattern on paper |
| Imports | One adapter, two paths | **Two file contracts**, each with **five unknowns** (permission, licensing, execution, interface, data handling). A file contract grants none |
| Timing | Step timings of the run | A **panel** of five stages: start and stop events, batch size and basis, whether a person's work was observed. Two stages say "not measured" |
| Handoff | Tables and views | Also a **review packet** for each study: shortlist, exclusions, assumptions, evidence, open questions |
| Report | Four pages | Six: an executive comparison, an **engineering drill-through**, model, timing. No relationship lets a profile row repeat a ledger total |
| Ontology, agent | 18 entity types, 22 relationships; 13 questions | 22 entity types, 25 relationships; 17 questions, five of them there to be declined |
| Where it may go | Not stated | **Internal working material.** Rehearsing it locally authorizes nothing |

### What was run

| # | What | Command | Result |
|---|---|---|---|
| 1 | The local lab from nothing, Python 3.13.18, numpy 2.5.3, in a clean copy of the repository | `python lab.py clean && python lab.py run` | 87 scenario families, 1,836 reference cases, 9 studies of 72 candidates. 7 shortlists, 2 with no feasible shortlist. The run's own 26 checks pass, and its measures match `fabric/expected-measures.json` |
| 2 | Repeatability | a second run into `out2`, files compared | 44 of the 47 tables are byte-identical. The three that differ hold measured times: `run_timing`, `timing_stage`, `study_summary` |
| 3 | The optional thermal illustration | `python lab.py thermal`, `python lab.py verify` | Four tables; factor fitted at 1.34; RMSE on the replay families 1.80 to 0.34 °C; every row labelled; measures match. The other 47 tables unchanged |
| 4 | The tests | `python -m unittest discover -s tests` | 123 tests, OK, about 50 s: 74 for the lab, 49 for the package, the runner and the documents |
| 5 | **Everything above again on Python 3.11.18 with numpy 1.26.4** (the pairing of Fabric Runtime 1.3) | the same commands in a second environment | `Verified`; 123 tests, OK. 37 of the 44 reproducible tables are byte-identical with run 1; 7 differ in the last digits of model outputs and verify within tolerance |
| 6 | Syntax floor | `python tools/check_python_floor.py` | 43 files, 0 places that Python 3.10 or 3.11 would refuse |
| 7 | The package | `python tools/build_fabric.py --check`, `python tools/package_check.py` | 164 generated files, 0 differ. The package is whole. The fixtures are what `tools/make_fixtures.py` writes |
| 8 | **The report against Microsoft's published PBIR JSON schemas** (as fetched from `microsoft/json-schemas` on 1 December) | a `jsonschema` validation with the schemas resolved locally | 48 files validated, 0 problems, the drill-through page among them. Schema-valid is not the same as opened: see below |
| 9 | The notebooks' own cells, off Fabric | the rehearsal, which runs them through `tools/deployer/offline_notebook.py` | 01, 02, 03 write 47 tables; 90 passes with no difference; 10 passes with the label on every row |
| 10 | The runner, rehearsed, core and report | `plan --new --offline`, `apply` | `demo-ready`. A second apply shows only `done` |
| 11 | The runner, rehearsed, with the three previews and the thermal illustration | `plan` and `apply` with every option | Stopped at `p3.tenant-settings` (exit 3); with `--confirm` it completed: ontology with 22 entity types and 25 relationships, data agent published and read-only, Plan item, `p4.gate` passed |
| 12 | What a teardown would list | `reset-preview --offline` | 16 items: 13 from the manifest, 3 that Fabric would make beside them. No Eventhouse, no KQL database, no eventstream. Removes nothing |
| 13 | Refusals | a wrong digest by hand; by the tests: changed options, a hand-edited package file, a template that was switched on, a deployment of another repository, a rehearsal continued without `--offline`, a job whose start is unknown | Each refused or blocked; nothing changed |
| 14 | The two views | rendered in a headless Chrome, light and dark, with and without the thermal section | No console errors, no network requests. Looked at: the question card and tiles, both planner charts, the scorecards, the shortlist, the timing panel, the error charts, the four case overlays, the thermal section |
| 15 | The chart palette | the validator of the charting guidance, light and dark | All checks pass. One contrast warning for the second colour on the light surface; every chart carries direct labels and a table of the same numbers |
| 16 | Names | a scan of every file for names of people, organizations, places and outside products, from a script kept outside the repository | Nothing found. The list of words searched for is not in the repository |
| 17 | **The archive itself** | extracted into an empty folder; `python lab.py run`; `python -m unittest discover -s tests` | `Verified`; 123 tests, OK |

Not run, because it needs a tenant and a decision that is not the author's: every item of section C of
`docs/20-verification-checklist.md`.

Not run, because no tool for it was available: a TMDL validation of the semantic model and of the ontology;
opening the Power BI project in Power BI Desktop. **The drill-through has never been exercised.**

Not run, because no machine for it was available: anything on native Windows.

### Numbers of record for the shipped configuration (seed 20261216)

| | |
|---|---|
| Casebook, model, package | `cb-1d36342830df`, `mv-2d22e0a92a27`, package `89eec424b1568926` |
| Held-out error, test (13 families, 270 cases): surrogate / baseline | segment drop 42.6 / 248.2 kPa · outlet temperature 0.132 / 1.503 °C |
| Bias (prediction minus reference), test | −3.8 kPa · −0.028 °C |
| Error band coverage (nominal 90 %): test overall, **test winter**, never-trained season and load | drop 94.3 % · **79.4 %** · 71.2 %; temperature 88.2 % · **71.8 %** · 65.6 % |
| Screen on 270 held-out cases | 98 eligible (0 outside a criterion in reference data), 56 flagged, 116 rejected (0 inside every criterion). A point prediction alone: 140 made eligible, 6 of them outside |
| Summer study | 54 eligible, 0 flagged, 18 rejected. Reference plan `PM-C_DRA-1_DP-FLAT` eligible at 16,567 CU; lowest `PM-A_DRA-1_DP-NIGHT` 15,329 CU |
| Tariff alone, on the reference plan | +4,001 CU; kWh, litres, drops and temperatures unchanged |
| Winter study | 15 eligible, 20 flagged, 37 rejected. Reference plan rejected (281 kPa beyond the allowance on SEG-2). Lowest `PM-A_DRA-2_DP-FLAT` 21,221 CU; higher margin `PM-A_DRA-3_DP-FLAT` 22,107 CU: gains 201 kPa of drop headroom, gives up 0.4 °C of temperature headroom |
| Summer to winter, lowest eligible cost | +5,892 CU: tariff +3,537, conditions +2,199, both together beyond the two +156 |
| Replays | 37 asked for, 34 matched, 1 missing, 2 mismatched; 23 confirm, 0 contradict; of flagged cases replayed, 1 inside (still flagged), 10 outside (rejected) |
| Evidence ladder | 614 screened, 34 reference-checked against the stand-in. Solver-checked: not performed. Engineer-reviewed: not performed |
| Thermal illustration | factor 1.34 (the file was invented with 1.3); RMSE on calibration-only families 1.80 to 0.35 °C, on replay families 1.80 to 0.34 °C |

### Findings, carried forward

| # | Finding | Where it is said |
|---|---|---|
| F1 | **The winter error band under-covers**: 79 % of drops and 72 % of temperatures on winter test families, for a band calibrated for 90 % on four winter families | The engineering view, `model_metric`, `docs/22`, the presenter script |
| F2 | In the winter study the replays of the two shortlisted plans stay inside every criterion and outside the band for much of the profile (52 % and 33 % of values inside) | The engineering view, `case_evidence`, `docs/22`, the presenter script |
| F3 | No false-feasible case in 98 does not make the rate zero. Cases of one family move together, so the sample is smaller than it looks | `docs/22` |
| F4 | The engineering drill-through is schema-valid and has never been opened in Power BI | `docs/31`, with the two-minute way to rebuild it |
| F5 | Nothing has been installed or verified in a tenant | Everywhere |

## Version 1.0.0 · 1 and 2 December 2026 · the same machine (history)

Version 1.0.0 was built on 1 December and handed over on 2 December after its own checks on the same two Python
and numpy pairings: its lab verified, its 88 tests passed, its 140 generated files matched the build, its 35
report files validated against the PBIR schemas, and its runner completed an offline rehearsal with every option.
Nothing of it was deployed anywhere.

Its numbers of record are not repeated here. Version 1 modeled pressures at stations, which version 2 does not
do, and its optional playback path was retired. Four small fixes made on 2 December before that handover are
still in the code:

| What | Now |
|---|---|
| `python lab.py story` with its output piped to a program that stops reading early | Ends quietly |
| The runner's check that no other apply is running | It asks about the process on every platform and never signals it; a test starts a process, asks, and finds it still running |
| Line ends and encodings | `.gitattributes` keeps LF; the build normalises line ends; every file is read and written as UTF-8 |
| The Azure CLI on Windows | Looked up by its full path. **Not tested**: no Windows machine was available. On Windows, use WSL |

## Next entry

An authorized installation, if one is decided. Record: date, tenant region, capacity SKU, the command lines, what
each of C1 to C15 showed, and every finding as a numbered entry.
