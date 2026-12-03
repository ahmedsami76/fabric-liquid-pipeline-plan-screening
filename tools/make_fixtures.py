#!/usr/bin/env python3
"""Writes the invented fixtures under data/fixtures. Maintainers only.

Two files exercise the read-only file contracts. Their values come from this lab's own stand-in generator with a
made-up offset, and they declare an invented source. They are not, and do not resemble, an export of any real tool
or the output of any real model.

One file holds the invented, noisy offline observations of the optional thermal illustration. No measurement was
collected to make it: scenario_lab/thermal.py invents it from the seed.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import numpy as np      # noqa: E402

from scenario_lab import adapters, casebook, config, evidence, physics, thermal      # noqa: E402

STUDY = "S04-WINTER-BASE"


def rows(cfg, book, adapter: str, plan: str, source: str, offset: float, unit: str = "kPa", study: str = STUDY, minutes: int | None = None,
         orientation: str = evidence.ORIENTATION, key: str | None = None):
    family = book.family(next(s["family_id"] for s in book.studies if s["study_id"] == STUDY))
    cases = book.cases(families={family.family_id})
    row = cases.plan_ids.index(plan)
    profile = physics.simulate(cfg, cases.subset(np.array([row])))
    sign = 1.0 if orientation == evidence.ORIENTATION else -1.0
    for t in range(cfg.n_intervals):
        for s, segment in enumerate(cfg.segment_ids):
            line = [study, plan, key or evidence.case_key(cfg, family, plan), cfg.line_id, source, minutes or cfg.interval_minutes, t, segment,
                    f"{sign * (profile.dp_kpa[0, t, s] + offset):.2f}", orientation, f"{profile.temperature_c[0, t, s]:.3f}", unit, "degC"]
            yield line + (["invented-model 0.0"] if adapter == adapters.MODEL_PREDICTIONS else [])


def main() -> int:
    cfg = config.load()
    book = casebook.build(cfg)
    folder = HERE / "data" / "fixtures"
    folder.mkdir(parents=True, exist_ok=True)
    reference, model = "invented_reference_fixture", "invented_model_fixture"
    files = {
        ("reference_export.csv", adapters.REFERENCE_EXPORT): [
            dict(plan="PM-A_DRA-2_DP-FLAT", source=reference, offset=12.0),                                       # matches
            dict(plan="PM-A_DRA-3_DP-FLAT", source=reference, offset=12.0, unit="psi"),                           # another unit
            dict(plan="PM-B_DRA-2_DP-FLAT", source=reference, offset=12.0, orientation="downstream_minus_upstream"),      # the other way round
            dict(plan="PM-B_DRA-3_DP-FLAT", source=reference, offset=12.0, key="ck-0000000000"),                  # other assumptions
            dict(plan="PM-C_DRA-3_DP-FLAT", source=reference, offset=12.0, study="S99-NOT-A-STUDY")],             # not a study
        ("model_predictions.csv", adapters.MODEL_PREDICTIONS): [
            dict(plan="PM-A_DRA-2_DP-FLAT", source=model, offset=-35.0),                                          # matches
            dict(plan="PM-C_DRA-3_DP-FLAT", source=model, offset=60.0),                                           # matches
            dict(plan="PM-D_DRA-2_DP-FLAT", source=model, offset=60.0, minutes=30)],                              # other intervals
    }
    for (name, adapter), groups in files.items():
        with (folder / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(adapters.LAYOUTS[adapter][1])
            for group in groups:
                writer.writerows(rows(cfg, book, adapter, **group))
        print("wrote", folder / name)
    with (HERE / thermal.DEFAULT_FILE).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(thermal.COLUMNS)
        writer.writerows(thermal.invent(cfg))
    print("wrote", HERE / thermal.DEFAULT_FILE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
