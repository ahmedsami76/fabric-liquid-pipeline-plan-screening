# Liquid Pipeline Scenario Lab

> **Internal working material.** Keep the build and its outputs internal. Being able to rehearse the lab on a laptop
> is **not** an authorization to publish it, to share it, to connect it to a tenant or to operate equipment. Running
> the deployment runner against a tenant is a separate decision for whoever owns that tenant; this repository does
> not make it. Real data, solver studies and cloud work each need their own approval.

**Can a good summer plan still work in winter?**

A demo for Microsoft Fabric that answers that question for one fictional liquid pipeline. It holds the delivery
promise fixed (the same volume, in the same time), changes the season and the tariff, and shows what happens to
electricity, drag-reducing agent (DRA), modeled cost and two engineering margins.

A single steady-state case can be quick to run. The bottleneck this lab is about is **many comparable options**: it
screens them and gives an engineer a **shortlist to review**, with reasons to accept, question or reject each
candidate for study. The planner's decision comes first: *which of these plans keeps the same delivery promise at a
defensible modeled cost, and which options deserve scarce engineering study time?* The engineering evidence is one
level deeper. A shortlist made here is not a human review, not a signoff and not an operating recommendation.

Everything in it is synthetic. One invented line, ordinal stations, directed segments, abstract plan choices,
illustrative study criteria, a fictional currency. There is no real topology, limit, tariff, price or name anywhere
in the repository.

| | |
|---|---|
| Runs on a laptop | `python lab.py run` builds the casebook, trains, screens and draws three views in a few seconds. Python 3.10 or later and numpy. No network. |
| Rehearses a deployment on a laptop | `python tools/deploy.py plan --new --offline`, then the `apply` line it prints. A stand-in workspace; the notebooks' own code runs. No network. |
| Fabric package, authored and **not executed** | `fabric/`: notebooks, pipelines, Lakehouse tables, semantic model and report, ontology, data agent, Plan. The runner and the manual guides install it when somebody who may decide that has decided it. |

## What is in the box

- **A local lab** (`scenario_lab/`, `lab.py`): a seeded casebook; a physically inspired stand-in generator of
  reference data; an interval ledger of delivered volume, electricity and DRA that is priced once; a baseline and a
  regression surrogate; an empirical error band; a screen that sorts candidates into eligible, flagged and rejected,
  each with a reason; a ranking that reports ties as ties and names what a higher-margin alternative gains and gives
  up; an evidence ladder that stops where the evidence stops; and a review packet for each study.
- **Three local views** (`out/views/`), each a single file that needs no connection: one for the planner and the
  finance partner, one for the engineer who checks the evidence, and a **line view** that draws the invented line
  as a schematic in three dimensions, with one plan under two studies: the pump units it runs, and every directed
  segment marked by how its prediction stands against a study criterion. `docs/05-line-view.md`.
- **A Fabric package** (`fabric/`): five notebooks, two pipelines, the Lakehouse table definitions, a Direct Lake
  semantic model and a six-page report as a Power BI project with an engineering drill-through, an ontology and a
  read-only data agent (previews), and a Plan item for the cost plan (preview).
- **A deployment runner** (`tools/deploy.py`): `preflight`, `plan`, `apply`, `status`, `reset-preview`. It shows a
  plan, runs only the plan you approved, looks before it acts, and can be run again after any stop.
- **Documents** (`docs/`): a one-page business brief, a ten-minute presenter script, the data dictionary, manual
  installation guides, a verification checklist, and a plain account of what has and has not been tested.

## What it predicts, and what it never does

Two quantities, and no others: the **temperature at the outlet of a directed segment** (degrees C), and the
**signed pressure drop on a directed segment**, upstream minus downstream, in kPa of differential. The lab does not
reconstruct, score, chart or draw a conclusion about an absolute or gauge pressure at any station. A difference
between two points cannot say what the pressure at either of them is.

Each candidate has two headrooms to illustrative study criteria: the least distance to either edge of a temperature
study band (degrees C), and the smallest study allowance minus signed drop (kPa). They are shown side by side and
are never combined.

## Three commands

```bash
python lab.py run          # the whole lab from the seed, with verification
python lab.py story        # the numbers of the ten-minute story
python -m unittest discover -s tests     # all offline, under a minute
```

Then open `out/views/planner.html`, `out/views/engineering.html` and `out/views/line.html`, and read
`out/exports/review-packet-S04-WINTER-BASE.md`.

## The four jobs, and this lab's place

| Job of a hydraulics team | Place | In this lab |
|---|---|---|
| Recurring thermal calibration against observations | Optional illustration | Off by default. `python lab.py thermal`. Invented, noisy offline observations only. Never field validation. |
| Steady-state idea comparison | **The lab** | Screen comparable seasonal options and give an engineer a shortlist to review. |
| Specialist detailed transient studies | Outside | Not modeled. Independent steady-state slices say nothing about a transient. |
| Routine batch or operating-plan comparison | A distinct planning job | Abstract plan alternatives are compared. No batch is scheduled, no equipment is dispatched, no live operation is simulated. |

## What has been tested, and what has not

| | State |
|---|---|
| The local lab, its tests, its three views, its review packets | **Measured locally** on Python 3.13 with numpy 2.5 and on Python 3.11 with numpy 1.26 (the pairing of Fabric Runtime 1.3). Same measures on both. |
| The line view in a browser | **Looked at** in a headless Chromium only: light and dark, three widths, turned and driven from the keyboard by a script, with no console error and no network request. Not tried in another browser, on a touch screen or with a screen reader. It has no item in the Fabric package. |
| The notebooks' code and the wheel they import | **Run on a laptop**, end to end, with verification passing: through a stand-in for Spark, with the wheel itself unpacked and imported as an environment would install it, and with a recorder in place of MLflow. |
| The Fabric environment, the sync of the SQL analytics endpoint, the refresh of the semantic model, MLflow in Fabric | **Not executed.** Written against Microsoft's reference as read on 2 December 2026, and rehearsed against the stand-in, failures included. |
| The runner's logic | **Rehearsed offline** against a strict stand-in workspace, every phase. |
| The report files | **Validated** against Microsoft's published PBIR JSON schemas, the drill-through page included. Not opened in Power BI. |
| Anything in a Fabric tenant | **Not executed.** No workspace has been created, nothing has been imported, no preview feature has been called. Cloud installation and verification are for an authorized installation. |
| The operating system | **Linux only.** The sister demo's pilot ran under WSL; this repository was hardened for native Windows and not run on it. |

`docs/22-limitations-and-evidence.md` has the full account, part by part. `docs/23-pilot-handoff.md` says what a
pilot would compare and who decides what.

## What this lab will not do

- It is **not a hydraulic solver** and its stand-in generator is not one. Nothing is ever labelled solver-checked
  or engineer-reviewed: both say "not performed", everywhere.
- **No status authorizes an operation.** Eligible means "worth an approved solver study".
- **No stream, no source, no control path.** No Eventhouse and no eventstream is deployed, and no source is
  connected. Three disabled templates under `fabric/realtime/` are kept as a pattern on paper; the runner has no
  step for them. Nothing writes to equipment, proposes an operating action, or approves anything.
- **No savings claims.** "This is modeled energy and chemical spend, not booked savings." Capital investment is
  outside the comparison, and nothing here speaks of a faster signoff.
- **No measured field data.** The stand-in is trained and evaluated against its own simulation data. The only
  "observations" anywhere are the invented ones of the optional thermal illustration, labelled as such on every row.
- The runner **deletes nothing**, changes no tenant setting, creates no capacity, and stores no token, key or
  connection string.

## Where to read next

| You want to | Read |
|---|---|
| Run it now | `docs/00-quick-start.md` |
| Present it | `docs/10-presenter-script.md`, `docs/12-business-brief.md` |
| Show the line itself | `docs/05-line-view.md` |
| Understand how it is built | `docs/01-architecture.md`, `docs/04-technical-architecture.md`, `docs/02-repo-map.md`, `docs/11-data-dictionary.md` |
| Install it, once that is decided | `docs/15-deployment-runner.md`, or by hand from `docs/30-manual-core.md` |
| Check it | `docs/20-verification-checklist.md` |
| Remove it | `docs/21-reset-and-teardown.md` |
| Know its limits | `docs/22-limitations-and-evidence.md`, `docs/24-integration-points-not-verified.md` |
| Plan a pilot | `docs/23-pilot-handoff.md` |
| See what changed, version by version | `docs/25-validation-log.md` |

This repository is a companion to the wind-farm digital twin demo and is independent of it. It reads no file of
that demo and changes none; what the two share is the way their runner behaves. The line view is this lab's own
drawing of its own invented line: no scene of that demo is in it.
