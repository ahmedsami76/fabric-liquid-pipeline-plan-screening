#!/usr/bin/env python3
"""Writes docs/11-data-dictionary.md from the data contracts.  python tools/build_docs.py [--check]"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scenario_lab import contracts      # noqa: E402

TARGET = ROOT / "docs" / "11-data-dictionary.md"
JOBS = {"casebook": "Job 1, the casebook (notebook 01)", "train": "Job 2, train and evaluate (notebook 02)",
        "screen": "Job 3, screen and shortlist (notebook 03)", "thermal": "Optional: the thermal illustration (notebook 10). Not part of a run"}


def text() -> str:
    rows = ["# Data dictionary", "",
            "Generated from `scenario_lab/contracts.py` by `python tools/build_docs.py`. Change the contracts, not this file.", "",
            "Every table exists twice with the same columns: as a CSV file under `out/tables/` after a local run, and as a Delta table in the",
            "Lakehouse `ScenarioLabLH` after the pipeline has run. **Every value is synthetic.** Internal working material.", "",
            "- Types: `string`, `int`, `double`, `boolean`. A missing value is an empty cell in CSV and a null in Delta; a double is never NaN.",
            "- A pressure is only ever a **drop on a directed segment, upstream minus downstream, in kPa of differential**. No table holds an absolute or",
            "  gauge pressure, and none can be worked out from what the tables hold.",
            "- Temperatures are **degrees C at a segment outlet**. Volumes are **m3**, flows **m3/h**, energy **kWh**, DRA **litres**.",
            "- Currency is **CU**, a fictional unit. Costs are modeled energy and chemical spend, not booked savings.",
            "- Study criteria are illustrative. They are not operating limits.",
            "- Every table says its **grain** (what one row is), and its **evidence class** (what kind of thing its values are). A column that is signed or",
            "  directed says its **orientation**: which way the difference is taken.",
            "- Three kinds of table are never to be confused. A **ledger** table has one row for each case and interval: volumes, energy and cost are summed",
            "  from it. A **profile** table has one row for each case, interval and segment, and is never summed. A **result** table has one row for each",
            "  study and plan.",
            "- \"Reproducible\" tables are byte-for-byte the same on every run of one configuration on one machine. \"Measured\" tables hold timings.",
            "- The four `thermal_*` tables exist only after the optional thermal illustration was run. Every row of them carries the label",
            "  \"invented offline observation \u2014 not field data\", and nothing else in the lab reads them.", ""]
    for job, title in JOBS.items():
        tables = contracts.of_job(job)
        rows += [f"## {title}", "", "| Table | Grain | Evidence class | What it holds |", "|---|---|---|---|"]
        rows += [f"| [`{entry.name}`](#{entry.name}) | {entry.grain} | {entry.evidence_class} | {entry.description} |" for entry in tables]
        rows.append("")
    for entry in contracts.TABLES.values():
        rows += [f"### {entry.name}", "", f"{entry.description}", "",
                 f"Grain: {entry.grain}. Key: `{', '.join(entry.key)}`. Evidence class: {entry.evidence_class}. {entry.nature.capitalize()}.", "",
                 "| Column | Type | Unit | Orientation | Meaning |", "|---|---|---|---|---|"]
        rows += [f"| `{column.name}` | {column.type} | {column.unit} | {column.orientation} | {column.description} |" for column in entry.columns]
        rows.append("")
    return "\n".join(rows)


def main() -> int:
    wanted = text()
    if "--check" in sys.argv:
        same = TARGET.exists() and TARGET.read_text(encoding="utf-8") == wanted
        print("docs/11-data-dictionary.md " + ("matches the contracts." if same else "differs from the contracts: run python tools/build_docs.py"))
        return 0 if same else 1
    TARGET.write_text(wanted, encoding="utf-8", newline="\n")
    print(f"Wrote {TARGET.relative_to(ROOT)}: {len(contracts.TABLES)} tables.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
