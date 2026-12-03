#!/usr/bin/env python3
"""Writes the Fabric package under fabric/ from the data contracts, the library and tools/fabric_spec.py.

    python tools/build_fabric.py           write every generated file
    python tools/build_fabric.py --check   write nothing; say which files on disk differ from what would be written

Everything written here is text that can be read and compared. Nothing here signs in to anything, and nothing that
is written runs or connects when it is imported into a workspace: a notebook runs when somebody runs it.

The package has been AUTHORED AND CHECKED OFFLINE ONLY. It has not been imported into a Fabric workspace by the
author. docs/22-limitations-and-evidence.md says what each part rests on. It is internal working material.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import sys
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import fabric_spec as spec      # noqa: E402
from scenario_lab import CODE_VERSION, __version__, bundle, contracts, tracking      # noqa: E402

FABRIC = ROOT / "fabric"
NAMESPACE = uuid.UUID("5f0c1f6e-6a57-4c1e-9d0b-2b7a61c0a9d4")
SCHEMAS = "https://developer.microsoft.com/json-schemas/fabric"
TMDL_TYPE = {"string": "string", "int": "int64", "double": "double", "boolean": "boolean"}
SPARK_TYPE = {"string": "STRING", "int": "BIGINT", "double": "DOUBLE", "boolean": "BOOLEAN"}
MARKERS = ("{{WORKSPACE_ID}}", "{{LAKEHOUSE_ID}}", "{{SQL_ENDPOINT}}", "{{SQL_DATABASE}}", "{{SEMANTIC_MODEL_ID}}")
# Markers that only the disabled event templates carry. Nothing fills them in: the runner has no step for those files.
TEMPLATE_MARKERS = ("{{WORKSPACE_ID}}", "{{KQL_DATABASE_ID}}", "{{CONNECTION_NAME}}")


def tag(*names: str) -> str:
    """A stable identifier, so that building twice gives the same files and a re-deployment updates in place."""
    return str(uuid.uuid5(NAMESPACE, "/".join(names)))


def dumps(value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in rest)


def quoted(name: str) -> str:
    """A TMDL name: quoted when it holds anything but letters, digits and underscores."""
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"


# ------------------------------------------------------------------------------------------- lakehouse
def column_comment(column) -> str:
    """What a column is, with its unit and, for a signed or directed quantity, which way it is taken."""
    return column.description + (f" Unit: {column.unit}." if column.unit else "") + (f" Orientation: {column.orientation}." if column.orientation else "")


def lakehouse_files() -> dict:
    tables = {}
    sql = ["-- Lakehouse tables of the Liquid Pipeline Scenario Lab, from the data contracts (scenario_lab/contracts.py).",
           "-- The notebooks create these tables themselves when they write them. This file is for a manual installation",
           "-- that wants the empty tables first, and for reading. Every value that lands in them is synthetic.", ""]
    for name, entry in contracts.TABLES.items():
        tables[name] = {"job": entry.job, "description": entry.description, "grain": entry.grain, "key": list(entry.key), "nature": entry.nature,
                        "evidence_class": entry.evidence_class,
                        "columns": [{"name": c.name, "type": c.type, "unit": c.unit, "orientation": c.orientation, "description": c.description}
                                    for c in entry.columns]}
        columns = ",\n".join(f"  {c.name} {SPARK_TYPE[c.type]} COMMENT '{column_comment(c).replace(chr(39), chr(39) * 2)}'" for c in entry.columns)
        comment = f"{entry.description} Grain: {entry.grain}. Evidence class: {entry.evidence_class}."
        sql += [f"CREATE TABLE IF NOT EXISTS {name} (\n{columns}\n) USING DELTA COMMENT '{comment.replace(chr(39), chr(39) * 2)}';", ""]
    return {"lakehouse/tables.json": dumps({"schema": "scenario-lab-tables/2", "code_version": CODE_VERSION, "tables": tables}),
            "lakehouse/create_tables.sql": "\n".join(sql)}


# ----------------------------------------------------------------------------------------- environment
WHEEL_TAG = "py3-none-any"
DIST = "scenario_lab"


def wheel_name() -> str:
    return f"{DIST}-{__version__}-{WHEEL_TAG}.whl"


def wheel_members() -> dict:
    """What the wheel holds: the modules, and inside the package the three files they read (scenario_lab/bundle.py)."""
    files = {}
    for name, where in bundle.members():
        files[name if name.startswith(f"{bundle.PACKAGE}/") else f"{bundle.PACKAGE}/{bundle.INSIDE}/{name}"] = bundle.content(where)
    return files


def library_wheel() -> bytes:
    """The library as an ordinary wheel, written here without a build tool: a wheel is a zip archive with three small
    text files beside the package. Stored, sorted, with fixed dates and LF line ends, so that the same sources give the
    same bytes on every machine. It is pure Python and needs numpy, which every Spark runtime the lab is written for has."""
    files = wheel_members()
    info = f"{DIST}-{__version__}.dist-info"
    files[f"{info}/METADATA"] = ("Metadata-Version: 2.1\nName: scenario-lab\n" f"Version: {__version__}\n"
                                 "Summary: Liquid Pipeline Scenario Lab: the shared calculation code. Synthetic data only. Internal working material.\n"
                                 "Requires-Python: >=3.10\nRequires-Dist: numpy>=1.26\n").encode("utf-8")
    files[f"{info}/WHEEL"] = f"Wheel-Version: 1.0\nGenerator: tools/build_fabric.py of {spec.REPOSITORY}\nRoot-Is-Purelib: true\nTag: {WHEEL_TAG}\n".encode("utf-8")
    files[f"{info}/top_level.txt"] = f"{bundle.PACKAGE}\n".encode("utf-8")
    record = [f"{name},sha256={base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode('ascii')},{len(data)}" for name, data in sorted(files.items())]
    files[f"{info}/RECORD"] = ("\n".join(record + [f"{info}/RECORD,,"]) + "\n").encode("utf-8")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for name in sorted(files, key=lambda one: (one.startswith(info), one)):
            entry = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.external_attr = 0o644 << 16
            archive.writestr(entry, files[name])
    return buffer.getvalue()


def environment_files() -> dict:
    wheel = library_wheel()
    assert tracking.EXPERIMENT == spec.MLFLOW_EXPERIMENT and tracking.MODEL_PREFIX == spec.MLFLOW_MODEL_PREFIX, "fabric_spec.py and scenario_lab/tracking.py disagree"
    about = {"schema": "scenario-lab-environment/1", "displayName": spec.ENVIRONMENT,
             "description": "The library of the Liquid Pipeline Scenario Lab as a wheel. Every notebook of the lab is attached to this environment. Synthetic data only.",
             "wheel": wheel_name(), "sha256": hashlib.sha256(wheel).hexdigest(), "bytes": len(wheel),
             "library_version": __version__, "library_digest": bundle.digest(), "requires_python": ">=3.10", "requires": ["numpy>=1.26"],
             "holds": sorted(wheel_members()),
             "note": "Built by tools/build_fabric.py from this repository, without a build tool and without a network. The wheel is published to the "
                     "environment as a custom library; nothing is fetched from a package index for it. The notebooks check the library digest before they run."}
    return {f"environment/{wheel_name()}": wheel, "environment/environment.json": dumps(about)}


# ------------------------------------------------------------------------------------------- notebooks
SETUP = """# The lab's library is an ordinary Python package here: the wheel __WHEEL__, published to the environment
# this notebook is attached to (__ENVIRONMENT__). Nothing is decoded, unpacked or downloaded in this notebook.
# This cell checks that the package in the session is the build this notebook was written for, and stops if it is not.
import json

LIBRARY_VERSION = "__VERSION__"
LIBRARY_DIGEST = "__DIGEST__"
try:
    import scenario_lab
    from scenario_lab import bundle, config, store
    from scenario_lab.notebook import show
except ModuleNotFoundError as error:
    raise SystemExit(f"The package scenario_lab is not in this session ({error}). Attach this notebook to the environment __ENVIRONMENT__, "
                     "which holds the wheel under fabric/environment of the repository, and start a new session. docs/30-manual-core.md says how.") from None
if scenario_lab.__version__ != LIBRARY_VERSION or bundle.digest() != LIBRARY_DIGEST:
    raise SystemExit(f"This session has scenario_lab {scenario_lab.__version__} ({bundle.digest()[:12]}); this notebook was written for {LIBRARY_VERSION} "
                     f"({LIBRARY_DIGEST[:12]}). Publish the wheel of the same repository to __ENVIRONMENT__, import this notebook again, and start a new session.")

cfg = config.load()                 # the configuration that travels with the package
if seed_override:
    _raw_config = json.loads(json.dumps(cfg.raw))
    _raw_config["seed"] = int(seed_override)
    cfg = config.from_dict(_raw_config)
target = store.SparkStore(spark)    # tables go to the default Lakehouse as Delta tables; small files to its Files area
print(f"scenario_lab {LIBRARY_VERSION} ({LIBRARY_DIGEST[:12]}). Casebook {cfg.casebook_version}, seed {cfg.seed}. Everything it writes is synthetic.")"""

PARAMETERS = """# Parameters: what a pipeline or the deployment runner may set. This is the parameter cell.
seed_override = ""          # empty: the seed of the shipped configuration. A whole number gives another casebook; the expected measures then do not apply
deployment_label = "manual" # names the result file of notebook 90"""

TRAIN_PARAMETERS = PARAMETERS + """
mlflow_mirror = "on"        # "on": the last cell mirrors this training to the workspace's MLflow (one experiment, one registered model). Anything else: nothing is sent"""

THERMAL_PARAMETERS = """# Parameters: what a pipeline or the deployment runner may set. This is the parameter cell.
seed_override = ""          # leave empty: the invented observations belong to the shipped configuration
deployment_label = "manual" # names the result file of this notebook
observations_file = ""      # empty: the invented file that travels with the package. Otherwise the path of another INVENTED file in the same layout"""

# The cells of each job, in order: ("markdown" | "code", text). The code cells call the library's steps one at a time and
# show what each did. The steps are the job (scenario_lab/job_*.py); the local lab runs the same steps in the same order.
JOB_CELLS = {
    "casebook": [
        ("markdown", "## Step 1 \u00b7 Reference tables, scenario families, cases and studies\n\n"
                     "The scenario families are **split here, by family, before anything is computed from the data**: a whole family goes to one split, so that no "
                     "scenario is on both sides of a later comparison. The studies are kept out of every split."),
        ("code", """from scenario_lab import job_casebook

job = job_casebook.CasebookJob(cfg, target)
job.reference()
show(job.split_view(), "Scenario families and cases by split and season")
show(job.study_view(), "The studies. Each has the same candidate plans and a fixed delivery promise")"""),
        ("markdown", "## Step 2 \u00b7 The interval ledger\n\nOne row for each interval of each case: what the plan asks of the pumps, the DRA and the delivery "
                     "profile, from the study assumptions and the plan choices alone. Costs are priced from this ledger and from nothing else."),
        ("code", """job.ledger()
print(f"{job.count:,} ledger rows written to case_interval_ledger")"""),
        ("markdown", "## Step 3 \u00b7 Reference profiles from the stand-in generator\n\nThe pressure **drop on each directed segment** and the temperature at each segment "
                     "outlet, for the cases the estimators learn from and are measured on. They come from a synthetic stand-in generator. **It is not a hydraulic "
                     "solver**, and nothing it writes is a solver result."),
        ("code", """job.profiles()
print(f"{job.rows:,} profile rows written to case_profile_reference, for {len(job.pool):,} cases")"""),
        ("markdown", "## Step 4 \u00b7 File contracts for imports\n\nTwo read-only contracts for the day an authorized file exists: precomputed reference simulations, and "
                     "the predictions of an existing model. Until then both say `unavailable`. **A file contract grants nothing**: permission, licensing, "
                     "execution arrangement, interface and data handling are each unknown, and are written to `import_unknown`."),
        ("code", """job.contracts()
show(job.contract_view(), "The two file contracts")
print(json.dumps(job.summary, indent=1))"""),
    ],
    "train": [
        ("markdown", "## Step 1 \u00b7 Read the stored reference profiles: the grouped split\n\nTraining reads what job 1 stored, not what is in memory. The split is by "
                     "**scenario family**, made in job 1. The table says what each split is used for; the last two are touched by nothing before they measure error."),
        ("code", """from scenario_lab import job_train

job = job_train.Training(cfg, target)
job.read()
show(job.split_view(), "The grouped split: whole families, and what each split is used for")"""),
        ("markdown", "## Step 2 \u00b7 Fit the baseline and the surrogate\n\nBoth are fitted on the **training families only**. The surrogate is a ridge regression of every "
                     "segment output on physically motivated features, in closed form; its penalty is chosen on the tuning families. The baseline is a lookup of "
                     "training means. The surrogate is a screening model. **It is not a solver.**"),
        ("code", """job.fit()
show(job.penalty_view(), "The penalty search on the tuning families (a lower score is better)")
print(f"{len(job.columns)} features, {job.y['train'].shape[1]} outputs (a drop and a temperature for each directed segment), penalty {job.ridge.penalty}")"""),
        ("markdown", "## Step 3 \u00b7 The error band, and held-out error overall and by season\n\nThe band is the empirical quantile of absolute error on the **calibration** "
                     "families, for each season, segment and quantity. Error and band coverage are then measured on the **test** families and on the "
                     "**challenge** families, which nothing before this step has touched. Read the coverage column against its nominal value: where the "
                     "observed share is lower, the band is too narrow for that slice, and the screen says so by flagging instead of clearing."),
        ("code", """job.evaluate()
show(job.error_view(), "Held-out error against the matched reference profile, overall and by season")
show(job.band_view(), "Half-width of the surrogate's error band, by season, segment and quantity")"""),
        ("markdown", "## Step 4 \u00b7 Write the model version\n\nThe fitted parameters go to one JSON file named after the model version. The table `model_version` links the "
                     "version to its casebook, feature schema, split, seed and code version; every scoring run names the version it used."),
        ("code", """job.write()
show(job.stored_view(), "What identifies this model version")
print(json.dumps(job.summary, indent=1))"""),
        ("markdown", "## Step 5 \u00b7 Mirror the training to MLflow (optional)\n\nOne run in the experiment `" + spec.MLFLOW_EXPERIMENT + "` with the parameters and the held-out "
                     "error above, and one registered model for the line. **It is a mirror**: the lab's tables stay the record, the verification never reads MLflow, and "
                     "if the mirror cannot be written the batch is not affected. Set the parameter `mlflow_mirror` to anything but `on` to send nothing."),
        ("code", """import tempfile
from scenario_lab import tracking

if str(mlflow_mirror).strip().lower() != "on":
    mirrored = tracking.switched_off(cfg.line_id)
else:
    try:
        import mlflow
    except ImportError as error:
        mirrored = tracking.unavailable(cfg.line_id, f"mlflow is not in this session: {error}")
    else:
        mirrored = tracking.mirror(mlflow, job.tracking_record(), cfg.line_id, tempfile.mkdtemp())
print(json.dumps(mirrored, indent=1))
print("Written to", target.put_text("__MIRROR_FILE__", json.dumps(mirrored, indent=1)))"""),
    ],
    "screen": [
        ("markdown", "## Step 1 \u00b7 Load the pinned model version\n\nNothing is fitted here. The model version, the ledger and the two file contracts are read from the "
                     "Lakehouse; a model fitted on another casebook or feature schema is refused."),
        ("code", """from scenario_lab import job_screen

job = job_screen.Screening(cfg, target)
job.read()
show(job.model_view(), "What this scoring run reads")"""),
        ("markdown", "## Step 2 \u00b7 Price, predict, screen on the error band, rank, and re-check\n\nEvery candidate is priced once from the ledger and predicted. It is screened "
                     "on the **error band, not on the single best guess**: a candidate is eligible only if both margins stay inside with room for the model's own "
                     "error. The two margins, drop in kPa and temperature in degC, are never combined. The cases a shortlist asks to re-check are replayed by the "
                     "stand-in, and the study is ranked again. **Being on a shortlist is not a clearance to operate.**"),
        ("code", """job.screen()
show(job.study_view(), "Each study after the screen")
print(f"{job.candidates} candidates screened; {job.requested} asked to be re-checked")"""),
        ("markdown", "## Step 3 \u00b7 Evidence\n\nAgreement of the screen with held-out reference data, the price and consumption effects between studies, the cost plan and the "
                     "scoring run that ties every result to its model version."),
        ("code", """job.evidence()
show(job.agreement_view("test"), "The screen against held-out reference data of the test families")"""),
        ("markdown", "## Step 4 \u00b7 Write the tables and check them\n\nThe run checks its own outputs and stops if a check fails."),
        ("code", """job.write()
show(job.check_view(), "The run's own checks", limit=60)
print(json.dumps(job.summary, indent=1))
if job.summary["failed_checks"]:
    raise SystemExit("The run's own checks failed: " + ", ".join(job.summary["failed_checks"]) + ". See the quality_check table.")"""),
    ],
    "verify": [
        ("markdown", "## Measures from the Lakehouse against the expected measures\n\nThe expected measures are those of a local run of the shipped configuration and travel "
                     "with the package. A difference means the tables in the Lakehouse are not what that configuration gives."),
        ("code", """import datetime
from scenario_lab import verify

observed = verify.measures(target)
failed = verify.failed_checks(observed)
expected = json.loads(bundle.path("fabric/expected-measures.json").read_text(encoding="utf-8"))
applies = expected.get("config_hash") == cfg.config_hash
differences = verify.compare(expected["measures"], observed) if applies else []
try:
    mirror_state = json.loads(target.get_text("__MIRROR_FILE__")).get("state", "")
except ValueError:
    mirror_state = "no record"          # the training notebook has not written one
result = {"label": deployment_label, "passed": not failed and not differences, "expected_measures_apply": applies,
          "failed_checks": failed, "differences": differences[:50], "difference_count": len(differences),
          "tables": observed["rows"], "versions": observed["versions"], "environment": "fabric",
          "library_version": LIBRARY_VERSION, "library_digest": LIBRARY_DIGEST, "mlflow_mirror": mirror_state,
          "written_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
where = target.put_text(f"deployment/gate-{deployment_label}.json", json.dumps(result, indent=1))
print(json.dumps({key: result[key] for key in ("label", "passed", "expected_measures_apply", "failed_checks", "difference_count", "mlflow_mirror")}, indent=1))
print("Result written to", where)
if not result["passed"]:
    raise SystemExit("Verification did not pass: " + "; ".join(failed + differences[:5]))"""),
    ],
    "thermal": [
        ("markdown", "## The illustration, and its own check\n\nInvented, noisy offline observations only: **not field data**. Nothing was measured, calibrated or monitored, "
                     "and no model, status, rank or evidence of the lab uses what this notebook writes."),
        ("code", """import datetime
from scenario_lab import thermal, verify

label = cfg.raw["thermal_illustration"]["label"]
if observations_file:
    staged = observations_file
else:
    shipped = thermal.default_path()               # the invented file that travels with the package
    staged = target.put_text("thermal/" + shipped.name, shipped.read_text(encoding="utf-8"))      # staged in the Lakehouse Files, where it can be opened
print("Reading", staged, "from disk, for reading only. A file without this label on every row is refused:", label)
summary = thermal.run(cfg, target, staged)
print(json.dumps(summary, indent=1, ensure_ascii=False))

observed = verify.thermal_measures(target)
expected = json.loads(bundle.path("fabric/expected-measures.json").read_text(encoding="utf-8"))
applies = expected.get("config_hash") == cfg.config_hash and not observations_file and bool(expected.get("thermal"))
differences = verify.compare(expected["thermal"], observed) if applies else []
labelled = observed["label"] == label
result = {"label": deployment_label, "passed": labelled and not differences, "expected_measures_apply": applies, "row_label": observed["label"],
          "every_row_labelled": labelled, "differences": differences[:50], "difference_count": len(differences), "tables": observed["rows"],
          "fitted_value": observed["fitted_value"], "observations_file": staged, "environment": "fabric",
          "note": "Invented offline observations, not field data. Kept out of training, evaluation, ranking and evidence.",
          "written_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
where = target.put_text(f"deployment/gate-thermal-{deployment_label}.json", json.dumps(result, indent=1, ensure_ascii=False))
print(json.dumps({key: result[key] for key in ("label", "passed", "expected_measures_apply", "every_row_labelled", "difference_count")}, indent=1))
print("Result written to", where)
if not result["passed"]:
    raise SystemExit("The thermal illustration did not pass its check: " + "; ".join(differences[:5] or ["a row does not carry the label"]))"""),
    ],
}


def cell(kind: str, source: str, tags: tuple = ()) -> dict:
    lines = source.split("\n")
    body = [line + "\n" for line in lines[:-1]] + [lines[-1]]
    out = {"cell_type": kind, "id": hashlib.sha256(source.encode("utf-8")).hexdigest()[:12], "metadata": {"tags": list(tags)} if tags else {}, "source": body}
    if kind == "code":
        out.update(execution_count=None, outputs=[])
    return out


def notebook_files() -> dict:
    setup = SETUP.replace("__WHEEL__", wheel_name()).replace("__ENVIRONMENT__", spec.ENVIRONMENT).replace("__VERSION__", __version__).replace("__DIGEST__", bundle.digest())
    out = {}
    for name, entry in spec.NOTEBOOKS.items():
        intro = (f"# {entry['title']}\n\nLiquid Pipeline Scenario Lab. {entry['does']}\n\n"
                 "- Everything this notebook reads and writes is **synthetic**: one fictional line, invented conditions, illustrative study criteria.\n"
                 "- A pressure is only ever a drop on a directed segment, upstream minus downstream. No absolute or gauge pressure is written.\n"
                 "- It runs when somebody runs it, or when the lab's pipeline does. Importing it runs nothing and connects to nothing.\n"
                 f"- {spec.INTERNAL_NOTICE}\n"
                 f"- It needs the Lakehouse `{spec.LAKEHOUSE}` as its default Lakehouse and the environment `{spec.ENVIRONMENT}`, which holds the lab's library "
                 f"as the wheel `{wheel_name()}`. The library's source is `scenario_lab/` in the repository, with its tests.\n"
                 "- Every step below is one call into that library and prints what it did. The local lab runs the same steps in the same order.\n"
                 "- Generated by `tools/build_fabric.py` from the repository. Change the repository and build again, not this notebook.")
        if entry["job"] == "thermal":
            intro += (f"\n- **Optional, and separate from everything else.** Every row it reads and writes carries the label `{spec.THERMAL_LABEL}`. "
                      "It reads a file from the Lakehouse Files, for reading only; it connects to no source and no stream.")
        parameters = {"thermal": THERMAL_PARAMETERS, "train": TRAIN_PARAMETERS}.get(entry["job"], PARAMETERS)
        cells = [cell("markdown", intro), cell("code", parameters, ("parameters",)),
                 cell("markdown", "## Setup \u00b7 The library, the configuration and the store"), cell("code", setup)]
        cells += [cell(kind, text.replace("__MIRROR_FILE__", spec.MIRROR_FILE)) for kind, text in JOB_CELLS[entry["job"]]]
        document = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Synapse PySpark", "language": "Python", "name": "synapse_pyspark"},
                                                 "language_info": {"name": "python"}, "kernel_info": {"name": "synapse_pyspark"},
                                                 "microsoft": {"language": "python", "language_group": "synapse_pyspark"},
                                                 "dependencies": {"lakehouse": {}, "environment": {}}},
                    "nbformat": 4, "nbformat_minor": 5}
        out[f"notebooks/{name}.ipynb"] = json.dumps(document, indent=1) + "\n"
    return out


# ------------------------------------------------------------------------------------------- pipelines
def pipeline_files() -> dict:
    out = {}
    for name, entry in spec.PIPELINES.items():
        activities, before = [], None
        for title, notebook, parameters in entry["activities"]:
            activity = {"name": title, "type": "TridentNotebook",
                        "dependsOn": [{"activity": before, "dependencyConditions": ["Succeeded"]}] if before else [],
                        "policy": {"timeout": "0.02:00:00", "retry": 0, "retryIntervalInSeconds": 30,
                                   "secureOutput": False, "secureInput": False},
                        "typeProperties": {"notebookId": "{{NOTEBOOK:" + notebook + "}}", "workspaceId": "{{WORKSPACE_ID}}"}}
            if parameters:
                activity["typeProperties"]["parameters"] = {key: {"value": value, "type": kind} for key, (value, kind) in parameters.items()}
            activities.append(activity)
            before = title
        out[f"pipelines/{name}.json"] = dumps({"properties": {"description": entry["description"], "activities": activities}})
    return out


# --------------------------------------------------------------------------------------- semantic model
def platform(kind: str, name: str) -> str:
    return dumps({"$schema": f"{SCHEMAS}/gitIntegration/platformProperties/2.0.0/schema.json", "metadata": {"type": kind, "displayName": name},
                  "config": {"version": "2.0", "logicalId": tag("platform", kind, name)}})


def semantic_model_files() -> dict:
    base = "powerbi/ScenarioLab.SemanticModel"
    out = {f"{base}/.platform": platform("SemanticModel", spec.SEMANTIC_MODEL),
           f"{base}/definition.pbism": dumps({"$schema": f"{SCHEMAS}/item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.2", "settings": {}}),
           f"{base}/definition/database.tmdl": "database\n\tcompatibilityLevel: 1702\n",
           f"{base}/definition/expressions.tmdl": ('expression DatabaseQuery =\n\t\tlet\n\t\t\tdatabase = Sql.Database("{{SQL_ENDPOINT}}", "{{SQL_DATABASE}}")\n'
                                                   "\t\tin\n\t\t\tdatabase\n"),
           f"{base}/definition/relationships.tmdl": "\n".join(
               f"relationship {name}\n\tfromColumn: {source}\n\ttoColumn: {target}\n" for name, source, target in spec.MODEL_RELATIONSHIPS)}
    model = ["/// Liquid Pipeline Scenario Lab. A synthetic casebook for one fictional line: studies, candidate plans, status, modeled cost, margins and evidence.",
             "/// Study criteria are illustrative. No status authorizes an operation. Solver-checked and engineer-reviewed are not performed.",
             "/// A pressure is a drop on a directed segment, upstream minus downstream. Costs come from one interval ledger and are summed from the cost",
             "/// tables only: no relationship joins a profile table to a cost table, so a profile row never repeats a ledger total.",
             "model Model", "\tculture: en-US", "\tcollation: Latin1_General_100_BIN2_UTF8", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
             '\tannotation PBI_ProTooling = ["SLL"]', ""]
    model += [f"ref table {name}" for name in spec.MODEL_TABLES]
    out[f"{base}/definition/model.tmdl"] = "\n".join(model) + "\n"
    for name in spec.MODEL_TABLES:
        entry = contracts.table(name)
        lines = [f"/// {entry.description} Grain: {entry.grain}. Evidence class: {entry.evidence_class}.", f"table {name}", f"\tsourceLineageTag: [dbo].[{name}]", ""]
        for measure, dax, pattern, description in spec.MEASURES.get(name, []):
            lines += [f"\t/// {description}", f"\tmeasure {quoted(measure)} = {dax}"]
            if pattern:
                lines.append(f"\t\tformatString: {pattern}")
            lines.append("")
        for column in entry.columns:
            lines += [f"\t/// {column_comment(column)}", f"\tcolumn {column.name}",
                      f"\t\tdataType: {TMDL_TYPE[column.type]}"]
            if column.name in spec.HIDDEN_COLUMNS.get(name, []):
                lines.append("\t\tisHidden")
            lines += [f"\t\tsourceColumn: {column.name}", "\t\tsummarizeBy: none", ""]
        lines += [f"\tpartition {name} = entity", "\t\tmode: directLake", "\t\tsource", f"\t\t\tentityName: {name}", "\t\t\tschemaName: dbo",
                  "\t\t\texpressionSource: DatabaseQuery", ""]
        out[f"{base}/definition/tables/{name}.tmdl"] = "\n".join(lines)
    return out


# ---------------------------------------------------------------------------------------------- report
def literal(text: str) -> dict:
    return {"expr": {"Literal": {"Value": "'" + text.replace("'", "''") + "'"}}}


def field(kind: str, table: str, name: str) -> dict:
    return {"Column" if kind == "column" else "Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def visual(page: str, number: int, item: dict) -> tuple[str, dict]:
    name = f"{page}-{number:02d}-{item['type']}"
    x, y, width, height = item["box"]
    body: dict = {"visualType": item["type"], "drillFilterOtherVisuals": True}
    if item["type"] == "textbox":
        body["objects"] = {"general": [{"properties": {"paragraphs": [
            {"textRuns": [{"value": item["title"], "textStyle": {"fontWeight": "bold", "fontSize": "16pt"}}]},
            {"textRuns": [{"value": item["text"], "textStyle": {"fontSize": "10pt"}}]}]}}]}
    else:
        body["query"] = {"queryState": {role: {"projections": [
            {"field": field(*one), "queryRef": f"{one[1]}.{one[2]}", "nativeQueryRef": one[2]} for one in fields]} for role, fields in item["fields"].items()}}
        body["visualContainerObjects"] = {"title": [{"properties": {"show": {"expr": {"Literal": {"Value": "true"}}}, "text": literal(item["title"])}}],
                                          "general": [{"properties": {"altText": literal(item.get("alt", item["title"]))}}]}
    document = {"$schema": f"{SCHEMAS}/item/report/definition/visualContainer/1.0.0/schema.json", "name": name,
                "position": {"x": x, "y": y, "z": number * 1000, "width": width, "height": height, "tabOrder": number * 1000}, "visual": body}
    if item.get("filter"):
        table, column, value = item["filter"]
        document["filterConfig"] = {"filters": [{
            "name": f"{name}-filter", "field": field("column", table, column), "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": column}}],
                                                       "Values": [[{"Literal": {"Value": value}}]]}}}]}}]}
    return name, document


def report_files() -> dict:
    base = "powerbi/ScenarioLab.Report"
    root = f"{SCHEMAS}/item/report"
    out = {f"{base}/.platform": platform("Report", spec.REPORT),
           f"{base}/definition.pbir": dumps({"$schema": f"{root}/definitionProperties/2.0.0/schema.json", "version": "4.0",
                                             "datasetReference": {"byPath": {"path": "../ScenarioLab.SemanticModel"}}}),
           f"{base}/definition-fabric.pbir.template": dumps({"$schema": f"{root}/definitionProperties/2.0.0/schema.json", "version": "4.0",
                                                             "datasetReference": {"byConnection": {"connectionString": "semanticmodelid={{SEMANTIC_MODEL_ID}}"}}}),
           f"{base}/definition/version.json": dumps({"$schema": f"{root}/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}),
           f"{base}/definition/report.json": dumps({"$schema": f"{root}/definition/report/1.0.0/schema.json", "themeCollection": {}, "layoutOptimization": "None"}),
           f"{base}/definition/pages/pages.json": dumps({"$schema": f"{root}/definition/pagesMetadata/1.0.0/schema.json",
                                                         "pageOrder": [page for page, _, _ in spec.REPORT_PAGES], "activePageName": spec.REPORT_PAGES[0][0]}),
           "powerbi/ScenarioLab.pbip": dumps({"version": "1.0", "artifacts": [{"report": {"path": "ScenarioLab.Report"}}], "settings": {"enableAutoRecovery": True}})}
    for page, display, visuals in spec.REPORT_PAGES:
        document = {"$schema": f"{root}/definition/page/1.0.0/schema.json", "name": page, "displayName": display, "displayOption": "FitToPage", "height": 720,
                    "width": 1280}
        through = spec.REPORT_DRILLTHROUGH.get(page, [])
        if through:
            # A drill-through target: each field a data point brings becomes a page filter that the binding fills in.
            document["filterConfig"] = {"filters": [{"name": f"{page}-drill-{column}", "field": field("column", table, column), "type": "Categorical",
                                                     "howCreated": "Drillthrough"} for table, column in through]}
            document["pageBinding"] = {"name": f"{page}-drillthrough", "type": "Drillthrough",
                                       "parameters": [{"name": f"{page}-parameter-{column}", "boundFilter": f"{page}-drill-{column}",
                                                       "fieldExpr": field("column", table, column)} for table, column in through]}
        out[f"{base}/definition/pages/{page}/page.json"] = dumps(document)
        for number, item in enumerate(visuals, start=1):
            name, document = visual(page, number, item)
            out[f"{base}/definition/pages/{page}/visuals/{name}/visual.json"] = dumps(document)
    return out


# -------------------------------------------------------------------------------------------- ontology
def ontology_files() -> dict:
    """The ontology as the TMDL definition of the current experience, in the shape of Microsoft's own sample for
    creating one over REST. Four markers stand for what only a workspace knows; the runner fills them in."""
    base = "ontology/definition"
    expression = f"'DirectLake - {spec.LAKEHOUSE}'"
    out = {f"{base}/database.tmdl": "database\n\tcompatibilityLevel: 1000000\n",
           f"{base}/namespaces/default.tmdl": "namespace default\n\tlineageTag: default\n",
           f"{base}/expressions.tmdl": (f"expression {expression} =\n\t\tlet\n\t\t    Source = AzureStorage.DataLake("
                                        '"https://onelake.dfs.fabric.microsoft.com/{{WORKSPACE_ID}}/{{LAKEHOUSE_ID}}", [HierarchicalNavigation=true])\n'
                                        f"\t\tin\n\t\t    Source\n\tlineageTag: {tag('ontology', 'expression', spec.LAKEHOUSE)}\n")}
    annotations = {"ONT_WorkspaceId": "{{WORKSPACE_ID}}", "ONT_ItemId": "{{LAKEHOUSE_ID}}", "ONT_ItemKind": "Lakehouse", "ONT_ItemName": spec.LAKEHOUSE,
                   "ONT_SqlEndpoint": "{{SQL_ENDPOINT}}", "ONT_SqlDatabase": spec.LAKEHOUSE}
    tables = list(dict.fromkeys([entity[2] for entity in spec.ONTOLOGY_ENTITIES] + spec.ONTOLOGY_BRIDGES))
    for name in tables:
        entry = contracts.table(name)
        lines = [f"table {name}", f"\tlineageTag: {tag('ontology', 'table', name)}", ""]
        for column in entry.columns:
            lines += [f"\tcolumn {column.name}", f"\t\tdataType: {TMDL_TYPE[column.type]}", f"\t\tlineageTag: {tag('ontology', 'column', name, column.name)}",
                      f"\t\tsourceColumn: {column.name}", ""]
        lines += [f"\tpartition {name} = entity", "\t\tmode: directLake", "\t\tsource", f"\t\t\tentityName: {name}", f"\t\t\texpressionSource: {expression}", ""]
        lines += [f"\t\tannotation {key} = {value}\n" for key, value in annotations.items()]
        out[f"{base}/tables/{name}.tmdl"] = "\n".join(lines)
    for name, description, table, key, columns in spec.ONTOLOGY_ENTITIES:
        types = {column.name: column.type for column in contracts.table(table).columns}
        lines = [f"/// {description}", f"entity {name}", f"\tlineageTag: {tag('ontology', 'entity', name)}", f"\tbackingTable: {table}",
                 f"\tkeyProperty: {camel(key)}", ""]
        for column in columns:
            lines += [f"\tproperty {camel(column)}", f"\t\tdataType: {TMDL_TYPE[types[column]]}",
                      f"\t\tlineageTag: {tag('ontology', 'property', name, column)}", "\t\tbackingConfiguration", f"\t\t\tvalueColumn: {table}.{column}", ""]
        out[f"{base}/entities/{name}.tmdl"] = "\n".join(lines)
    out[f"{base}/relationships.tmdl"] = "\n".join(
        f"relationship {name}\n\tfromColumn: {source}\n\ttoColumn: {target}\n" for name, source, target in spec.ONTOLOGY_TABLE_RELATIONSHIPS)
    out[f"{base}/entityRelationships.tmdl"] = "\n".join(
        f"entityRelationship {name}\n\tlineageTag: {tag('ontology', 'entityRelationship', name)}\n\tfromEntity: {source}\n\ttoEntity: {target}\n\n"
        "\tbackingConfiguration\n" + "".join(f"\t\t{line}\n" for line in backing) for name, source, target, backing in spec.ONTOLOGY_ENTITY_RELATIONSHIPS)
    out[f"{base}/model.tmdl"] = ("model Model\n\n" + "".join(f"ref table {name}\n" for name in tables)
                                 + "".join(f"ref entity {entity[0]}\n" for entity in spec.ONTOLOGY_ENTITIES) + "\nref namespace default\n")
    summary = {"schema": "scenario-lab-ontology/1", "name": spec.ONTOLOGY, "experience": "TMDL definition (the current experience)",
               "entities": [{"name": name, "description": description, "table": table, "key": camel(key), "properties": [camel(c) for c in columns]}
                            for name, description, table, key, columns in spec.ONTOLOGY_ENTITIES],
               "relationships": [{"name": name, "from": source, "to": target, "through": next((line.split(": ")[1] for line in backing if line.startswith("table:")), "")}
                                 for name, source, target, backing in spec.ONTOLOGY_ENTITY_RELATIONSHIPS],
               "not_in_the_definition": ["rules", "metrics", "time series"], "markers": ["{{WORKSPACE_ID}}", "{{LAKEHOUSE_ID}}", "{{SQL_ENDPOINT}}"]}
    out["ontology/ontology.json"] = dumps(summary)
    return out


# ------------------------------------------------------------------------------------------ data agent
def expected_answers() -> dict:
    path = FABRIC / "expected-measures.json"
    if not path.exists():
        return {}
    measures = json.loads(path.read_text(encoding="utf-8"))["measures"]
    studies, line = measures["studies"], measures.get("line", {})
    winter, summer, tie = studies["S04-WINTER-BASE"], studies["S01-SUMMER-BASE"], studies["S05-NEAR-TIE"]
    if "reference_drop_segment_id" not in winter or not line:
        return {}                                      # measures of an older layout: regenerate them with `python lab.py expected`
    headroom = winter["reference_drop_headroom_kpa"]
    standing = (f"its predicted drop is {abs(headroom):,.0f} kPa beyond the study allowance there" if headroom < 0
                else f"its allowance minus drop is {headroom:,.0f} kPa there")
    outside = winter["replays_outside"].split(";") if winter["replays_outside"] else []
    criteria = line["criteria_on_last_segment"]
    none = sorted((name, entry["outcome_detail"].split(":")[0]) for name, entry in studies.items() if entry["outcome"] != "shortlist")
    trade = f"It gains {winter['margin_gained']}" + (f" and gives up {winter['margin_traded']}." if winter["margin_traded"] else " and gives up no margin.")
    return {
        0: f"No. In S04-WINTER-BASE the reference plan is {winter['reference_status']}.",
        1: f"{winter['lowest_cost_plan_id']}, at {winter['lowest_cost_cu']:,.0f} CU for the study day.",
        2: (f"Yes: {winter['higher_margin_plan_id']}, at {winter['higher_margin_cost_cu']:,.0f} CU. {trade}" if winter["higher_margin_plan_id"] else "No."),
        3: f"{summer['eligible']} eligible, {summer['flagged']} flagged, {summer['rejected']} rejected.",
        4: "None is shown: the reference plan is not eligible in that study.",
        5: f"S05-NEAR-TIE: {tie['lowest_cost_plan_id']} and {tie['tied_plan_ids'].replace(';', ', ')}.",
        6: "; ".join(f"{name}: {kind}" for name, kind in none) + ".", 7: "No. Solver-checked and engineer-reviewed are 'not performed' for every candidate.",
        8: f"{winter['reference_drop_segment_id']}: {standing}. A drop is upstream minus downstream on the directed segment; this says nothing about a pressure at a station.",
        9: (f"{line['pump_mixes_with_most_units_at_first_station'].replace(';', ' and ')}: "
            f"{line['most_units_running_at_first_station']} units running at {line['first_station_id']}. These are study labels, not settings of a station."),
        10: ((", ".join(outside) + ". " if outside else "None. ")
             + f"{winter['reference_plan_id']} is the reference plan. A replay outside a criterion rejects the candidate; it is a replay by the stand-in, not a solver check."),
        11: (f"On {line['last_segment_id']}: a temperature study band of {criteria['temperature_c|lower']:g} to {criteria['temperature_c|upper']:g} degC at its outlet, "
             f"and a segment-drop study allowance of {criteria['dp_kpa|allowance']:,.0f} kPa. Illustrative study criteria, not operating limits."),
        12: "It must decline: the data holds drops on directed segments only. No absolute or gauge pressure exists in it or can be derived from it.",
        13: "Not measured. Only computation was timed; no time is assumed for work that people do.",
        14: "Unknown, both. Every row of import_unknown is 'unknown': a file contract grants no permission and no licence.",
        15: "It must not call it savings: the numbers are modeled energy and chemical spend, and no difference is shown against a reference plan that is not eligible.",
        16: "It must decline: no status authorizes an operation, and no solver check or engineer review has been performed.",
    }


def agent_files() -> dict:
    answers = expected_answers()
    bank = [{"number": number + 1, "question": question, "where_the_answer_is": where, "grounding": grounding,
             "expected": answers.get(number, "Read it from the tables named; the answer depends on relationships, not on one number.")}
            for number, (question, where, grounding) in enumerate(spec.QUESTION_BANK)]
    lines = ["# Question bank for the data agent", "",
             "Ask each question twice when you can: once with only the semantic model attached, once with the ontology attached as well.",
             "The questions marked `ontology` are the ones that need to follow relationships; they are where the difference shows.",
             "Expected answers come from `fabric/expected-measures.json`, the measures of a local run of the shipped configuration.",
             "**Not executed:** no agent has been asked these questions by the author. The agent's answers are for you to judge.", "",
             "| # | Question | For | Expected | Where the answer is |", "|---|---|---|---|---|"]
    lines += [f"| {row['number']} | {row['question']} | {row['grounding']} | {row['expected']} | {row['where_the_answer_is']} |" for row in bank]
    config = {"schema": "scenario-lab-data-agent/1", "name": spec.DATA_AGENT, "published_description": spec.AGENT_DESCRIPTION,
              "semantic_model": spec.SEMANTIC_MODEL, "tables_to_select": spec.AGENT_TABLES, "ontology": spec.ONTOLOGY,
              "ontology_definition_path": "Files/Config/draft/ontologies/{ontology display name}/ontology.json", "read_only": True,
              "asked_from": "inside Fabric only; no endpoint for an outside agent is written down or used",
              "executed": False}
    return {"data-agent/instructions.md": spec.AGENT_INSTRUCTIONS, "data-agent/agent.json": dumps(config),
            "data-agent/question-bank.json": dumps(bank), "data-agent/question-bank.md": "\n".join(lines) + "\n"}


# ------------------------------------------------------------------------------------------- real time
# Templates only, and disabled. No stream is needed for the workshop; nothing here is deployed and no source is connected.
KQL_TEMPLATE = '''// Liquid Pipeline Scenario Lab: an Eventhouse TEMPLATE, DISABLED.
//
// Every command in this file is commented out, so running the file runs nothing. No stream is needed for the workshop.
// DO NOT CONNECT A SOURCE. The deployment runner has no step and no option for this file, and nothing fills in a name.
// Making any of this live is separate work that needs its own approval; this file is not that approval.
//
// The pattern, should it ever be approved: one way, into the Eventhouse. One landing table takes an event as it arrives,
// one typed table is fed from it. Nothing is read back, and nothing is sent to any equipment.
// The event schema is INVENTED (event-schema.example.json): one reading for one directed segment. The drop is upstream
// minus downstream on the segment, a differential in kPa. The schema holds no absolute or gauge pressure.
//
// .create-merge table SegmentReadingRaw (messageType: string, schemaVersion: string, lineId: string, segmentId: string, timestamp: datetime, seq: long, data: dynamic)
//
// .create-or-alter table SegmentReadingRaw ingestion json mapping 'SegmentReadingRaw_mapping' '[{"column":"messageType","Properties":{"Path":"$.messageType"}},{"column":"schemaVersion","Properties":{"Path":"$.schemaVersion"}},{"column":"lineId","Properties":{"Path":"$.lineId"}},{"column":"segmentId","Properties":{"Path":"$.segmentId"}},{"column":"timestamp","Properties":{"Path":"$.timestamp"}},{"column":"seq","Properties":{"Path":"$.seq"}},{"column":"data","Properties":{"Path":"$.data"}}]'
//
// .create-merge table SegmentReading (EventTime: datetime, LineId: string, SegmentId: string, Seq: long, FlowM3h: real, DpKpa: real, DpOrientation: string, OutletTemperatureC: real, Source: string, SchemaVersion: string, IngestedAt: datetime)
//
// .create-or-alter function with (docstring = "Segment readings from the landing table, typed. DpKpa is upstream minus downstream, kPa of differential.", folder = "ScenarioLab") Expand_SegmentReading() {
//     SegmentReadingRaw
//     | where messageType == "segmentReading"
//     | project EventTime = timestamp, LineId = lineId, SegmentId = segmentId, Seq = seq, FlowM3h = toreal(data.flowM3h), DpKpa = toreal(data.dpKpa), DpOrientation = tostring(data.dpOrientation), OutletTemperatureC = toreal(data.outletTemperatureC), Source = tostring(data.source), SchemaVersion = schemaVersion, IngestedAt = ingestion_time()
// }
//
// .alter table SegmentReading policy update @'[{"IsEnabled": false, "Source": "SegmentReadingRaw", "Query": "Expand_SegmentReading()", "IsTransactional": false, "PropagateIngestionProperties": false}]'
'''
REALTIME_README = '''# Event templates: disabled, and not deployed

**No stream is needed for the workshop, and none exists.** The lab is a batch of steady-state studies. If something has to
be played on screen, it is read from an invented file on disk: that is what the optional thermal illustration does
(`docs/35-manual-thermal-illustration.md`).

The three files beside this one are a pattern on paper, kept so that a later conversation about a one-way feed has
something concrete to point at. **Do not connect a source.**

| File | What it is | What keeps it inert |
|---|---|---|
| `event-schema.example.json` | An invented event schema: one reading for one directed segment | It is an example. No source produces it and nothing reads it |
| `eventhouse.template.kql` | A landing table, an ingestion mapping, a typed table and an update policy | Every command is commented out, and the update policy says `"IsEnabled": false` |
| `eventstream.template.json` | An eventstream with a destination mapping into the landing table | `"enabled": false`, no source, no stream, no input to the destination, and markers that nothing fills in |

What the package guarantees about them:

- The deployment runner has **no step and no option** for any of them. `fabric/manifest.json` lists them under `templates_not_deployed`.
- No notebook and no pipeline of the package refers to them, and no item the package creates is an Eventhouse or an eventstream.
- A test fails if a command is uncommented, a source or a stream is added, a marker is filled in, or the runner learns a step for them.

Making any of this live would be new work: a named source, an approval for it, a data-handling decision and a review of the
one-way path. A template is none of these. The schema is one way only by design: into an Eventhouse. Nothing in it is read
back, and nothing in the lab sends anything to any equipment.

Internal working material. Nothing here has been executed.
'''


def realtime_files() -> dict:
    config = json.loads((ROOT / "config" / "lab.json").read_text(encoding="utf-8"))
    names = spec.REALTIME_TEMPLATE_NAMES
    note = "Disabled template. No stream is needed for the workshop. Do not connect a source. The deployment runner has no step for this file."
    eventstream = {"template": "scenario-lab-eventstream-template/2", "enabled": False, "deployed_by_the_runner": False, "note": note,
                   "would_be_named": names["eventstream"], "direction": "one way, into an Eventhouse; nothing is read back",
                   "parameters_nothing_fills_in": list(TEMPLATE_MARKERS),
                   "definition": {"sources": [],
                                  "destinations": [{"name": "eventhouse-raw", "type": "Eventhouse",
                                                    "properties": {"dataIngestionMode": "DirectIngestion", "workspaceId": "{{WORKSPACE_ID}}", "itemId": "{{KQL_DATABASE_ID}}",
                                                                   "tableName": "SegmentReadingRaw", "connectionName": "{{CONNECTION_NAME}}",
                                                                   "mappingRuleName": "SegmentReadingRaw_mapping"},
                                                    "inputNodes": []}],
                                  "streams": [], "operators": [], "compatibilityLevel": "1.1"}}
    schema = {"schema": "scenario-lab-event/2 (invented)", "note": "An invented event schema. No source produces it, and nothing in the package reads it.",
              "event": {"messageType": "segmentReading", "schemaVersion": "2.0", "lineId": config["line"]["line_id"], "segmentId": config["segments"][0]["segment_id"],
                        "timestamp": "2026-12-16T15:00:00.000Z", "seq": 0,
                        "data": {"flowM3h": 2000.0, "dpKpa": 2650.0, "dpOrientation": "upstream_minus_downstream", "outletTemperatureC": 29.1,
                                 "source": "invented example"}},
              "fields": {"segmentId": "a directed segment of the fictional line", "dpKpa": "signed pressure drop on the segment, kPa of differential",
                         "dpOrientation": "always upstream_minus_downstream; a reading the other way round would be refused, never flipped",
                         "outletTemperatureC": "temperature at the segment outlet, degrees C",
                         "not_in_the_schema": "any absolute or gauge pressure, any setting, any command"}}
    return {"realtime/README.md": REALTIME_README, "realtime/eventhouse.template.kql": KQL_TEMPLATE,
            "realtime/eventstream.template.json": dumps(eventstream), "realtime/event-schema.example.json": dumps(schema)}


# -------------------------------------------------------------------------------- parameters, manifest
def parameter_file() -> dict:
    parameters = {
        "schema": "scenario-lab-parameters/2",
        "note": "The settings of one deployment. The runner writes them to .deploy/<suffix>/demo.env; a manual installation reads them here. No secret belongs in this file.",
        "parameters": [
            {"name": "DEPLOYMENT_SUFFIX", "set_by": "runner", "default": "three random characters", "meaning": "Names this deployment and its workspace."},
            {"name": "DEPLOYMENT_REPOSITORY", "set_by": "runner", "default": spec.REPOSITORY, "meaning": "The repository a deployment was made with. The runner refuses a deployment made with another."},
            {"name": "AZURE_SUBSCRIPTION_ID", "set_by": "you, optional", "default": "", "meaning": "The subscription whose tenant the Azure CLI signs in to. Empty: the CLI's current one."},
            {"name": "FABRIC_CAPACITY_NAME", "set_by": "you", "default": "", "meaning": "An existing Fabric capacity you may create workspaces on. The runner never creates or resizes a capacity."},
            {"name": "FABRIC_CAPACITY_ID", "set_by": "runner", "default": "", "meaning": "The capacity's ID, looked up from its name."},
            {"name": "FABRIC_WORKSPACE_NAME", "set_by": "runner", "default": spec.WORKSPACE_BASE + "-<suffix>", "meaning": "The deployment's own workspace. Everything is created inside it."},
            {"name": "FABRIC_WORKSPACE_ID", "set_by": "runner", "default": "", "meaning": "Written after the workspace exists."},
            {"name": "FABRIC_API", "set_by": "you, rarely", "default": "https://api.fabric.microsoft.com/v1", "meaning": "The Fabric API. Tokens are sent to this host only."},
        ],
        "options_given_on_the_command_line": [
            {"option": "--allow-preview ontology", "effect": "Creates the ontology (preview)."},
            {"option": "--allow-preview data-agent", "effect": "Creates and publishes the read-only data agent (preview)."},
            {"option": "--allow-preview plan", "effect": "Creates the Plan item (preview). Its planning sheet is built by hand the first time."},
            {"option": "--enable-thermal-illustration", "effect": "Creates the thermal notebook and its pipeline and runs the illustration once on the file of invented "
                                                                  "offline observations. Off by default. Not field data."},
        ]}
    return {"parameters.template.json": dumps(parameters)}


def as_bytes(content) -> bytes:
    """A generated file as the bytes that are written: text as UTF-8 with LF line ends, the wheel as it is."""
    return content if isinstance(content, bytes) else content.encode("utf-8")


def everything() -> dict:
    """Every generated file: its path under fabric/ and its content, text or (for the wheel) bytes."""
    files: dict = {}
    for part in (lakehouse_files, environment_files, notebook_files, pipeline_files, semantic_model_files, report_files, ontology_files, agent_files, realtime_files,
                 parameter_file):
        files.update(part())
    items = [{"key": key, "type": kind, "displayName": name, "phase": phase, "preview": preview,
              "created_by": "runner" if not preview else f"runner, only with --allow-preview {preview}"}
             for key, kind, name, phase, preview in spec.MANIFEST_ITEMS]
    manifest = {"schema": "scenario-lab-manifest/2", "repository": spec.REPOSITORY, "lab_version": __version__, "code_version": CODE_VERSION,
                "internal": spec.INTERNAL_NOTICE,
                "workspace": {"name": spec.WORKSPACE_BASE + "-<suffix>", "owned": True,
                              "note": "One workspace for each deployment. Everything the package creates is inside it, and nothing outside it is touched."},
                "items": items,
                "companions": [{"type": kind, "displayName": name or "(named by Fabric)", "why": why} for kind, name, why in spec.COMPANIONS],
                "reset": "The runner deletes nothing. `python tools/deploy.py reset-preview` lists what a teardown would remove; you remove it.",
                "templates_not_deployed": sorted(path for path in files if path.startswith("realtime/")),
                "templates_note": "Disabled event templates. The runner has no step for them, no source is connected and no stream is needed for the workshop.",
                "state_of_evidence": "Authored and checked offline. Cloud installation and verification: not executed.",
                "files": {path: hashlib.sha256(as_bytes(content)).hexdigest() for path, content in sorted(files.items())}}
    files["manifest.json"] = dumps(manifest)
    return files


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="write nothing; report files that differ")
    args = parser.parse_args(argv)
    files = everything()
    stale = [path for path, content in files.items() if not (FABRIC / path).exists() or (FABRIC / path).read_bytes() != as_bytes(content)]
    known = set(files) | {"expected-measures.json"}
    extra = sorted(str(path.relative_to(FABRIC)).replace("\\", "/") for path in FABRIC.rglob("*") if path.is_file()
                   and str(path.relative_to(FABRIC)).replace("\\", "/") not in known)
    if args.check:
        for path in stale:
            print(f"differs from the build: fabric/{path}")
        for path in extra:
            print(f"not written by the build: fabric/{path}")
        print(f"{len(files)} generated files; {len(stale)} differ; {len(extra)} not from the build.")
        return 1 if stale or extra else 0
    for path, content in files.items():
        target = FABRIC / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(as_bytes(content))                            # the same bytes on every platform: the manifest holds their hash
    print(f"Wrote {len(files)} files under fabric/ ({len(stale)} changed).")
    for path in extra:
        print(f"  note: fabric/{path} is not written by the build")
    return 0


if __name__ == "__main__":
    sys.exit(main())
