# Manual deployment 1: the core lab

Internal working material. For an **authorized installation only**: whether this may be installed in a tenant is
a decision of that tenant's owner, and this guide does not make it.

The same result as phase 1 of the runner, by hand in the Fabric portal. About 40 minutes, some of them waiting for
the environment to publish. **Not executed: nobody has followed these steps.** They follow the portal as documented
on 1 and 2 December 2026. Where your portal differs, the portal is right.

You need a Fabric capacity on which you may create workspaces.

## 1. Workspace

1. Fabric portal, Workspaces, New workspace.
2. Name: `PipelineScenarioLab-manual` (any name of your own). Under Advanced, choose your capacity. Apply.

Everything below goes into this workspace. Nothing goes anywhere else, and nothing in it connects to a source.

## 2. Lakehouse

1. In the workspace: New item, Lakehouse. Name: `ScenarioLabLH`. Leave "Lakehouse schemas" off. Create.

The name matters: the semantic model and the ontology refer to it.

The notebooks create their tables when they write them. If you want the empty tables first, open a new notebook on
the Lakehouse and run `fabric/lakehouse/create_tables.sql` as Spark SQL. It only creates; it drops nothing.

## 3. Environment

The notebooks import the lab's library as an ordinary Python package. It is one file,
`fabric/environment/scenario_lab-<version>-py3-none-any.whl`, built from `scenario_lab/` of this repository;
`fabric/environment/environment.json` names it with its hash.

1. In the workspace: New item, Environment. Name: `ScenarioLabEnv`.
2. In the environment: Custom libraries, Upload. Choose the `.whl` file. Add nothing else: no public library is
   needed, and the wheel asks only for numpy, which the runtime has.
3. Publish. Wait until the environment says it is published. This takes some minutes.

If the environment already holds a `scenario_lab` wheel of another version, remove that one before you publish:
two builds of one package in a session is the thing to avoid.

The wheel is pure Python. Nothing is fetched from a package index for it, and it reaches no network when it is
imported. To see what is in it, open it as a zip archive: 27 modules, the configuration, the file of invented
observations for the optional illustration, and the expected measures.

## 4. Notebooks

For each of `01_ingest_casebook`, `02_train_evaluate`, `03_screen_shortlist`, `90_verify_install` in
`fabric/notebooks/`:

1. In the workspace: Import, Notebook, From this computer. Choose the `.ipynb` file.
2. Open the notebook. In the Explorer pane: Add data items, Existing data sources, `ScenarioLabLH`. It must be the
   **default** Lakehouse (the pin).
3. On the notebook's ribbon: Environment, `ScenarioLabEnv`.

Importing runs nothing and connects to nothing. A notebook is a few cells that can be read: a parameter cell, a
setup cell, and one cell for each step of the job, each introduced by a sentence and each printing what it did.
The setup cell checks that the package in the session is the build the notebook was written for, by version and
by a digest of its content, and stops if it is not. If it says that `scenario_lab` is not in the session, the
notebook is not attached to the environment, or the session started before the environment was published: attach
it and start a new session.

Leave `10_thermal_illustration` out. It is optional and has its own guide, `docs/35-manual-thermal-illustration.md`.

### What the training notebook sends to MLflow

The last cell of `02_train_evaluate` mirrors the training to the workspace's MLflow: one run in the experiment
`ScenarioLabTraining`, with the model version's identifiers and the held-out error overall and by season, and one
registered model, `ScenarioLabSurrogate-L-01`. Fabric shows them as an Experiment item and an ML model item.

It is a mirror for people who look for models there. The lab's tables stay the record: notebook 90 never reads
MLflow, and if the mirror cannot be written the notebook says why, writes the reason to
`Files/scenario_lab/tracking/mlflow-mirror.json`, and finishes. To send nothing, set `mlflow_mirror = ""` in the
notebook's parameter cell.

What is registered is a ridge regression fitted on a synthetic casebook against a stand-in generator. Registering it
does not make it a validated model, and it authorizes nothing.

## 5. Run the batch

Either run the three notebooks in order with Run all (01, then 02, then 03), or build the pipeline:

1. New item, Pipeline (Data pipeline). Name: `pl_scenario_lab_batch`.
2. Add three Notebook activities named `01 Ingest casebook`, `02 Train and evaluate`, `03 Screen and shortlist`,
   each pointing at its notebook in this workspace.
3. Connect them On success, in that order. Save, then Run.

`fabric/pipelines/pl_scenario_lab_batch.json` is the same pipeline as a definition, with `{{WORKSPACE_ID}}` and
`{{NOTEBOOK:…}}` where your IDs go, if you prefer the JSON view (Edit JSON code).

Each notebook waits for a Spark session that installs the environment's library; that takes longer than a bare
session. The lab's own work takes well under a minute.

Each step prints a small table: the grouped split, the penalty search, held-out error overall and by season, the
half-width of the error band, each study after the screen. Notebook 03 stops with an error if one of the run's own
checks fails.

## 6. Verify

1. Open `90_verify_install`. Run all.
2. It prints `"passed": true`, `"expected_measures_apply": true`, `"difference_count": 0`, the state of the MLflow
   mirror (`recorded`, or what happened instead), and where it wrote its result
   (`Files/scenario_lab/deployment/gate-manual.json` in the Lakehouse).

If it prints differences, the tables are not what the shipped configuration gives. Run the batch again, then 90
again. If it still differs, that is a finding: `docs/23-pilot-handoff.md` says what to keep.

## 7. Look

In the Lakehouse you should see 47 tables. Four to open first:

| Table | Expect |
|---|---|
| `study_summary` | 9 rows. `S01-SUMMER-BASE`: outcome `shortlist`, reference status `eligible`. `S04-WINTER-BASE`: reference status `rejected`, lowest-cost plan `PM-A_DRA-2_DP-FLAT`, higher-margin alternative `PM-A_DRA-3_DP-FLAT` |
| `case_evidence` | `solver_check` and `engineer_review` are `not performed` in every row |
| `ref_study_criterion` | 12 rows: for each of four directed segments, two edges of a temperature study band and one segment-drop study allowance, whose `orientation` reads "upstream minus downstream on the directed segment". No table has a column for an absolute or gauge pressure |
| `quality_check` | 26 rows, `passed` true in all |

The numbers are the ones `python lab.py story` prints on your laptop.

## Another seed

Each notebook's parameter cell has `seed_override = ""`. Put the same whole number into 01, 02 and 03 to get
another casebook. Notebook 90 then reports `expected_measures_apply: false` and verifies only the run's own checks:
the expected measures belong to the shipped seed.

Next: `docs/31-manual-semantic-model-and-report.md`.
