# Pilot handoff

Internal working material. This is a handoff, not a sale. The lab shows a way of working on invented data. It is
not evidence that a screen would work for any real line, and it starts nothing: a pilot is a separate piece of
work with its own approvals.

Keep the build and its outputs internal. Being able to rehearse the lab on a laptop is not an authorization to
publish it, to share it, to connect it to a tenant or to operate equipment.

## The decision a pilot would inform

Whether screening many comparable options first, and sending an engineer a shortlist with reasons, is worth doing
for one kind of recurring study: seasonal comparisons with a fixed delivery promise. Not whether a model can
replace a solver. Not whether a single case can be run faster.

## Who decides what

| | Decides |
|---|---|
| **Planning** | Which comparable studies: the same line, the same kind of delivery promise, the seasons and loads that matter |
| **Finance** | The cost basis: which tariff, which DRA price, what is in and what is out. The lab's basis is a list of what to settle, not an answer |
| **A qualified engineer** | Which cases go to a solver, which approved solver, and the evaluation criteria a case must meet. Nobody else can, and nothing in this lab does |
| **Whoever owns the data, the solver and the tenant** | Whether any of the three may be used at all. Each is its own approval |

## What a pilot would compare

Against the **same manual and reference workflow** that is used today, for the same studies. A comparison with a
workflow that nobody runs proves nothing.

| Measure | On today's workflow | On the screen | Why |
|---|---|---|---|
| Cases evaluated | How many options a study looks at | How many it screens, and how many it sends on | What a screen is for is looking at more comparable options |
| Shortlist agreement | What the engineer chose | What the screen shortlisted | Does the shortlist contain what the solver-and-engineer workflow would have chosen? |
| False-feasible cases | — | Cases the screen made eligible that an approved solver puts outside a criterion | The number that decides whether a screen is usable at all |
| False rejections | — | Good plans the screen threw away | The price of caution |
| Modeled cost differences | The cost of the chosen plan, on the agreed basis | The same, from the screen's ledger | On one basis, for one delivery promise. A difference of modeled costs, not a saving |
| Elapsed time | From a fixed brief to a shortlist, and from there to a signoff | The same two, recorded apart | **Time to a shortlist and time to an eventual signoff are separate.** A quick shortlist signs nothing off |

Record start and stop events for every stage, and whether a person's work was observed. A stage that nobody timed
says "not measured"; it is not filled in with an estimate, and no imagined human time is added to a measured one.

### What the lab's own numbers are, and are not

Measured locally, on invented data, against the stand-in generator. They show what the table above looks like
when it is filled in. They are not a forecast of a pilot.

| Measure | In the lab |
|---|---|
| Cases evaluated | 648 candidates in 9 studies, 72 for each study |
| Sent on for a replay | 37 asked for; 34 matched, 1 missing, 2 mismatched |
| False-feasible on held-out data | 0 of 98 made eligible. A point prediction alone would have made 6 such cases eligible |
| False rejections on held-out data | 0 of 116 rejected |
| Modeled cost difference, winter study | The higher-margin alternative costs 886 CU more for one study day than the lowest-cost eligible plan: 13,252 kWh less, 1,536 L of DRA more |
| Elapsed time | Computation only: about 15 ms for each study. With people in it: not measured. Signoff: not measured |

## Before any file is imported: five unknowns, twice

The lab has two read-only file contracts: one for precomputed reference simulations, one for the predictions of
an existing single-line model. Both report "unavailable". **A file contract grants nothing.** For each import,
five things are separate and each is unknown until somebody who can answer has answered:

| Unknown | The question |
|---|---|
| Permission | May the export be obtained, and used for this purpose? |
| Licensing | Does the licence of what produces it allow batch use, parallel use, use in a cloud? |
| Execution | Where does it run, who runs it, how many cases at a time, on what compute? |
| Interface | What interface and format are supported? No API and no automation is assumed |
| Data handling | Where may the file be stored, who may access it, how long may it be kept? |

The table `import_unknown` holds the ten rows, all "unknown". A pilot plan answers them in writing before the first
file exists. The layouts are in `scenario_lab/adapters.py`; they are this lab's own and are not a claim about any
tool's export.

## What changes between this lab and a pilot

| In the lab | In a pilot |
|---|---|
| A stand-in generator | An approved solver's results for the cases an engineer chose, read through the reference-export contract or its successor |
| One invented line | One real line, under its owner's data rules |
| Illustrative study criteria | Evaluation criteria set by the engineer |
| "Reference-checked" against the stand-in | The two rungs this lab never climbs: solver-checked and engineer-reviewed, each recorded for the exact case |
| A ridge regression trained on its own simulation data | Whatever model the evidence supports, possibly an existing one, read through the model-predictions contract and judged by the same screen. Nothing here assumes that such a model transfers to another line |
| An error band from ten calibration families | A band calibrated on enough families for each season, checked for coverage where it matters most |
| Invented observations in an optional illustration | Thermal calibration against real observations is a different job with its own data approval. It is not part of this pilot unless somebody decides so |
| Batch, from files | Batch, from files. No stream is needed for this question |

## Questions to settle before a pilot is scoped

- Which studies are done today in one season only, and what would it cost to be wrong in another?
- What does one study consume today: solver runs, engineer hours, calendar time? Who measures it?
- What is today's rule for "this case needs a full study"? The screen has to beat that rule, not a strawman.
- Which of the four jobs is the pilot about? The lab covers steady-state idea comparison. Thermal calibration,
  transient studies and routine batch planning are other jobs, and one tool that serves one need not serve another.
- Where does solver output live, in what form, and who may authorize reading it? (The five unknowns.)
- Which platform holds the data and the model today? This package assumes none: the lab is a library with two
  stores, and the Fabric items sit on Delta tables that other engines can read.
- What would make an engineer distrust a screen for good? Build the evaluation around that.

## Separate approvals

Real data access, solver studies and cloud work each need their own approval, and none of them is implied by this
repository or by a workshop. A local rehearsal of the lab needs none of the three.

## If an authorized installation is decided

Nothing in `fabric/` or in the runner has been executed on a tenant. A first apply would find things. If the owner
of a tenant decides to try it, this is the order, and each finding becomes a numbered entry in
`docs/25-validation-log.md` with what was run, what Fabric answered, and the region.

| Step | Run | Watch for |
|---|---|---|
| 1 | `python lab.py run` and the tests on the workstation | `Verified`, `OK`. If these fail, stop: the package is not what was shipped |
| 2 | The offline rehearsal, all options | `demo-ready`. Gets you used to the runner's words before anything is at stake |
| 3 | `python tools/deploy.py preflight` | Your capacity in the list |
| 4 | `plan --new --capacity NAME --up-to core`, then `apply` | **The likeliest first finding is in `p1.environment`, `p1.notebooks` or `p1.run`**: whether Fabric takes the wheel and publishes it, how it takes the notebook definition with its Lakehouse and environment bindings, and whether the pipeline's `TridentNotebook` activities start in a session that has the library. Then `p1.gate`: does `SparkStore` write what notebook 90 can read |
| 5 | `plan` and `apply` without `--up-to` | `p2.sql-sync`: does the endpoint answer with a table list. `p2.semantic-model`: TMDL that no validator has seen. `p2.model-refresh`: the runner's one call to Power BI. `p2.report`: PBIR that is schema-valid and has never been imported |
| 6 | Open the report | Six pages with data. An empty page is a finding about field references, not about the data. Then the drill-through to the engineering evidence |
| 7 | `--allow-preview ontology`, alone | Tenant settings first. Then `p3.ontology`: the definition leans on annotations that Microsoft's sample uses and its reference does not describe |
| 8 | `--allow-preview data-agent` | Whether the staging calls and the ontology attachment behave as in the sample. Then ask the question bank |
| 9 | `--allow-preview plan` | Whether Fabric creates the item on your capacity. Then build the sheet by hand (`docs/34-manual-plan.md`) and run `python tools/read_item_definition.py Plan` |
| 10 | `--enable-thermal-illustration` | `p4.run` and `p4.gate`: four tables, the label on every row |

Take the previews one at a time. A failure in one must not hide the next.

What to keep for each finding: the command line and the last 30 lines the runner printed (it has already removed
tokens and keys); `.deploy/<suffix>/state.json` (the checkpoint; it holds no secret); the region of the capacity
and the date; for a definition that Fabric refused, the request ID in the runner's message; and for an item you
fixed by hand, `python tools/read_item_definition.py Plan` (or `DataAgent`, `Ontology`) and the folder it wrote.

Every phase after the first has a manual guide (`docs/31` to `35`), and none of them is needed for the story:
the three local views tell all ten minutes of it from a laptop, with no tenant at all.
