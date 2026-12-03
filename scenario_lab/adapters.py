"""Two read-only file contracts, for the day an authorized file exists. Until then both report "unavailable".

  reference_export       precomputed reference simulations of study candidates, as a file in the first layout below.
  model_predictions      predictions of study candidates from an existing single-line model, in the second layout.

The two are separate contracts for separate things. A file in one is never read as the other, and a tool that
serves one study function need not serve another.

The layouts are this lab's own, written down so that a file can be produced for them. They are NOT a claim about
any tool's export format or any model's output: nothing here was written against a real export, a real schema, real
weights or a real model, nothing assumes that such a model transfers to another line or is as accurate as anything
here, and nothing here replaces it. The tests use invented fixtures only (data/fixtures). What the contracts promise:

  - a file is opened for reading and never written to, beside it or back to where it came from;
  - assumptions (the case key), line, quantity, orientation, segments, units and intervals are checked against the
    case, and what does not match is not compared, with the reason;
  - nothing is converted, resampled, flipped or repaired;
  - what is accepted is labelled with the source class the file declares, followed by "(supplied file)", everywhere.

A supplied model's predictions carry no error band calibrated in this lab, so the screen can only flag them. They
are compared with the lab's own estimators only for the cases and quantities that match.

A FILE CONTRACT GRANTS NOTHING. For each possible import five things are separate, and each is unknown here until
somebody who can answer has answered it: see UNKNOWNS below and the table import_unknown.

Layout "scenario-lab-reference-export/2": a CSV file with a header and these columns, one row for each study, plan,
interval and directed segment:

    study_id, plan_id, case_key, line_id, source_type, interval_minutes, interval_index, segment_id,
    dp_kpa, dp_orientation, temperature_c, dp_unit, temperature_unit

Layout "scenario-lab-model-predictions/2": the same columns, and one more that names the model and its version:

    ..., temperature_unit, model_label

dp_kpa is the signed pressure drop on the directed segment and dp_orientation must say "upstream_minus_downstream".
temperature_c is the temperature at the segment outlet. dp_unit must be "kPa" and temperature_unit "degC".
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import Config
from .evidence import Replay

REFERENCE_EXPORT, MODEL_PREDICTIONS = "reference_export", "model_predictions"
COLUMNS = ("study_id", "plan_id", "case_key", "line_id", "source_type", "interval_minutes", "interval_index", "segment_id",
           "dp_kpa", "dp_orientation", "temperature_c", "dp_unit", "temperature_unit")
LAYOUTS = {REFERENCE_EXPORT: ("scenario-lab-reference-export/2", COLUMNS),
           MODEL_PREDICTIONS: ("scenario-lab-model-predictions/2", COLUMNS + ("model_label",))}
CONFIG_KEY = {REFERENCE_EXPORT: "reference_export_path", MODEL_PREDICTIONS: "model_predictions_path"}
WHAT = {REFERENCE_EXPORT: "authorized, precomputed reference simulations of study candidates",
        MODEL_PREDICTIONS: "predictions of study candidates from an existing single-line model"}
UNAVAILABLE, LOADED, REJECTED = "unavailable", "loaded", "rejected"
SUPPLIED = " (supplied file)"
NOT_ESTABLISHED = "unknown"
# What has to be known about an import before it can be used, each on its own. A file contract answers none of them.
UNKNOWNS = (
    ("permission", "Permission to obtain the export and to use it for this purpose"),
    ("licensing", "Licensing of what produces it for batch use, for parallel use and for use in a cloud"),
    ("execution", "Execution arrangement and available compute: where it runs, who runs it, how many cases at a time"),
    ("interface", "Supported interface and format; no API and no automation is assumed"),
    ("data_handling", "Data handling: where the file may be stored, who may access it and how long it may be kept"),
)


@dataclass
class Loaded:
    adapter: str
    status: str
    path: str = ""
    rows_read: int = 0
    rows_rejected: int = 0
    detail: str = ""
    replays: dict = field(default_factory=dict)        # (study_id, plan_id) -> Replay


def unavailable(adapter: str) -> Loaded:
    return Loaded(adapter, UNAVAILABLE, detail="No authorized file was supplied: the path is not set in the configuration. "
                                                "Nothing was read and nothing is assumed about such a file.")


def read(cfg: Config, adapter: str, path: str | None, known_studies: set) -> Loaded:
    """Reads one file of one contract. Never raises for bad content: what is wrong is counted and described."""
    if not path:
        return unavailable(adapter)
    layout, columns = LAYOUTS[adapter]
    source = Path(path)
    if not source.is_file():
        return Loaded(adapter, REJECTED, str(path), detail=f"The configured path {path} is not a file.")
    with source.open("r", newline="", encoding="utf-8") as handle:            # read-only, always
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or [name.strip() for name in reader.fieldnames] != list(columns):
            return Loaded(adapter, REJECTED, str(path), detail=f"The header is not the {layout} layout. Expected: {', '.join(columns)}.")
        rows = list(reader)
    groups: dict = {}
    for row in rows:
        groups.setdefault((row["study_id"], row["plan_id"]), []).append(row)
    out = Loaded(adapter, LOADED, str(path))
    problems: list = []
    for (study_id, plan_id), members in sorted(groups.items()):
        why = _problem(cfg, adapter, study_id, plan_id, members, known_studies)
        if why:
            out.rows_rejected += len(members)
            problems.append(f"{study_id} {plan_id}: {why}")
            continue
        first = members[0]
        intervals = max(int(row["interval_index"]) for row in members) + 1
        shape = (intervals, cfg.n_segments)
        drop, temperature = np.full(shape, np.nan), np.full(shape, np.nan)
        for row in members:
            t, s = int(row["interval_index"]), cfg.segment_ids.index(row["segment_id"])
            drop[t, s], temperature[t, s] = float(row["dp_kpa"]), float(row["temperature_c"])
        label = first.get("model_label", "")
        out.replays[(study_id, plan_id)] = Replay(
            study_id, plan_id, first["source_type"] + SUPPLIED, first["line_id"], int(first["interval_minutes"]), list(cfg.segment_ids),
            drop, temperature, case_key=first["case_key"], dp_unit=first["dp_unit"], temperature_unit=first["temperature_unit"],
            dp_orientation=first["dp_orientation"], note=f"From {source.name}" + (f", model {label}." if label else "."))
        out.rows_read += len(members)
    if problems:
        out.detail = "Rejected: " + "; ".join(problems[:8]) + (f"; and {len(problems) - 8} more" if len(problems) > 8 else "")
    if not out.replays:
        out.status = REJECTED
        out.detail = out.detail or "The file has no rows."
    return out


def _problem(cfg: Config, adapter: str, study_id: str, plan_id: str, members: list, known_studies: set) -> str:
    """Why one study and plan of a file cannot be accepted; empty when it can. A mismatch of assumptions, line,
    orientation, interval or unit is NOT rejected here: it is carried through, so that the evidence table can say
    "mismatched" and why."""
    if study_id not in known_studies:
        return "the study is not in the casebook"
    if plan_id not in cfg.plan_index:
        return "the plan is not one of the candidates"
    seen = set()
    for row in members:
        if row["segment_id"] not in cfg.segment_ids:
            return f"segment {row['segment_id']} is not on the study line"
        try:
            key = (int(row["interval_index"]), row["segment_id"])
            int(row["interval_minutes"]), float(row["dp_kpa"]), float(row["temperature_c"])
        except ValueError:
            return "a value that should be a number is not"
        if key in seen:
            return "an interval and segment appear twice"
        if key[0] < 0:
            return "an interval index is negative"
        seen.add(key)
    same = ["case_key", "line_id", "source_type", "interval_minutes", "dp_orientation", "dp_unit", "temperature_unit"]
    for name in same + (["model_label"] if adapter == MODEL_PREDICTIONS else []):
        if len({row[name] for row in members}) != 1:
            return f"{name} changes inside one case"
    if not members[0]["source_type"].strip():
        return "the file does not say where its values come from"
    if adapter == MODEL_PREDICTIONS and not members[0]["model_label"].strip():
        return "the file does not name the model and version that predicted it"
    intervals = max(key[0] for key in seen) + 1
    if len(seen) != intervals * cfg.n_segments:
        return "some intervals or segments are missing"
    return ""


def status_rows(loaded: list) -> dict:
    return {"adapter": [item.adapter for item in loaded], "contract": [LAYOUTS[item.adapter][0] for item in loaded],
            "what_it_would_hold": [WHAT[item.adapter] for item in loaded], "status": [item.status for item in loaded],
            "supplied_path": [item.path for item in loaded], "rows_read": [item.rows_read for item in loaded],
            "rows_rejected": [item.rows_rejected for item in loaded], "detail": [item.detail for item in loaded]}


def unknown_rows() -> dict:
    """One row for each possible import and each thing that is not known about it. Nothing in the lab can change a
    status here: reading a file, or having a contract for one, establishes none of them."""
    rows = [(adapter, code, question) for adapter in (REFERENCE_EXPORT, MODEL_PREDICTIONS) for code, question in UNKNOWNS]
    return {"unknown_id": [f"{row[0]}:{row[1]}" for row in rows], "adapter": [row[0] for row in rows], "unknown": [row[1] for row in rows],
            "question": [row[2] for row in rows],
            "status": [NOT_ESTABLISHED] * len(rows),
            "note": ["Not established by this lab. A file contract grants none of these."] * len(rows)}
