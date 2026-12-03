"""Screening: which candidates are clearly eligible, which need review, and which are out, each with its reason.

For every candidate of a comparison, in this order:

  1. availability   a plan that needs a pump unit which a planned unavailability takes away is rejected.
  2. delivery       the ledger's interval deliveries are summed. A total short of the target by more than the
                    declared tolerance is rejected: a partial delivery is never compared as if it met the target.
  3. study criteria over the WHOLE profile, every directed segment and every interval:
                      the temperature at the segment outlet against a study band with a lower and an upper edge;
                      the signed drop on the segment against a study allowance.
                    Each headroom stays in its own unit: degrees C for temperature, kPa of differential for the
                    drop. The two are never added, divided by one another or ranked against one another.
       - the prediction with its error band is wholly beyond an edge, inputs in coverage   -> rejected
       - the error band touches or crosses an edge                                         -> flagged
  4. coverage       inputs outside what the model was trained on, or a season and load it never saw together ->
                    flagged, whatever the prediction says. A prediction from outside coverage rejects nobody on a
                    criterion: it is not good enough to clear a case and not good enough to condemn one.
  5. missing data   a prediction or a band that is not there -> flagged.
  6. replays        where a matched reference replay exists, its values are compared with the same criteria
                    directly, with no error band: outside fails, touching flags. A replay that was expected and is
                    missing or does not match the case flags the case.

A status can only get worse through a replay. A replay that comes back inside the criteria does not clear a flag,
and a point prediction never does. So "eligible" means: every check passed with room to spare for the model's own
error, and nothing that was replayed spoke against it. No status authorizes an operation, and no status is a
review by an engineer.

The study criteria are written in the configuration. They are illustrative, they were not derived from what a
model was seen to produce, and they are not operating limits. A pressure difference cannot establish an absolute
limit.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .casebook import CaseSet
from .config import Config
from .physics import Profiles

ELIGIBLE, FLAGGED, REJECTED = "eligible", "flagged", "rejected"
STATUSES = (ELIGIBLE, FLAGGED, REJECTED)
IN_COVERAGE, SPARSE, UNSEEN, OUTSIDE = "in coverage", "sparse coverage", "unseen combination", "outside range"
INSIDE, TOUCHING, BEYOND = "inside", "touching", "outside"                 # how a replay stands against the criteria
REASON_TEXT = {
    "pump_unit_unavailable": "the plan needs a pump unit that the planned unavailability takes away",
    "delivery_shortfall": "the ledger's deliveries fall short of the target volume",
    "drop_beyond": "the predicted drop with its error band is wholly beyond the segment-drop allowance",
    "temperature_beyond": "the predicted temperature with its error band is wholly beyond an edge of the temperature band",
    "replay_outside": "the matched reference replay is outside a study criterion",
    "drop_touching": "the error band of the predicted drop reaches the segment-drop allowance",
    "temperature_touching": "the error band of the predicted temperature reaches an edge of the temperature band",
    "beyond_outside_coverage": "a prediction is beyond a study criterion, from inputs outside coverage",
    "outside_range": "an input is outside the range the model was trained on",
    "unseen_combination": "this season and load were never trained on together",
    "missing_data": "a prediction or an error band is missing",
    "replay_missing": "a replay was expected and none was supplied",
    "replay_mismatched": "the replay that arrived does not match the case",
    "replay_touching": "the matched reference replay touches a study criterion",
}
# The deciding reason first: what rejects, then what flags.
REASON_ORDER = ("pump_unit_unavailable", "delivery_shortfall", "drop_beyond", "temperature_beyond", "replay_outside",
                "outside_range", "unseen_combination", "missing_data", "replay_missing", "replay_mismatched",
                "beyond_outside_coverage", "drop_touching", "temperature_touching", "replay_touching")
REJECTS = ("pump_unit_unavailable", "delivery_shortfall", "drop_beyond", "temperature_beyond", "replay_outside")
# A reason that says the evidence is insufficient, as opposed to one that says the case fails.
INSUFFICIENT = ("outside_range", "unseen_combination", "missing_data", "replay_missing", "replay_mismatched", "beyond_outside_coverage")
# (criterion, quantity, edge, unit): the margin to each is positive on the inside.
CRITERIA = (("temperature_lower", "temperature_c", "lower", "degC"), ("temperature_upper", "temperature_c", "upper", "degC"),
            ("drop_allowance", "dp_kpa", "allowance", "kPa"))


@dataclass
class Screen:
    status: list
    reasons: list                       # for each case: reason codes, the deciding one first
    coverage: list
    temperature_headroom_c: np.ndarray  # the least headroom to either edge of the band, over the whole profile
    temperature_edge: list              # "lower" or "upper": the edge that headroom is to
    temperature_segment: list
    temperature_interval: np.ndarray    # -1 when there is no value
    temperature_standing: list          # inside, touching, outside or missing, for the estimator with its band
    drop_headroom_kpa: np.ndarray       # the smallest allowance minus signed drop, over the whole profile
    drop_segment: list
    drop_interval: np.ndarray
    drop_standing: list
    delivered_m3: np.ndarray
    target_m3: np.ndarray
    shortfall_m3: np.ndarray
    hours_to_target: np.ndarray
    throughput_m3h: np.ndarray

    def count(self, status: str) -> int:
        return sum(1 for value in self.status if value == status)


def edge_of(cfg: Config, criterion: str) -> np.ndarray:
    return {"temperature_lower": cfg.temperature_lower, "temperature_upper": cfg.temperature_upper, "drop_allowance": cfg.drop_allowance}[criterion]


def margins(cfg: Config, profiles: Profiles) -> dict:
    """The margin to each study criterion at every point of the profile, positive on the inside:
    {criterion: [case, interval, segment]}. Temperature margins are in degrees C, the drop margin in kPa."""
    temperature, drop = profiles.temperature_c, profiles.dp_kpa
    return {"temperature_lower": temperature - cfg.temperature_lower[None, None, :],
            "temperature_upper": cfg.temperature_upper[None, None, :] - temperature,
            "drop_allowance": cfg.drop_allowance[None, None, :] - drop}


def _least(cfg: Config, margin: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(least margin, interval, segment position) for each case; NaN and -1 where the case has no value at all."""
    n = margin.shape[0]
    flat = np.where(np.isnan(margin), np.inf, margin).reshape(n, -1)
    place = flat.argmin(axis=1)
    least = flat[np.arange(n), place]
    interval, segment = np.divmod(place, cfg.n_segments)
    empty = np.isinf(least)
    return np.where(empty, np.nan, least), np.where(empty, -1, interval), np.where(empty, -1, segment)


def headroom(cfg: Config, profiles: Profiles) -> dict:
    """The two headrooms of each case over its whole profile, each in its own unit, and where each is least."""
    all_margins = margins(cfg, profiles)
    lower, lower_t, lower_s = _least(cfg, all_margins["temperature_lower"])
    upper, upper_t, upper_s = _least(cfg, all_margins["temperature_upper"])
    take_lower = np.nan_to_num(lower, nan=np.inf) <= np.nan_to_num(upper, nan=np.inf)
    drop, drop_t, drop_s = _least(cfg, all_margins["drop_allowance"])
    name = lambda positions: [cfg.segment_ids[p] if p >= 0 else "" for p in positions]      # noqa: E731
    return {"temperature_headroom_c": np.where(take_lower, lower, upper), "temperature_edge": ["lower" if low else "upper" for low in take_lower],
            "temperature_segment": name(np.where(take_lower, lower_s, upper_s)), "temperature_interval": np.where(take_lower, lower_t, upper_t),
            "drop_headroom_kpa": drop, "drop_segment": name(drop_s), "drop_interval": drop_t}


def replay_standing(cfg: Config, profiles: Profiles) -> list:
    """How a replay stands against the study criteria, for each case: its values are compared directly, with no
    error band. Outside any criterion: outside. Otherwise within the declared resolution of an edge: touching."""
    touch = cfg.raw["screening"]["replay_touch"]
    n = profiles.flow_m3h.shape[0]
    outside, touching = np.zeros(n, dtype=bool), np.zeros(n, dtype=bool)
    for criterion, quantity, _, _ in CRITERIA:
        margin = np.nan_to_num(margins(cfg, profiles)[criterion], nan=np.inf)
        outside |= (margin < -touch[quantity]).any(axis=(1, 2))
        touching |= (np.abs(margin) <= touch[quantity]).any(axis=(1, 2))
    return [BEYOND if out else TOUCHING if near else INSIDE for out, near in zip(outside, touching)]


def _standing(margin: np.ndarray, width: np.ndarray) -> tuple[list, np.ndarray]:
    """How a prediction with its band stands against one criterion, for each case over the whole profile:
    (standing, whether a value or a band is missing)."""
    n = margin.shape[0]
    missing = (np.isnan(margin) | np.isnan(width)).reshape(n, -1).any(axis=1)
    known = ~(np.isnan(margin) | np.isnan(width))
    beyond = (known & (margin < -width)).reshape(n, -1).any(axis=1)
    touching = (known & (margin <= width)).reshape(n, -1).any(axis=1)
    return ["missing" if gone and not out and not near else BEYOND if out else TOUCHING if near else INSIDE
            for gone, out, near in zip(missing, beyond, touching)], missing


def screen(cfg: Config, cases: CaseSet, profiles: Profiles, band: dict | None, coverage: list, delivered: dict) -> Screen:
    """Screens a set of cases. `band` is {quantity: [case, segment]} half-widths; None means no band is available.
    `delivered` is what ledger.delivery gives for the same cases."""
    n = len(cases)
    all_margins = margins(cfg, profiles)
    standing, missing = {}, np.zeros(n, dtype=bool)
    for criterion, quantity, _, _ in CRITERIA:
        margin = all_margins[criterion]
        width = np.full(margin.shape, np.nan) if band is None else np.broadcast_to(band[quantity][:, None, :], margin.shape)
        standing[criterion], gone = _standing(margin, width)
        missing |= gone
    worse = lambda first, second: max(first, second, key=("missing", INSIDE, TOUCHING, BEYOND).index)      # noqa: E731
    temperature_standing = [worse(low, high) for low, high in zip(standing["temperature_lower"], standing["temperature_upper"])]
    drop_standing = standing["drop_allowance"]
    room = headroom(cfg, profiles)
    status, reasons = [], []
    for row in range(n):
        why: list[str] = []
        outside = coverage[row] in (OUTSIDE, UNSEEN)
        if not cases.available[row]:
            why.append("pump_unit_unavailable")
        if not delivered["met"][row]:
            why.append("delivery_shortfall")
        if missing[row]:
            why.append("missing_data")
        if outside:
            why.append("outside_range" if coverage[row] == OUTSIDE else "unseen_combination")
        for name, stands in (("drop", drop_standing[row]), ("temperature", temperature_standing[row])):
            if stands == BEYOND:
                why.append("beyond_outside_coverage" if outside else f"{name}_beyond")
            elif stands == TOUCHING:
                why.append(f"{name}_touching")
        why = sorted(set(why), key=REASON_ORDER.index)
        status.append(REJECTED if any(code in REJECTS for code in why) else FLAGGED if why else ELIGIBLE)
        reasons.append(why)
    target = delivered["target_m3"]
    return Screen(status, reasons, list(coverage), room["temperature_headroom_c"], room["temperature_edge"], room["temperature_segment"],
                  room["temperature_interval"], temperature_standing, room["drop_headroom_kpa"], room["drop_segment"], room["drop_interval"],
                  drop_standing, delivered["delivered_m3"], target.copy(), np.maximum(target - delivered["delivered_m3"], 0.0),
                  delivered["hours_to_target"], delivered["throughput_m3h"])


def add_replay(found: Screen, row: int, outcome: str) -> None:
    """Brings what a replay said into the status of a case. `outcome` is how the replay stands (inside, touching,
    outside) or that it is missing or mismatched. A status only ever gets worse here."""
    code = {BEYOND: "replay_outside", TOUCHING: "replay_touching", "missing": "replay_missing", "mismatched": "replay_mismatched"}.get(outcome)
    if code is None or code in found.reasons[row]:
        return
    found.reasons[row] = sorted(found.reasons[row] + [code], key=REASON_ORDER.index)
    if code in REJECTS:
        found.status[row] = REJECTED
    elif found.status[row] == ELIGIBLE:
        found.status[row] = FLAGGED


def kind_of(reasons: list) -> str:
    """Whether a case that is not eligible fails, or whether the evidence is insufficient to tell."""
    if any(code in REJECTS for code in reasons):
        return "fails a check"
    if any(code in INSUFFICIENT for code in reasons):
        return "insufficient evidence"
    return "too close to a study criterion to tell" if reasons else ""


# ------------------------------------------------------------------------------------------------- coverage
COVERAGE_INPUTS = ("ground_temp_c", "inlet_temp_c", "viscosity_cst_15c", "density_kg_m3", "target_volume_m3")


def envelope(cfg: Config, families: list) -> dict:
    """What the training families cover: the range of every condition, and how many families each season and load has."""
    ranges = {name: [min(getattr(f, name) for f in families), max(getattr(f, name) for f in families)] for name in COVERAGE_INPUTS}
    cells: dict = {}
    for family in families:
        key = f"{family.season}|{family.load_band}"
        cells[key] = cells.get(key, 0) + 1
    return {"ranges": ranges, "cells": cells, "families": len(families)}


def coverage_of(cfg: Config, covered: dict, family) -> tuple[str, list]:
    """Where a family stands against the training coverage, and the inputs that are out of range."""
    margin = cfg.raw["screening"]["range_margin_fraction"]
    out = []
    for name in COVERAGE_INPUTS:
        low, high = covered["ranges"][name]
        slack = margin * (high - low)
        value = getattr(family, name)
        if value < low - slack or value > high + slack:
            out.append(f"{name} {value:g} is outside {low:g} to {high:g}")
    if out:
        return OUTSIDE, out
    count = covered["cells"].get(f"{family.season}|{family.load_band}", 0)
    if count == 0:
        return UNSEEN, [f"no training family combines {family.season} with {family.load_band} load"]
    if count < cfg.raw["screening"]["sparse_cell_min_families"]:
        return SPARSE, [f"only {count} training families combine {family.season} with {family.load_band} load"]
    return IN_COVERAGE, []
