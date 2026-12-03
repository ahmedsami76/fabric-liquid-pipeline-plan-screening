"""Small helpers that lay arrays out as table columns, and read them back into arrays."""
from __future__ import annotations

import time

import numpy as np

from .config import Config, digest

PROFILE_DECIMALS = 3          # reference values are stored to 0.001 kPa and 0.001 degC, and training reads what is stored
LEDGER_DECIMALS = 4           # ledger quantities are stored to 0.0001 m3, kWh and litre


def profile_columns(cfg: Config, leading: dict, values: dict) -> dict:
    """Columns for a table with one row for each (case, interval, directed segment).

    leading: {column: one value for each case}. values: {column: [case, interval, segment]}.
    """
    n = len(next(iter(leading.values())))
    n_t, n_s = cfg.n_intervals, cfg.n_segments
    out = {name: np.repeat(np.asarray(column, dtype=object), n_t * n_s).tolist() for name, column in leading.items()}
    out["interval_index"] = np.tile(np.repeat(np.arange(n_t), n_s), n).tolist()
    out["segment_id"] = np.tile(np.asarray(cfg.segment_ids, dtype=object), n * n_t).tolist()
    for name, array in values.items():
        out[name] = np.asarray(array, dtype=float).reshape(-1)
    return out


def interval_columns(cfg: Config, leading: dict, values: dict) -> dict:
    """Columns for a table with one row for each (case, interval)."""
    n = len(next(iter(leading.values())))
    n_t = cfg.n_intervals
    out = {name: np.repeat(np.asarray(column, dtype=object), n_t).tolist() for name, column in leading.items()}
    out["interval_index"] = np.tile(np.arange(n_t), n).tolist()
    for name, array in values.items():
        out[name] = np.asarray(array, dtype=float).reshape(-1)
    return out


def profile_arrays(cfg: Config, rows: dict, case_ids: list, names: tuple) -> dict:
    """The reverse of profile_columns for stored rows in any order: {name: [case, interval, segment]}.

    Raises when a value is missing for a case that was asked for, or stored twice.
    """
    place = {case: number for number, case in enumerate(case_ids)}
    segment = {name: number for number, name in enumerate(cfg.segment_ids)}
    keep = [number for number, case in enumerate(rows["case_id"]) if case in place]
    c = np.array([place[rows["case_id"][number]] for number in keep], dtype=int)
    t = np.array([rows["interval_index"][number] for number in keep], dtype=int)
    s = np.array([segment[rows["segment_id"][number]] for number in keep], dtype=int)
    expected = len(case_ids) * cfg.n_intervals * cfg.n_segments
    filled = np.zeros((len(case_ids), cfg.n_intervals, cfg.n_segments), dtype=int)
    np.add.at(filled, (c, t, s), 1)
    if len(keep) != expected or (filled != 1).any():
        raise ValueError(f"The stored profiles do not cover the cases exactly once: {len(keep)} rows for {expected} expected.")
    out = {}
    for name in names:
        array = np.full(filled.shape, np.nan)
        column = rows[name]
        array[c, t, s] = np.array([np.nan if column[number] is None else column[number] for number in keep], dtype=float)
        out[name] = array
    return out


def interval_arrays(cfg: Config, rows: dict, case_ids: list, names: tuple) -> dict:
    """Stored rows of a table with one row for each (case, interval), in any order, as {name: [case, interval]}.

    Raises when a value is missing for a case that was asked for, or stored twice.
    """
    place = {case: number for number, case in enumerate(case_ids)}
    keep = [number for number, case in enumerate(rows["case_id"]) if case in place]
    c = np.array([place[rows["case_id"][number]] for number in keep], dtype=int)
    t = np.array([rows["interval_index"][number] for number in keep], dtype=int)
    filled = np.zeros((len(case_ids), cfg.n_intervals), dtype=int)
    np.add.at(filled, (c, t), 1)
    if len(keep) != len(case_ids) * cfg.n_intervals or (filled != 1).any():
        raise ValueError(f"The stored intervals do not cover the cases exactly once: {len(keep)} rows for {len(case_ids) * cfg.n_intervals} expected.")
    out = {}
    for name in names:
        array = np.full(filled.shape, np.nan)
        column = rows[name]
        array[c, t] = np.array([np.nan if column[number] is None else column[number] for number in keep], dtype=float)
        out[name] = array
    return out


def split_hash(families: list) -> str:
    """Names which family is in which split."""
    return "sp-" + digest(sorted((family.family_id, family.split) for family in families))


SETUP, SCREENING, EVIDENCE, TRIAGE, CHECKS = "setup", "screening", "evidence assembly", "shortlist triage", "checks of the run"


class Timer:
    """Wall time of the steps of a job. Only computation is timed: nobody's work is observed by this lab."""

    def __init__(self):
        self.steps: list = []
        self._mark = time.perf_counter()

    def resume(self) -> None:
        """Starts the clock of the next step now. A job that is run a step at a time calls this first in every step, so
        that the time between two steps, when nothing computes, is not counted."""
        self._mark = time.perf_counter()

    def step(self, name: str, rows: int = 0, stage: str = SETUP) -> float:
        now = time.perf_counter()
        seconds = now - self._mark
        self.steps.append({"step": name, "stage": stage, "seconds": round(seconds, 4), "rows": int(rows)})
        self._mark = now
        return seconds
