# Architecture

Internal working material. One library, three jobs, two places to run them. The same code builds the casebook,
trains and screens on a laptop and inside Fabric notebooks. Only the store differs: CSV files on the laptop, Delta
tables in the Lakehouse. The Fabric side is authored and **has not been executed**.

## The question, and the shape of the answer

```mermaid
flowchart LR
    Q["Can a good summer plan<br/>still work in winter?"] --> H["Hold fixed:<br/>same volume, same time"]
    H --> C["Change: season, tariff"]
    C --> S["Screen 72 comparable plans<br/>for each study"]
    S --> E["eligible"]
    S --> F["flagged:<br/>needs review"]
    S --> D["rejected:<br/>with a reason"]
    E --> R["Rank by total variable cost.<br/>Ties are ties."]
    R --> L["Shortlist to review:<br/>lowest cost, higher margin,<br/>and what each trades"]
    F --> L
    L --> X["Which cases a qualified engineer<br/>would choose for an approved solver check"]
```

The design is for a shortlist, not for a faster single run. One steady-state case can be quick; the bottleneck is
many comparable options. The planner's decision comes first, the engineering evidence one level deeper.

## The four jobs

| Job | Place | In this lab |
|---|---|---|
| Recurring thermal calibration against observations | Optional illustration | `scenario_lab/thermal.py`, off by default. Invented, noisy offline observations only. Never field validation |
| Steady-state idea comparison | **The lab** | Everything below |
| Specialist detailed transient studies | Outside | Not modeled |
| Routine batch or operating-plan comparison | A distinct planning job | Abstract plan alternatives are compared. No batch scheduling, no dispatch, no simulated live operation |

## Two predicted quantities, and one that never appears

| Quantity | Where | Unit | Orientation |
|---|---|---|---|
| Temperature | at the outlet of a directed segment | degrees C | at the outlet |
| Signed pressure drop | on a directed segment | kPa, differential | upstream minus downstream |

The line has four directed segments: `SEG-1` from `ST-01` to `ST-02`, on to `ST-03`, `ST-04` and the delivery point
`DP-01`. **No absolute or gauge pressure at a station is generated, stored, reconstructed, scored or drawn.** A
difference between two points cannot say what the pressure at either of them is, and no criterion in the lab is an
absolute limit.

## The local lab

```mermaid
flowchart TB
    cfg["config/lab.json<br/>assumptions + seed"] --> J1
    subgraph J1["Job 1: casebook"]
        cb["Scenario families,<br/>whole families to partitions first"] --> led["Interval ledger:<br/>m3, kWh, litres<br/>from assumptions and plan choices"]
        cb --> gen["Stand-in generator (NOT a solver):<br/>segment drop and outlet temperature"]
    end
    J1 -->|ledger and reference profiles, stored| J2
    subgraph J2["Job 2: train and evaluate, against simulation"]
        fit["Baseline + ridge surrogate<br/>fitted on training families"] --> band["Empirical error band<br/>from calibration residuals"]
        band --> held["Held-out error: unseen families,<br/>and an unseen season and load"]
    end
    J2 -->|model version, band, coverage| J3
    subgraph J3["Job 3: screen and shortlist"]
        price["Price once from the stored ledger"] --> pred["Predict both quantities<br/>for every candidate"]
        pred --> scr["Screen the whole profile:<br/>availability, delivery,<br/>temperature band, drop allowance"]
        scr --> rank["Rank eligible; report ties;<br/>name margin gained and traded"]
        rank --> replay["Replay what the shortlist asks for;<br/>a status only gets worse"]
        replay --> again["Rank again on the final statuses"]
    end
    J3 --> views["planner.html, engineering.html, line.html,<br/>a review packet for each study"]
    J3 --> verify["Verification against<br/>expected measures"]
```

| Piece | File | What it is |
|---|---|---|
| Configuration | `config/lab.json` | Every assumption: the line, its directed segments, the stand-in's constants, the ledger's own planning constants, the study criteria, seasons, tariffs, plan options, studies, tolerances, the seed |
| Casebook | `scenario_lab/casebook.py` | 87 scenario families: 80 drawn from the seed, 7 written out for the studies |
| Stand-in | `scenario_lab/physics.py` | A seeded, physically inspired generator of segment drops and outlet temperatures, in independent steady-state slices. **Not a hydraulic solver** |
| Ledger | `scenario_lab/ledger.py` | Delivered m3, kWh and DRA litres for each case and interval, from pre-study assumptions and plan choices. Available at scoring time; reads no reference output and no prediction |
| Accounting | `scenario_lab/accounting.py` | One pricing path from the ledger to CU, for the baseline, the surrogate and every replay alike |
| Features | `scenario_lab/features.py` | Only what is known before a study runs. No identifier, no reference output |
| Models | `scenario_lab/models.py` | A lookup of training means (baseline); a ridge regression in closed form (surrogate); the error band |
| Screen | `scenario_lab/screening.py` | Status, reason, coverage, and the two headrooms over the whole profile, each with its segment and interval |
| Ranking | `scenario_lab/ranking.py` | Eligible candidates by cost; ties; the higher-margin alternative with the margin gained and traded; what to replay |
| Evidence | `scenario_lab/evidence.py` | The ladder; how a replay is matched or refused |
| File contracts | `scenario_lab/adapters.py` | Two separate read-only contracts for files that do not exist yet; five unknowns for each |
| Thermal illustration | `scenario_lab/thermal.py` | Optional and separate. Reads an invented file from disk |
| Contracts | `scenario_lab/contracts.py` | Every table: grain, key, columns, types, units, orientation, evidence class. One definition for CSV, Delta, the model, the ontology and the dictionary |
| Stores | `scenario_lab/store.py` | CSV on a laptop; Delta in a Lakehouse |
| Views | `scenario_lab/views.py`, `scenario_lab/assets/` | Three single-file pages and a review packet for each study, drawn from the tables and from nothing else |
| Line view | `scenario_lab/lineview.py` | What the third page draws: the class of every point for each quantity by the screen's comparisons, the units of every station, and which candidates carry no class. `docs/05-line-view.md` |

### Why the ledger is separate from the profiles

Cost has to be the same number whichever estimator screened a plan and whether or not it was replayed. So cost
never comes from a predicted or a replayed profile. It comes from a ledger that is worked out before anything is
simulated, with planning constants of its own, and is stored by job 1. Job 3 reads it back and prices it once.

A ledger row is one case and one interval. A profile row is one case, one interval and one segment. A profile table
is never summed to get a volume, an energy or a cost, and in the semantic model no relationship joins a profile
table to a cost table.

### How a candidate gets its status

1. **Availability**: a plan that needs a pump unit which a planned unavailability takes away is rejected. The
   unavailability is a study input, not a maintenance prediction.
2. **Delivery**: the ledger's interval deliveries are summed and compared with the target, within a declared
   tolerance. A shortfall is rejected and has no cost per m3.
3. **Study criteria, over the whole profile**: a temperature study band with two edges, and a segment-drop study
   allowance. The prediction with its error band wholly beyond an edge, inside coverage: rejected. The band
   touching or crossing an edge: flagged.
4. **Coverage**: inputs outside what the model was trained on are flagged whatever the prediction says.
5. **Replay**: outside a criterion fails, touching flags, missing or mismatched flags. Nothing clears a flag.

A point prediction cannot clear a flag. A status can only get worse through evidence.

## The evidence ladder

```mermaid
flowchart LR
    A["screened<br/><i>every candidate; names its<br/>estimator and version</i>"] --> B["reference-checked<br/><i>a matched replay was compared;<br/>its source class is named</i>"]
    B -.-> C["solver-checked<br/><b>not performed</b>"]
    C -.-> D["engineer-reviewed<br/><b>not performed</b>"]
```

The lab stops at the second rung, and the replay on that rung comes from the stand-in generator, which is named
beside every result as `synthetic_stand_in`. No generated shortlist is a human review, a signoff or an operating
recommendation.

## The Fabric package

```mermaid
flowchart TB
    subgraph WS["Workspace PipelineScenarioLab-&lt;suffix&gt;"]
        direction TB
        subgraph P1["Phase 1: core"]
            ENV["Environment ScenarioLabEnv<br/>the library as a wheel"] -.->|attached to every notebook| N1
            PL["Pipeline pl_scenario_lab_batch"] --> N1["01 ingest casebook"] --> N2["02 train and evaluate"] --> N3["03 screen and shortlist"]
            N2 -.->|mirror, read by nothing| ML["MLflow in the workspace:<br/>one experiment, one registered model"]
            N1 & N2 & N3 --> LH[("Lakehouse ScenarioLabLH<br/>47 Delta tables")]
            N90["90 verify install"] --> LH
        end
        subgraph P2["Phase 2: report"]
            LH --> SM["Semantic model 'Scenario Lab'<br/>Direct Lake"] --> RP["Report: Decision, Scorecards, Cost,<br/>Engineering evidence (drill-through),<br/>Model and data, Timing and checks"]
        end
        subgraph P3["Phase 3: Fabric IQ, previews, opt-in"]
            LH --> ON["Ontology<br/>22 entity types, 25 relationships"]
            SM --> AG["Data agent, read-only"]
            ON --> AG
            SM --> PN["Plan item: cost plan"]
        end
        subgraph P4["Phase 4: thermal illustration, opt-in"]
            PT["Pipeline pl_thermal_illustration"] --> N10["10 thermal illustration"]
            N10 -->|stages, then reads from disk| FL[/"Lakehouse Files:<br/>invented_offline_observations.csv"/]
            N10 --> TH[("4 thermal_* tables,<br/>label on every row")]
        end
    end
    RUN["tools/deploy.py<br/>on a workstation"] -.->|Fabric REST API; not executed| WS
```

- The notebooks import the lab's library from the environment they are attached to, where it is published as a
  wheel built from this repository. A notebook holds its own few cells and nothing encoded: each step is one call
  into the library and prints what it did, and the first code cell stops if the package in the session is not the
  build the notebook was written for. Importing a notebook runs nothing. No notebook reaches a stream, a source or
  the network. The last cell of the training notebook writes one run and one registered model to the workspace's
  own MLflow, as a mirror that nothing in the lab reads back.
- The semantic model reads the Lakehouse tables in Direct Lake mode. Its measures say what they are not: the cost
  difference is "modeled", the solver and engineer checks are "not performed". The two headrooms are separate
  measures in separate units.
- The report's **Engineering evidence** page is a drill-through target bound to a study and a plan. It overlays
  the predicted drop, its band, the replay and the study allowance in one chart, and the same for temperature in
  another. Each chart has one axis and one unit.
- The ontology gives the tables meaning that a query can follow: a segment *leaves* one station and *reaches* the
  next; a criterion *applies on* a segment; a screening result *has its least drop headroom on* a segment; a ledger
  cost *is the ledger cost of* a candidate; an import unknown *is unknown about* a file contract.
- The data agent is read-only and is told, in its instructions, what it must never say.
- The Plan item holds the cost plan. What is typed into its sheet is kept in the Plan item's own SQL database and
  holds planning inputs only. Nothing reads it back into screening, and nothing points at operations.
- The thermal tables are in the Lakehouse only. They are not in the semantic model, the report, the ontology or the
  data agent.

## No stream

No stream is needed for the workshop, and none exists. The package deploys no Eventhouse and no eventstream, and
connects no source. `fabric/realtime/` holds three disabled templates and a note, kept as a pattern on paper: an
invented event schema, an Eventhouse script whose every command is commented out, and an eventstream definition
with `"enabled": false`, no source and nothing filled in. The runner has no step and no option for them, and the
package check fails if one of them is switched on. `docs/37-event-templates-disabled.md`.

If something has to be played on screen, it is read from an invented file on disk. That is what the thermal
illustration does.

## What is deliberately absent

No OT and no field data. No live source and no running stream. No production drift detection. No write-back to any
equipment. No recommendation that turns into a control action. No automated approval. No maintenance prediction: a
planned unavailability is a study input and nothing more. No capital investment in the cost comparison. No gas
compressors: the units are liquid pumps. No real name, coordinate, dimension, setting, threshold, tariff or price.
