# Technical architecture

**Version 2.2.0 · written 2 December 2026**

> **Internal working material.** Keep the build and its outputs internal. Being able to rehearse the lab on a laptop is not an authorization to publish it, to share it, to connect it to a tenant or to operate equipment. Everything in the lab is synthetic: one fictional line, invented conditions, illustrative study criteria, a fictional currency.

> **State of evidence.** The local lab is measured. The runner is rehearsed offline against a stand-in workspace. **Nothing described in sections 3 to 9 has been executed in a Fabric tenant.** Where this document says what Fabric does, it says what the package was written against, not what was observed. Section 11 lists what a first installation is most likely to find.

> **New in 2.2.0.** The library is a wheel in a Fabric environment, and each notebook is a few cells that can be read and that call the library's steps; nothing encoded travels in a notebook (section 2). The training is mirrored to MLflow, as one run and one registered model that nothing reads back. The runner publishes the environment, asks the SQL analytics endpoint to sync before the semantic model is made, and refreshes the model once after (section 8). **No table, no measure and no number changed:** the expected measures are the file of 2.1.0, byte for byte. Version 2.1.0 added the line view (end of section 6).

## 0. At a glance

The lab answers one question, *can a good summer plan still work in winter?*, by screening 72 comparable plans for each of 9 studies and handing an engineer a shortlist to review. Technically it is one Python library that runs in three places and a package of Fabric item definitions that a runner installs into one workspace.

| Plane | What it is | Where it lives |
|---|---|---|
| Control | A deployment runner: plan, approve, apply. Standard library only; talks to the Fabric REST API, and once each to OneLake and to Power BI, with the signed-in user's tokens | `tools/deploy.py`, `tools/deployer/`, state under `.deploy/` on the workstation |
| Compute | An environment, four notebooks and one pipeline. The environment holds the library as a wheel; each notebook is a few readable cells that call the library's steps, on the Spark driver with numpy | Environment `ScenarioLabEnv`; notebooks `01`, `02`, `03`, `90`; pipeline `pl_scenario_lab_batch` |
| Tracking, a mirror | One MLflow run and one registered model for the line, written by the training notebook's last cell and read by nothing in the lab | Experiment `ScenarioLabTraining`; ML model `ScenarioLabSurrogate-L-01` |
| Data | 47 Delta tables (about 320,000 rows) and a few small files in one Lakehouse | `ScenarioLabLH`: `Tables/` in `dbo`, `Files/scenario_lab/` |
| Serving | A Direct Lake semantic model over the Lakehouse's SQL analytics endpoint, and a six-page report with an engineering drill-through | Semantic model and report `Scenario Lab` |
| Knowledge and planning, opt-in previews | An ontology bound to the tables, a read-only data agent, a Plan item | `ScenarioLabOntology`, `ScenarioLabAgent`, `ScenarioLabPlan` |
| Optional illustration | A thermal adjustment on invented observations, read from a file | Notebook `10`, pipeline `pl_thermal_illustration`, four `thermal_*` tables |
| Local views, no Fabric item | Three self-contained pages drawn from the tables: planner, engineering evidence, and the line view | `out/views/` on the workstation |

Five properties shape everything below:

1. **One library, one definition of every table.** `scenario_lab/contracts.py` declares each table once: grain, key, columns, types, units, orientation, evidence class. The CSV store, the Delta store, the Lakehouse DDL, the semantic model, the ontology and the data dictionary are all generated from it.
2. **Nothing is fetched and nothing encoded travels.** The library is published to the workspace's environment as one wheel, built from the repository without a build tool; no package index is asked for anything. A notebook holds only cells that can be read, and checks the version and a content digest of the installed package before it reads anything. No notebook touches a stream, a source or the network; the training notebook's last cell writes to the workspace's own MLflow.
3. **Cost never comes from a profile.** A ledger of volume, kWh and DRA litres is worked out before anything is simulated and priced once. Profiles (drop and temperature by interval and segment) are never summed, and the semantic model has no relationship through which they could repeat a cost.
4. **Verification is a gate, not a log line.** Notebook `90` takes measures from the Lakehouse tables, compares them with the expected measures that ship in the package, and writes a result file that the runner reads back through OneLake.
5. **One workspace, no source, no stream.** Every item is created inside a workspace the runner made. No Eventhouse, no eventstream, no connection and no gateway exists in the package.

## 1. System context and boundaries

```mermaid
flowchart TB
    subgraph WSTN["Workstation (Linux or WSL)"]
        REPO["Repository 2.2.0<br/>scenario_lab/ · fabric/ · tools/"]
        LAB["lab.py<br/>local run, three views, review packets"]
        RUN["tools/deploy.py<br/>preflight · plan · apply · status · reset-preview"]
        STATE[(".deploy/SUFFIX/<br/>settings, checkpoint, plans")]
        AZ["Azure CLI<br/>your sign-in, its token cache"]
        REPO --- LAB
        REPO --- RUN
        RUN --- STATE
        RUN -->|"asks for a token"| AZ
    end
    ENTRA["Microsoft Entra ID<br/>your user, delegated"]
    AZ -->|"az login"| ENTRA
    subgraph TEN["Fabric tenant"]
        API["Fabric REST API<br/>api.fabric.microsoft.com/v1"]
        OL["OneLake API<br/>onelake.dfs.fabric.microsoft.com"]
        PBI["Power BI REST API<br/>api.powerbi.com"]
        subgraph CAP["An existing capacity, never created or resized"]
            WS["Workspace PipelineScenarioLab-SUFFIX<br/>every item of the package, and nothing else"]
        end
        API --> WS
        OL --> WS
        PBI --> WS
    end
    RUN ==>|"HTTPS, bearer token:<br/>item definitions, job requests"| API
    RUN -.->|"HTTPS, bearer token:<br/>reads one small result file"| OL
    RUN -.->|"HTTPS, bearer token:<br/>one refresh of the semantic model"| PBI
    OUT["Not connected, by design:<br/>sources, historians, OT, streams,<br/>equipment, outside agents, real data"]:::off
    WS ~~~ OUT
    classDef off stroke-dasharray: 5 4
```

*Figure 1. What talks to what. Every line exists in the code; nothing connects to the dashed box.*

| Boundary | What crosses it | What never does |
|---|---|---|
| Workstation to Entra | The Azure CLI's own sign-in. The runner calls `az account show` and `az account get-access-token --resource …` and never sees a password | A service principal, a client secret, a certificate. None is used |
| Workstation to Fabric API | Item definitions (notebooks, pipeline JSON, TMDL, PBIR), the library as one wheel file, job requests, the request to sync the SQL analytics endpoint, read calls. All synthetic | Data files. No table is uploaded: the notebooks generate every row inside the workspace from the seed |
| Workstation to Power BI API | One request to refresh the semantic model, and reads of its refresh history | Anything else. It is the runner's only call outside the Fabric API and OneLake |
| Workstation to OneLake | One `GET` for a small JSON file that notebook `90` wrote (one more with the thermal illustration) | Any write. The runner has no OneLake write call |
| Workspace to anything else | Nothing is sent out. One thing can be asked in: a data agent that is published answers as an MCP server to a caller who holds a Fabric token and permission on the workspace and the agent (section 9) | A source, a stream, a gateway, a shortcut, a connection. No outside client or agent was connected |

Three token audiences are requested, all for the signed-in user: `https://api.fabric.microsoft.com` for the REST API, `https://storage.azure.com` for the OneLake read, and `https://analysis.windows.net/powerbi/api` for the one refresh. Tokens are held in memory, each sent only to its own host, and removed from every line before it is printed or written.

## 2. One library, three hosts

| Host | Entry | Store | Used for |
|---|---|---|---|
| Laptop | `python lab.py run` | `LocalStore`: CSV files under `out/tables/`, files under `out/files/` | Development, the ten-minute story, the three views, the tests. About 4 s of computation |
| Offline rehearsal | `python tools/deploy.py … --offline` | `SparkStore` against a stand-in Spark session that checks column types, in `.deploy/SUFFIX/offline-lakehouse/`. The wheel that the runner sent is unpacked and imported, as an environment would install it; a recorder stands in for MLflow | Proving the runner's logic, the wheel and the notebooks' own cells without a tenant |
| Fabric notebook | Pipeline activity or a job the runner starts | `SparkStore`: Delta tables and the mounted Files area of the default Lakehouse | The installation. **Not executed** |

The library needs Python 3.10 or later and numpy. It was measured on Python 3.13 with numpy 2.5 and on Python 3.11 with numpy 1.26, the pairing of Fabric Runtime 1.3, with the same measures on both.

```mermaid
flowchart LR
    ACT["Pipeline activity, or a job<br/>started by the runner<br/>(RunNotebook with parameters)"] --> SES["Spark session<br/>PySpark kernel,<br/>default Lakehouse attached"]
    ENV["Environment ScenarioLabEnv<br/>scenario_lab as a wheel,<br/>published"] -->|"installed into<br/>the session"| SES
    subgraph NB["A notebook: cells that can be read"]
        direction TB
        C1["Parameters<br/>seed_override · deployment_label ·<br/>mlflow_mirror (notebook 02)"]
        C2["Setup<br/>import scenario_lab · version and content<br/>digest checked · configuration · store"]
        C3["Steps, one cell each<br/>a call into the library,<br/>then a table of what it did"]
        C4["Notebook 02 only: mirror to MLflow<br/>after the model version is written"]
        C1 --> C2 --> C3 -.-> C4
    end
    SES --> NB
    C3 -->|"numpy on the driver"| LIB["scenario_lab<br/>the same code as on the laptop"]
    LIB -->|"SparkStore.write<br/>createDataFrame · saveAsTable<br/>Delta, overwrite"| T[("Lakehouse<br/>Tables")]
    T -->|"SparkStore.read<br/>select · collect"| LIB
    LIB -->|"put_text on the<br/>mounted Files area"| FI[("Lakehouse Files<br/>scenario_lab/")]
    C4 -.->|"one run, one registered model;<br/>read by nothing"| MLF(["MLflow in the workspace"])
```

*Figure 2. Inside one notebook run.*

What matters when it runs in Fabric:

- **Spark is the storage API, not the engine.** All arithmetic is numpy on the driver. Spark is used to write a table (`createDataFrame(rows, schema)` then `write.mode("overwrite").format("delta").option("overwriteSchema", "true").saveAsTable(name)`) and to read one back (`spark.table(name).select(…).collect()`). The largest table has 176,256 rows, so executors and partitioning do not matter here.
- **The default Lakehouse and the environment are bound in the notebook's metadata.** The runner writes `metadata.dependencies.lakehouse` (`default_lakehouse`, `default_lakehouse_name`, `default_lakehouse_workspace_id`) and `metadata.dependencies.environment` (`environmentId`, `workspaceId`) into each notebook before it sends it. `saveAsTable(name)` and the path `/lakehouse/default/Files/scenario_lab` both depend on that binding.
- **The library is a wheel in an environment.** `tools/build_fabric.py` writes `scenario_lab-2.2.0-py3-none-any.whl` without a build tool: stored, sorted, with fixed dates, so that the same sources give the same bytes. It holds the 27 modules of `scenario_lab/` (the one that prepares the line view among them, unused by any notebook) and, inside the package, `config/lab.json`, `fabric/expected-measures.json` and the invented observations file. It asks for numpy and nothing else. The pages' own files under `scenario_lab/assets/` are not in it. The runner publishes it to the environment `ScenarioLabEnv` as a custom library, and every notebook is attached to that environment through `metadata.dependencies.environment`.
- **A notebook checks what it imports.** The setup cell compares the installed package's version and a digest of its content (every module and the three files) with the values the notebook was written for, and stops before reading anything if they differ. The digest is the same in a checkout and in the installed package.
- **Each step is one cell.** A job is four named steps (`scenario_lab/job_casebook.py`, `job_train.py`, `job_screen.py`). A notebook calls them one at a time and prints a small table after each: the grouped split, the penalty search, held-out error overall and by season, the half-width of the error band, each study after the screen. The local lab runs the same steps in the same order, and a test compares the two.
- **The MLflow mirror is the last cell of notebook `02`, after the model version is written.** It sends the model version's identifiers and the held-out error to the experiment `ScenarioLabTraining`, and registers `ScenarioLabSurrogate-L-01` as a Python model that loads the stored parameters. It writes what happened to `Files/scenario_lab/tracking/mlflow-mirror.json`. It raises nothing: if MLflow refuses, the batch goes on, and notebook `90` reports the mirror's state beside its own result. The lab's tables stay the record.
- **A session with an environment starts more slowly.** Microsoft's documentation, read on 2 December 2026, gives 5 to 10 seconds for a starter-pool session without libraries and 30 seconds to 5 minutes more when libraries have to be installed.
- **Parameters are the only input.** `seed_override` (empty means the shipped seed) and `deployment_label` (names the result file). Notebook `02` has one more, `mlflow_mirror`, and notebook `10` has `observations_file`. A pipeline or the runner sets them through the parameter cell.
- **Every job overwrites its own tables.** A rerun needs no cleanup and leaves no duplicates.

## 3. Workspace topology

```mermaid
flowchart TB
    subgraph P1["Phase 1 · core"]
        EN["ScenarioLabEnv · Environment<br/>scenario_lab as a wheel"]
        PL["pl_scenario_lab_batch · DataPipeline<br/>three TridentNotebook activities, one after the other"]
        MF(["ScenarioLabTraining · MLExperiment<br/>ScenarioLabSurrogate-L-01 · MLModel<br/>made by notebook 02's mirror"])
        NB["Notebooks 01_ingest_casebook →<br/>02_train_evaluate → 03_screen_shortlist"]
        N90["Notebook 90_verify_install"]
        LH[("ScenarioLabLH · Lakehouse<br/>Tables: 47 Delta tables in dbo<br/>Files: scenario_lab/")]
        PL --> NB
        EN -.->|"attached"| NB
        EN -.->|"attached"| N90
        NB -.->|"mirror"| MF
        NB -->|"write"| LH
        N90 -->|"reads the tables,<br/>writes the gate file"| LH
    end
    subgraph P2["Phase 2 · model and report"]
        SQL(["SQL analytics endpoint<br/>made by Fabric"])
        SM["Scenario Lab · SemanticModel<br/>TMDL · Direct Lake · 37 tables"]
        RP["Scenario Lab · Report<br/>PBIR · 6 pages · drill-through"]
        SQL --> SM --> RP
    end
    subgraph P3["Phase 3 · Fabric IQ previews, each opt-in"]
        ON["ScenarioLabOntology · Ontology<br/>TMDL · 22 entity types"]
        GR(["Graph model<br/>made by Fabric"])
        AG["ScenarioLabAgent · DataAgent<br/>read-only · published"]
        PN["ScenarioLabPlan · Plan<br/>sheet built by hand"]
        DB(["SQL database<br/>made by Fabric"])
        ON --- GR
        ON --> AG
        PN --- DB
    end
    subgraph P4["Phase 4 · thermal illustration, opt-in"]
        PT["pl_thermal_illustration"]
        N10["Notebook 10_thermal_illustration"]
        PT --> N10
    end
    LH --> SQL
    SQL -.->|"tables bound"| ON
    SM --> AG
    SM --> PN
    N10 -->|"4 thermal tables and the staged<br/>invented file · read by nothing else"| LH
    TPL["fabric/realtime/ · disabled templates<br/>NOT deployed: no Eventhouse, no eventstream"]:::off
    classDef off stroke-dasharray: 5 4
```

*Figure 3. Every item the package can create, by phase. Rounded items are made by Fabric beside one of the package's items, or by the training notebook's mirror; the dashed box is not deployed.*

| Item | Type | Phase | Sent as | Depends on |
|---|---|---|---|---|
| `ScenarioLabLH` | Lakehouse, created without the schemas option | 1 | No definition | The workspace |
| `ScenarioLabEnv` | Environment | 1 | Created empty; the wheel sent to its staging as a custom library (`application/octet-stream`); published | The workspace |
| `01_ingest_casebook`, `02_train_evaluate`, `03_screen_shortlist`, `90_verify_install` | Notebook | 1 | Format `ipynb`, one part `notebook-content.ipynb` | The Lakehouse (bound as default) and the environment (attached), published with the wheel |
| `ScenarioLabTraining`, `ScenarioLabSurrogate-L-01` | MLExperiment, MLModel: made when notebook `02` runs with its mirror on | 1 | Not sent | The run of notebook `02` |
| `pl_scenario_lab_batch` | DataPipeline | 1 | One part `pipeline-content.json`; workspace and notebook IDs filled in | The three job notebooks |
| SQL analytics endpoint | made by Fabric | 2 | Not sent | The Lakehouse |
| `Scenario Lab` | SemanticModel | 2 | Format `TMDL`: `definition.pbism` and every `.tmdl` file; the endpoint's connection string and ID filled into `expressions.tmdl` | The endpoint; phase 1 verified |
| `Scenario Lab` | Report | 2 | `definition.pbir` (`byConnection`, `semanticmodelid=…`) and every file of the PBIR `definition/` folder | The semantic model |
| `ScenarioLabOntology` | Ontology, preview | 3, `--allow-preview ontology` | Created empty, then `updateDefinition` with the TMDL parts; workspace, Lakehouse and endpoint filled in | The Lakehouse tables |
| `ScenarioLabAgent` | DataAgent, preview | 3, `--allow-preview data-agent` | Created empty, then configured through its staging API and published | The semantic model; the ontology if present |
| `ScenarioLabPlan` | Plan, preview | 3, `--allow-preview plan` | Created empty. Its sheet is built by hand | The semantic model; a capacity that supports XMLA endpoints |
| `10_thermal_illustration`, `pl_thermal_illustration` | Notebook, DataPipeline | 4, `--enable-thermal-illustration` | As in phase 1 | The Lakehouse |

`fabric/manifest.json` lists the fourteen items the runner creates, the items that come beside them, and the hash of every generated file. None of them is the line view: it is a local page (section 6). `python tools/deploy.py reset-preview` lists what is in the workspace and where each item comes from. The runner removes nothing.

## 4. Data architecture

```mermaid
flowchart TB
    CFG["config/lab.json · every assumption, seed 20261216"]
    subgraph J1["Notebook 01 · casebook · 27 tables"]
        R1["23 reference and casebook tables<br/>line, segments, criteria, plans,<br/>87 families, 2,340 cases, 9 studies"]
        P1["case_profile_reference<br/>176,256 rows · from the stand-in"]
        L1["case_interval_ledger<br/>56,160 rows · m3, kWh, litres"]
        A1["adapter_status · import_unknown<br/>the two file contracts"]
    end
    subgraph J2["Notebook 02 · train · 5 tables and the model file"]
        M2["model_version · penalty_search ·<br/>band_calibration · coverage_envelope"]
        E2["model_metric<br/>held-out error"]
    end
    subgraph J3["Notebook 03 · screen · 15 tables"]
        P3["case_profile_prediction<br/>62,208 rows, with its band"]
        C3["case_cost · case_interval_cost<br/>priced once from the ledger"]
        S3["case_screening · study_ranking · study_summary"]
        V3["replay_profile · case_evidence"]
        Q3["agreement_metric · quality_check ·<br/>timing_stage · cost_plan_month · …"]
    end
    G["Notebook 90 · measures against expected-measures.json · writes the gate file"]
    CFG --> R1 & P1 & L1 & A1
    P1 -->|"fit, tune, calibrate,<br/>hold out"| M2
    M2 --> E2
    M2 -->|"model and band"| P3
    L1 -->|"priced once"| C3
    P3 --> S3
    C3 --> S3
    S3 -->|"asks for replays"| V3
    V3 -->|"a status only gets worse"| S3
    S3 --> Q3
    Q3 --> G
```

*Figure 4. What writes what. The ledger feeds cost; the stand-in's profiles feed training; they never meet in a sum.*

### Tables by job

| Job | Tables | Rows | What they hold | Evidence class |
|---|---|---|---|---|
| 1 · casebook | 27 | 235,871 | Reference tables of the fictional line (`ref_*`), the 72 plans, 87 scenario families and their partitions, 2,340 cases, 9 studies, the interval ledger, the stand-in's reference profiles, the status of the two file contracts | invented assumption · ledger estimate from assumptions · synthetic reference simulation (stand-in) |
| 2 · train | 5 | 112 | The two fitted estimators and what decides them, the penalty search, the error bands, the coverage envelope, held-out metrics | record of the run · measured against synthetic reference simulation |
| 3 · screen | 15 | 83,813 | Cost for each candidate and interval, predictions with their bands, status with reason and two headrooms, ranking, replays, evidence, agreement, price and consumption effects, the cost plan, the run's own 26 checks, timing | ledger estimate, priced · prediction of a screening estimator · screen result · evidence record |
| thermal, optional | 4 | 785 | Invented families and observations, the adjustment, the comparison | invented offline observation, not field data |

`docs/11-data-dictionary.md` has every column of all 51 tables.

### Storage

- **Tables.** Managed Delta tables of the Lakehouse, addressed as `dbo` by the semantic model (the Lakehouse is created without the schemas option). Four column types: string, 64-bit integer, double, boolean. No partitioning, no liquid clustering, no merge: every table is written whole.
- **Files.** Under `Files/scenario_lab/`: `models/<model version>.json` and `models/current.json` (the fitted coefficients, written by notebook `02` and read by `03`), `timings/` (step timings handed from one notebook to the next), `deployment/gate-<label>.json` (the result of notebook `90`), and with the illustration `thermal/invented_offline_observations.csv` and `deployment/gate-thermal-<label>.json`.
- **Volume.** About 320,000 rows in total; 27 MB as CSV on a laptop. Any capacity that can start a Spark session is enough.
- **Identity of a run.** `scoring_run` holds the casebook version, the assumptions version, the model versions, the code version and the configuration hash. Every result table can be traced to them.

### Grain, and the two quantities

| Grain | Tables | Rule |
|---|---|---|
| One row for each candidate of a study (648) | `study_ranking`, `case_cost`, `case_screening`, `case_evidence` | Share the key `study_case_id` |
| One row for each candidate and interval (15,552) | `case_interval_cost` | Sums to `case_cost`; checked on every run |
| One row for each candidate, interval and directed segment (62,208) | `case_profile_prediction`, `replay_profile` | **Never summed.** Hold `dp_kpa`, the signed drop on the segment (upstream minus downstream, kPa of differential), and `temperature_c` at the segment outlet |

No table has a column for an absolute or gauge pressure. A drop is a difference between two points and says nothing about the pressure at either.

## 5. Decision logic

```mermaid
flowchart TB
    C(["A candidate plan of a study"]) --> LG{{"Ledger: is every pump unit it needs available,<br/>and is the target volume delivered in the window?"}}
    LG -->|"no"| RJ["rejected"]
    LG -->|"yes"| CV{{"Are the study's inputs inside<br/>what the model was trained on?"}}
    CV -->|"outside"| FL["flagged"]
    CV -->|"inside"| BD{{"Prediction with its error band, over the whole profile,<br/>against the temperature study band and the drop allowance"}}
    BD -->|"wholly beyond an edge"| RJ
    BD -->|"touches or crosses an edge"| FL
    BD -->|"inside both, band included"| EL["eligible"]
    EL --> RK["Ranked by ledger cost, ties within 1 %:<br/>lowest cost, and a higher-margin alternative<br/>with the margin gained and given up"]
    RK --> RQ["Replays asked for: the lowest cost and its ties, the higher-margin alternative,<br/>the reference plan, flagged plans no dearer than the lowest cost"]
    FL --> RQ
    RQ --> RP{{"What the replay shows"}}
    RP -->|"outside a criterion"| RJ2["rejected"]
    RP -->|"touching, missing<br/>or mismatched"| FL2["flagged"]
    RP -->|"inside"| KEEP["unchanged: a replay<br/>never upgrades a status"]
    RJ2 & FL2 & KEEP --> FIN["Final status: the worst of ledger, estimator and replay. Ranked again.<br/>Evidence: screened, or reference-checked.<br/>Solver-checked and engineer-reviewed: not performed."]
```

*Figure 5. How a candidate gets its status. A point prediction alone never makes a candidate eligible, and nothing clears a flag.*

The two headrooms are kept apart end to end: a drop headroom in kPa (smallest study allowance minus signed drop) and a temperature headroom in degrees C (least distance to either edge of the study band), each with the segment and interval where it occurs. No score, column, measure or relationship combines them.

## 6. Serving: semantic model and report

```mermaid
flowchart TB
    D2["study · plan_candidate<br/>the two dimensions every fact relates to"]
    IV["ref_interval"]
    SG["ref_segment"]
    MO["ref_month"]
    subgraph CAND["One row for each candidate of a study · 648 rows"]
        RK["study_ranking<br/>key study_case_id"]
        CC["case_cost"]
        CS["case_screening"]
        CE["case_evidence"]
        RK ---|"key to key"| CC
        RK ---|"key to key"| CS
        RK ---|"key to key"| CE
    end
    IC["case_interval_cost<br/>one row for each interval · 15,552 rows"]
    PROF["case_profile_prediction · replay_profile<br/>one row for each interval and segment"]
    CPM["cost_plan_month"]
    D2 --> RK
    D2 --> IC
    D2 --> PROF
    IV --> IC
    IV --> PROF
    SG --> PROF
    MO --> CPM
    X["No relationship joins a profile table to a cost table,<br/>in either direction: a segment cannot filter a cost"]:::off
    PROF ~~~ X
    classDef off stroke-dasharray: 5 4
```

*Figure 6. The filter paths that carry the report. Every relationship is single direction, from the one side to the many.*

| Aspect | Design |
|---|---|
| Storage mode | Direct Lake over the SQL analytics endpoint. One shared expression, `Sql.Database("<endpoint connection string>", "<endpoint ID>")`; every table is one partition with `mode: directLake`, `schemaName: dbo`, `expressionSource: DatabaseQuery` |
| Size | 37 tables, 30 relationships, 56 measures. Left out: the four `thermal_*` tables, and ten tables that no visual needs, among them the stand-in's reference profiles and the unpriced ledger |
| No fan-out | `case_cost`, `case_screening` and `case_evidence` relate key to key to `study_ranking`, which relates to `study` and `plan_candidate`. Profile tables relate to the dimensions only. A segment chosen on the evidence page cannot filter a cost |
| Profile measures | Return a value only when one study, one plan and one segment are selected (`HASONEVALUE` on all three), so a line shows one candidate's drop on one segment and never an average |
| Measures that are text on purpose | `Solver-checked` and `Engineer-reviewed` both return "not performed" |
| Report | PBIR, six pages: Decision, Scorecards, Cost (the executive comparison); Engineering evidence (a drill-through target on `study[study_id]` and `plan_candidate[plan_id]`, with one chart in kPa and one in degrees C); Model and data; Timing, checks and future inputs |
| Binding | The Fabric API takes a `byConnection` reference with the model's ID. The same folder opens in Power BI Desktop through `byPath` |

### On a laptop: three views

On a laptop the same tables are served without any Fabric item: three self-contained HTML pages and, for each study, a review packet with its shortlist and exclusions. They are built by `scenario_lab/views.py` from the CSV store and reach no network.

| Page | For | Shows |
|---|---|---|
| `planner.html` | The planner and the finance partner | The answer, where the change in cost comes from, scorecards, shortlist, exclusions, the evidence ladder, the timing panel |
| `engineering.html` | The engineer who checks the evidence | Held-out error against the baseline, one case with its prediction, band, replay and criteria, coverage, the run's own checks |
| `line.html` | The room | The invented line as a schematic in three dimensions, one plan under two studies: units running, idle or unavailable; each directed segment marked by one quantity at a time; the whole study day as a grid |

```mermaid
flowchart TB
    subgraph T["Tables of a finished run"]
        T1["case_profile_prediction<br/>ref_study_criterion"]
        T2["case_screening · case_cost ·<br/>case_evidence · case_interval_cost"]
        T3["ref_station · ref_segment · ref_pump_unit ·<br/>ref_pump_mix_station · plan_candidate"]
    end
    subgraph PY["scenario_lab/lineview.py · decides, and is tested"]
        K["Class of every point, for each quantity:<br/>the screen's comparisons, point by point"]
        N["Which candidates carry no class, and why:<br/>outside coverage · the plan cannot be run"]
        U["Units of every station, for every<br/>study and pump-mix class"]
        O["An order of stations:<br/>no coordinate, length or height"]
    end
    subgraph PG["line.html · one file, about 0.9 MB"]
        D[("The payload as JSON:<br/>384 profiles behind 648 candidates")]
        JS["assets/line.js · draws<br/>its own projection onto SVG:<br/>no library, network, map or clock"]
        TW["A table for everything drawn"]
        D --> JS --> TW
    end
    T1 --> K
    T2 --> N
    T3 --> U
    T3 --> O
    K & N & U & O --> D
```

*Figure 7. The line view: what decides and what draws. The page does no arithmetic on a study value beyond a headroom for display.*

What the line view is not: a map, a twin of an asset, a simulation through time or a status. A class on a segment says how one prediction stands against one illustrative study criterion; the status of the plan is the screen's and is written beside each drawing with its reason. The tests compare the classes drawn with the standing the screen stored, for all 648 candidates and both quantities. `docs/05-line-view.md` says how to read the page and what it leaves out. It has no item in the Fabric package: the report stands in there.

## 7. Knowledge and planning: the opt-in previews

```mermaid
flowchart TB
    subgraph RESULTS["Results and evidence"]
        StudyCandidate
        LedgerCost
        ScreeningResult
        EvidenceRecord
        ModelVersion
    end
    subgraph STUDIES["Studies and their conditions"]
        Study
        StudyOutcome
        ScenarioFamily
        Tariff
        Season
    end
    subgraph PLANS["Plans"]
        CandidatePlan
        PumpMixClass
        DraClass
        DeliveryProfile
    end
    subgraph LINE["The fictional line"]
        Segment
        StudyCriterion
        Station
        PumpUnit
        Line
    end
    subgraph LATER["Scope and future inputs"]
        StudyFunction
        ImportUnknown
        FileContract
    end
    LedgerCost -->|isLedgerCostOf| StudyCandidate
    ScreeningResult -->|screens| StudyCandidate
    EvidenceRecord -->|isEvidenceFor| StudyCandidate
    ScreeningResult -->|wasPredictedBy| ModelVersion
    StudyCandidate -->|isCandidateOf| Study
    StudyCandidate -->|evaluatesPlan| CandidatePlan
    StudyOutcome -->|concludes| Study
    Study -->|comparesAgainst| CandidatePlan
    Study -->|studiesFamily| ScenarioFamily
    Study -->|isPricedWith| Tariff
    ScenarioFamily -->|isInSeason| Season
    Tariff -->|isDeclaredFor| Season
    CandidatePlan -->|usesPumpMix| PumpMixClass
    CandidatePlan -->|usesDra| DraClass
    CandidatePlan -->|usesDeliveryProfile| DeliveryProfile
    ScreeningResult -->|hasLeastDropHeadroomOn| Segment
    ScreeningResult -->|hasLeastTemperatureHeadroomOn| Segment
    StudyCriterion -->|appliesOn| Segment
    PumpMixClass -->|runsUnitsAt| Station
    Segment -->|leavesStation| Station
    Segment -->|reachesStation| Station
    PumpUnit -->|isInstalledAt| Station
    Segment -->|belongsToLine| Line
    Station -->|isOnLine| Line
    ImportUnknown -->|isUnknownAbout| FileContract
```

*Figure 8. The ontology: 22 entity types and 25 relationships, each entity bound to one Lakehouse table.*

| Item | How it is built | What it adds |
|---|---|---|
| Ontology | A TMDL definition under `fabric/ontology/definition/`: `entities/` (one file for each entity type), `tables/`, `namespaces/`, `relationships.tmdl`, `entityRelationships.tmdl`, `expressions.tmdl`. `runsUnitsAt` goes through the bridge table `ref_pump_mix_station`. Fabric makes a graph model beside it | Named paths that a question can follow: which segment limits a plan, which criterion applies there, which stations that segment joins. No rules, metrics or time series are authored: there was no proven syntax to write them from |
| Data agent | Created empty; instructions set through `staging/settings`; the semantic model added as a data source with 20 tables selected (no profile table); the ontology attached through one part of the agent's definition; then published | Questions in words over the same numbers. Read-only. Its instructions say that it must decline to give an absolute pressure, a time nobody measured, permission to import or a saving, and to say whether a plan is safe to run |
| Plan | Created empty by the runner. The planning sheet is built by hand from `cost_plan_month` and three measures | A budget column beside the modeled cost by period. Its writeback stays in its own SQL database; nothing reads it back |

## 8. Deployment architecture

```mermaid
sequenceDiagram
    actor You
    participant R as tools/deploy.py
    participant S as .deploy (checkpoint)
    participant CLI as Azure CLI
    participant F as Fabric REST API
    participant O as OneLake API
    participant P as Power BI API
    You->>R: plan --new --capacity NAME
    R->>R: package check: hashes, markers, templates inert
    R->>CLI: az account show, get-access-token
    CLI-->>R: user, tenant, token (kept in memory)
    R->>F: GET capacities, workspaces, items (looks, changes nothing)
    R->>S: demo.env, state.json, plans/DIGEST.json
    R-->>You: every step with its word, then Plan DIGEST
    You->>R: apply --approve DIGEST
    R->>R: build the plan record again and refuse if it differs
    loop each step in order: look, act, look again
        R->>S: write the intent (a pending operation or job)
        R->>F: POST the item with its definition, or updateDefinition
        F-->>R: 201, or 202 with a Location
        R->>F: GET the operation until Succeeded
        R->>S: settle the step with its evidence
    end
    R->>F: POST environments, POST staging/libraries/WHEEL (the file), POST staging/publish?beta=false
    R->>F: GET the environment until its publish state is Success, GET its libraries
    R->>F: POST pipeline jobs/instances?jobType=Pipeline
    R->>F: GET the job instance until Completed
    R->>F: POST notebook 90 jobs/instances?jobType=RunNotebook
    R->>O: GET Files/scenario_lab/deployment/gate-LABEL.json
    O-->>R: passed, differences, tables, versions, state of the MLflow mirror
    R->>F: POST sqlEndpoints/ID/refreshMetadata, then the semantic model
    R->>P: POST datasets/ID/refreshes, GET refreshes?$top=1 until Completed
    R-->>You: demo-ready, or why it stopped, and the next line to run
```

*Figure 9. Plan, approve, apply. The digest covers everything a person could change between the plan and the apply.*

### Mechanics

| Mechanism | How it works |
|---|---|
| Look, act, look again | Every step has a probe and an action. `plan` only probes. `apply` probes, acts when needed, and probes again: a step is never complete because a command returned |
| What an approval covers | A plan record: deployment suffix, operator, tenant, capacity, workspace, API host, opt-ins, `--up-to`, the list of steps, drift, a hash of `fabric/manifest.json` and `config/lab.json`, and a hash of the runner's own code. Its SHA-256, shortened to 12 characters, is the digest. Whether a step is already done is not part of it, so the same approval resumes an interrupted apply |
| Idempotence | A step that is done is skipped. An item that exists gets its definition written again (`updateDefinition`) only when it was not made from the package as it is now; each step stores the package digest it completed with |
| Long-running operations | A `202` answer's `Location` is written to the checkpoint before the first wait. The next apply asks about the same operation and starts no second one |
| Jobs are started once | Before the request to run a pipeline or a notebook leaves, the intent is written down; when Fabric answers, the run's ID replaces it. An intent without an ID means an apply was cut off: the runner stops and asks which run it was (`--adopt-job STEP=JOB`) or whether there was none (`--resubmit STEP`). It never guesses, because the job writes data |
| Throttling and tokens | On `429` it waits for `Retry-After` (at most 60 s) and repeats. On `401` it asks the CLI for a fresh token once |
| Limits | An operation: 900 s. A job: 3,600 s. The SQL endpoint: 600 s. The environment's publish: 2,400 s. The model's refresh: 900 s. Polling every 10 s. Beyond a limit it exits with code 4, and the same apply continues later |
| Scope | The workspace's description carries a marker of this deployment. The runner refuses a workspace of that name that it did not make, a deployment made with another repository, and a tenant other than the one the deployment started in |
| One apply at a time | A lock file names the process. Another apply asks the operating system whether that process still runs, and never signals it |

### The 26 steps

Paths are relative to `https://api.fabric.microsoft.com/v1`; `{ws}` is the workspace.

| Step | Does | Call | Complete when |
|---|---|---|---|
| `pre.package` | Checks the package on the workstation | none | 166 files match the build; the wheel holds the library of the repository and nothing else; every notebook names its digest and holds nothing encoded; the expected measures belong to the configuration; the event templates are inert |
| `pre.signin` | Reads who is signed in | `az account show` | User and tenant recorded |
| `pre.capacity` | Finds the capacity you named | `GET capacities` | Active, and an F, P, A, EM or trial SKU |
| `p1.workspace` | Creates the workspace on the capacity | `POST workspaces` | Listed, with this deployment's marker |
| `p1.lakehouse` | Creates the Lakehouse | `POST workspaces/{ws}/lakehouses` | Listed |
| `p1.environment` | Creates the environment, sends the wheel, publishes, waits | `POST workspaces/{ws}/environments`; `POST …/environments/{id}/staging/libraries/{wheel}` with the file as `application/octet-stream`; `POST …/staging/publish?beta=false`; `GET …/environments/{id}`; `GET …/environments/{id}/libraries?beta=false` | Publish state `Success`, and this wheel and no other build of the library among the published libraries. A foreign build blocks; nothing is removed |
| `p1.notebooks` | Imports the four notebooks, bound to the Lakehouse and attached to the environment | `POST workspaces/{ws}/notebooks` | All four listed and stamped with the package digest |
| `p1.pipeline` | Creates the batch pipeline | `POST workspaces/{ws}/dataPipelines` | Listed and stamped |
| `p1.run` | Runs the batch once | `POST workspaces/{ws}/items/{pipeline}/jobs/instances?jobType=Pipeline`, then `GET` the instance | The run is `Completed` |
| `p1.gate` | Runs notebook `90` with a label of its own, reads its result | `POST …/items/{notebook}/jobs/instances?jobType=RunNotebook`; OneLake `GET /{ws}/{lakehouse}/Files/scenario_lab/deployment/gate-<label>.json` | `passed` is true for this run of the batch |
| `p2.sql-endpoint` | Waits for the SQL analytics endpoint | `GET workspaces/{ws}/lakehouses/{id}` | `sqlEndpointProperties.provisioningStatus` is `Success` |
| `p2.sql-sync` | Asks the endpoint to sync its metadata now | `POST workspaces/{ws}/sqlEndpoints/{id}/refreshMetadata` | The answer lists each of the 37 tables the model reads, synced without an error, after this run of the batch |
| `p2.semantic-model` | Creates the model from TMDL | `POST workspaces/{ws}/semanticModels` | Listed and stamped |
| `p2.model-refresh` | Asks for one refresh of the model and waits | Power BI: `POST /v1.0/myorg/groups/{ws}/datasets/{id}/refreshes`; `GET …/refreshes?$top=1` | The newest entry of the refresh history is this refresh and says `Completed` |
| `p2.report` | Creates the report from PBIR | `POST workspaces/{ws}/reports` | Listed and stamped |
| `p2.look` | Yours, optional: open the report | none | Never stops an apply |
| `p3.tenant-settings` | Yours: the preview settings are on | none | You pass `--confirm p3.tenant-settings` |
| `p3.ontology` | Creates the ontology, then writes its definition | `POST workspaces/{ws}/ontologies`; `POST …/ontologies/{id}/updateDefinition?updateMetadata=false` | Listed and stamped |
| `p3.data-agent` | Creates, configures and publishes the agent | `POST workspaces/{ws}/dataAgents`; `PATCH …/staging/settings`; `POST …/staging/datasources`; `PATCH …/staging/datasources/{id}/elements`; `POST …/getDefinition`, `…/updateDefinition`; `POST …/staging/publish` | Published and stamped |
| `p3.plan` | Creates the Plan item, empty | `POST workspaces/{ws}/plans` | Listed |
| `p3.plan-sheet` | Yours, optional: build the sheet | none | Never stops an apply |
| `p4.notebook`, `p4.pipeline` | As `p1.notebooks` and `p1.pipeline`, for notebook `10` | the same calls | Listed and stamped |
| `p4.run`, `p4.gate` | As `p1.run` and `p1.gate`, with `gate-thermal-<label>.json` | the same calls | `passed` is true and every row carries the label |
| `p4.look` | Yours, optional | none | Never stops an apply |

Exit codes: `0` done · `1` a step failed · `2` refused, nothing changed · `3` a step waits for you · `4` something is still running in Fabric · `130` interrupted.

## 9. Security and governance

| Concern | Position |
|---|---|
| Identity | The signed-in user, delegated, through the Azure CLI. No service principal, no managed identity, no stored credential |
| Authorization needed | Permission to create workspaces; the contributor role on the capacity; for a preview, the tenant settings that a Fabric administrator turns on. The runner reads no tenant setting and changes none |
| Blast radius | One workspace that the runner created and marked. It creates no capacity, no connection, no gateway, no shortcut, no Azure resource, and has no delete call |
| Secrets | None exist in the package: no connection string, no key. Tokens stay in memory and are redacted from every line. `.deploy/` holds settings, a checkpoint and plans, and is ignored by git |
| Supply chain | One library, the lab's own, as one wheel built from the repository and published to the workspace's environment as a custom library. Nothing is fetched from a package index for it. The package check compares every generated file with what the build writes, opens the wheel and compares every file in it with the repository's, and refuses a notebook that holds encoded text, builds code from text, uses a magic command, reaches for a network or service module, or names another build of the library. A notebook refuses to run on a package whose content digest is not the one it names |
| Data | Synthetic only, generated inside the workspace from a seed. No real name, coordinate, limit, tariff or price. An internal-only notice is on the README, all three views, every report page and every review packet |
| Query path | Direct Lake checks permissions through the SQL analytics endpoint with the identity of the person querying, over the default cloud connection. No row-level security, no sharing and no app is configured |
| Agent | Read-only, grounded on the semantic model and the ontology, with no tool that writes. The runner publishes it when you opt in, and a published data agent also answers as an MCP server, at an address of its own, to any client that holds a Fabric token and permission on the workspace and the agent. The package uses and records no such address. Who can call it is decided by access to the workspace and the agent; Microsoft's pages warn that answers given to an outside client may leave Fabric's compliance boundary or region |
| Tracking | The MLflow mirror writes to the workspace's own tracking store with the identity of whoever runs the notebook. It holds identifiers and error measures of a synthetic casebook, and nothing reads it back |
| Things that do not exist | A stream, a connected source, a write-back, a control path, an automated approval, a maintenance prediction. The three files under `fabric/realtime/` are disabled templates that the runner has no step for |

## 10. Prerequisites, sizing and regions

| Need | Detail | Checked by |
|---|---|---|
| Workstation | Python 3.10 or later, numpy, the Azure CLI signed in. Linux or WSL: native Windows is not tested | `preflight` |
| Capacity | An existing, Active Fabric capacity (F SKU, trial, or Premium) that you may create workspaces on | `pre.capacity` |
| Spark runtime and environment | Python 3.10 or later with numpy 1.26 or later; a workspace in which an environment may hold a custom library. Runtime 1.3 matches the pairing the library was measured on | Not checked beforehand. `p1.environment` reports a refusal in words |
| Licence | One that lets you view Power BI content in the workspace | Not checked |
| Ontology | Tenant settings: *Enable Ontology item (preview)*, *Users can create Graph (preview)* | You confirm |
| Data agent | Tenant settings: *Users can create and share Data agent item types (preview)*, *Users can use Copilot and other features powered by Azure OpenAI*, and the cross-geo setting when the capacity is outside the US and the EU | You confirm |
| Plan | Tenant settings: *Users can create Plan (preview) items*, *Allow XMLA endpoints and Analyze in Excel with on-premises semantic models*, *Embed content in apps*. XMLA Read Only or Read Write on the capacity | You confirm |
| Plan, capacity and region | A capacity that supports XMLA endpoints. **Region: no list is kept.** Microsoft's Plan regions page, fetched on 2 December 2026 (last updated 31 August 2026), says planning is available in all Fabric supported regions. Version 2.0.0 of the repository blocked `p3.plan` on an older list that named East US, East US 2 and South Central US; that list was stale, and 2.0.1 removed it | Not checked |

Sizing is not a concern: about 320,000 rows, a few megabytes of Delta. On a laptop the whole batch computes in about 4 s. In Fabric the wall time will be dominated by publishing the environment once, and then by Spark session start, once for each notebook activity and longer than a bare session because the library is installed into it. That is an expectation, not a measurement.

## 11. What a first installation is most likely to find

Each has a fallback, and none is needed for the ten-minute story, which runs from a laptop. R1 to R9 are in the order in which an apply would meet them. R10 and R11 are new in 2.2.0 and keep their numbers, though both come early: R10 before anything else in phase 1 can run, R11 while the batch runs.

| # | Where | What may happen | What to do |
|---|---|---|---|
| R1 | `p1.notebooks` | Fabric refuses the notebook definition, or imports it without the default Lakehouse or without the environment | Import the four `.ipynb` files by hand, pin `ScenarioLabLH` as default and choose `ScenarioLabEnv` on the ribbon (`docs/30-manual-core.md`). The lakehouse binding in notebook metadata was proven by the sister demo's runner; the environment binding follows Microsoft's article and was proven by nobody here |
| R2 | `p1.run`, `p1.gate` | `SparkStore` has never met a real Spark session: a type or a `saveAsTable` detail may differ | The notebook's own error says which table. Notebook `90` then says which measure differs |
| R3 | `p2.sql-sync` | The request to sync the endpoint is refused, or its answer has another shape than the reference shows. Until 2.1.0 the runner did not ask at all | The step says what Fabric answered. By hand: Refresh on the endpoint's page, see the tables listed, then `--confirm p2.sql-sync` |
| R4 | `p2.model-refresh` | Power BI refuses the refresh, or it fails. It is the runner's first call to that API. Until 2.1.0 the model was left unrefreshed | The step shows the refresh history's own message. By hand: Refresh now on the model, then `--confirm p2.model-refresh` |
| R5 | `p2.semantic-model` | A TMDL detail is refused. No TMDL validator has seen the 37 tables | The message carries a request ID. `docs/31` has two manual ways |
| R6 | The Engineering evidence page | The drill-through binding is schema-valid and has never been opened | Delete `pageBinding` and `filterConfig` from that page's `page.json`; add the drill-through in Desktop in two minutes (`docs/31`) |
| R7 | `p3.ontology` | The definition leans on table annotations that Microsoft's sample uses and its reference does not describe | Build it in the portal from `fabric/ontology/ontology.json` (`docs/32`) |
| R8 | `p3.data-agent` | A staging call behaves differently from the sample | Configure it in the portal (`docs/33`) |
| R10 | `p1.environment` | Fabric takes the wheel differently than the reference says, or the publish fails or takes longer than the runner waits (40 minutes). Nothing can run before this step, so it is the first place a first installation can stop | The step says what Fabric answered; a publish that is still running is waited for on the next apply and never started twice. By hand: `docs/30-manual-core.md`, section 3, then `--confirm p1.environment` |
| R11 | Notebook `02`, last cell | MLflow in the session refuses a call, or takes the model differently than the recorder did | The batch is not affected. The reason is in `Files/scenario_lab/tracking/mlflow-mirror.json`, and `p1.gate` repeats the mirror's state. Set `mlflow_mirror` to anything but `on` to leave it out |
| R9 | `p3.plan` | Fabric refuses to create the Plan item on this capacity | The step reports Fabric's own words. Check the three tenant settings and XMLA on the capacity; leave `--allow-preview plan` out if it cannot be had |

Take the previews one at a time, so that a failure in one does not hide the next. `docs/23-pilot-handoff.md` says what to keep for each finding.

## 12. State of evidence

| Part | State |
|---|---|
| The library, its 162 tests, the payloads of the three views, the review packets | **Measured locally** on both Python and numpy pairings |
| The line view in a browser | **Looked at** in a headless Chromium only: light and dark, three widths, turned and driven from the keyboard by a script; no console error, no network request. Not tried in another browser, on a touch screen or with a screen reader |
| The wheel | **Built twice to the same bytes**; every file in it equals the repository's; unpacked and imported in a fresh interpreter it gives the same digest and finds its own files. Never installed by a Fabric environment |
| The notebooks' own cells | **Run off Fabric** from the unpacked wheel, through a stand-in Spark session and a recorder in place of MLflow, with verification passing. A job run a step at a time writes what the whole run writes |
| The environment calls, the endpoint sync, the model refresh, MLflow in Fabric | Written against Microsoft's reference as read on 2 December 2026; rehearsed against the stand-in, failures included. **Not executed** |
| The runner's logic, every phase and option | **Rehearsed offline** against a strict stand-in workspace |
| The report's 48 files | **Validated** against Microsoft's published PBIR JSON schemas. Never opened in Power BI |
| The semantic model's and the ontology's TMDL | Consistent with the contracts. **Not validated by any tool** |
| Every REST call in section 8, every Fabric behaviour in sections 3 to 9 | **Not executed** |

## Sources

For what this document says about Fabric behaviour beyond what the package itself does:

- Microsoft Learn, *How Direct Lake works*: framing is triggered by a refresh and usually takes seconds; automatic updates are on by default.
- Microsoft Learn, *Manage Direct Lake semantic models*: the default cloud connection, single sign-on, permission checks through the SQL analytics endpoint.
- Microsoft Learn, *SQL analytics endpoint metadata sync*: the endpoint syncs in the background and can be refreshed from the portal, the REST API or T-SQL.
- Microsoft Learn, *Items - Refresh Sql Endpoint Metadata*: the call of `p2.sql-sync`, its answer table by table, and its long-running form.
- Microsoft Learn, *Staging - Upload Custom Library* and *Manage the environment through public APIs*: one file for each request as `application/octet-stream`; publish with `beta=false` as a long-running operation; the publish states.
- Microsoft Learn, *Manage and execute notebooks in Fabric with APIs*: the lakehouse and environment entries of a notebook's `dependencies`.
- Microsoft Learn, *Enhanced refresh with the Power BI REST API* and *Datasets - Get Refresh History In Group*: the two calls of `p2.model-refresh`.
- Microsoft Learn, *Machine learning experiments* and *Machine learning model* in Fabric: an experiment and a registered model are made by the MLflow calls when their names are new.
- Microsoft Learn, *What is Apache Spark compute in Microsoft Fabric*: session start with and without libraries.
- Microsoft Learn, the data agent as an MCP server (page last updated 4 September 2026): the address answers once the agent is published, to a client with a Fabric token and permission; the warning about the compliance boundary.
- Microsoft Learn, the Plan regions page: planning is available in all Fabric supported regions.
- Microsoft Learn, *Fabric region availability*: the features not available in each region.

Everything else describes the repository at version 2.2.0 and was read from its code.
