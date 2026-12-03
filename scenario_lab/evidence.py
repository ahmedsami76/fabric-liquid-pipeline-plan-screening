"""The evidence ladder, and how a replay is matched to the candidate it was asked for.

  screened            an estimator, named with its version, predicted the profile and the screen gave it a status.
                      Every candidate.
  reference-checked   a replay of the same case was supplied, it matches the case (assumptions, quantities,
                      orientation, segments, units and intervals) and it was compared with the study criteria and
                      with the prediction. The source class of the replay and the discrepancy are written beside it.
                      In this lab the replay comes from the seeded stand-in generator unless an authorized file is
                      supplied.
  solver-checked      NOT PERFORMED. It needs a documented result of an approved physics solver for this exact
                      case. Nothing in this lab is, or stands for, an approved physics solver.
  engineer-reviewed   NOT PERFORMED. It needs a separately recorded review of this case by a qualified engineer.

Being selected for a study is not an engineering signoff, and neither is any rung of this ladder.

A replay that is missing stays missing, and one that is for other assumptions, in another orientation, on other
segments, in other units or on other intervals is reported as mismatched and is not compared: the lab does not
resample, convert, flip or repair a replay. Either way the case it was expected for is flagged.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import physics, screening
from .casebook import CaseSet
from .config import Config, digest

SCREENED, REFERENCE_CHECKED = "screened", "reference-checked"
NOT_PERFORMED = "not performed"
NOT_REQUESTED, MATCHED, MISSING, MISMATCHED = "not requested", "matched", "missing", "mismatched"
CONFIRMS, CONTRADICTS, TOUCHES = "confirms", "contradicts", "touches a study criterion"
RESOLVES_IN, RESOLVES_OUT = "resolves: inside every study criterion", "resolves: outside a study criterion"
DP_UNIT, TEMPERATURE_UNIT = "kPa", "degC"
ORIENTATION = "upstream_minus_downstream"


def case_key(cfg: Config, family, plan_id: str) -> str:
    """Names the assumptions of one case: the line and its grid, the family's conditions and the plan. A replay has
    to carry the same key to be compared."""
    return "ck-" + digest({"line": cfg.line_id, "interval_minutes": cfg.interval_minutes, "intervals": cfg.n_intervals,
                           "segments": cfg.segment_ids, "plan": plan_id, "season": family.season,
                           "conditions": [family.target_volume_m3, family.ground_temp_c, family.inlet_temp_c, family.viscosity_cst_15c,
                                          family.density_kg_m3, family.outage_station_id, family.outage_units]}, 10)


@dataclass
class Replay:
    """One replayed case as it arrives: values and what it says about itself."""
    study_id: str
    plan_id: str
    source_type: str
    line_id: str
    interval_minutes: int
    segment_ids: list
    dp_kpa: np.ndarray                 # [interval, segment]
    temperature_c: np.ndarray
    case_key: str = ""
    dp_unit: str = DP_UNIT
    temperature_unit: str = TEMPERATURE_UNIT
    dp_orientation: str = ORIENTATION
    note: str = ""


def mismatch(cfg: Config, replay: Replay, expected_key: str) -> str:
    """Why a replay cannot be compared with this case; empty when it can."""
    if replay.line_id != cfg.line_id:
        return f"the replay is for line {replay.line_id}, the study for {cfg.line_id}"
    if replay.case_key != expected_key:
        return "the replay was made for other assumptions than this case (its case key differs)"
    if replay.dp_orientation != ORIENTATION:
        return (f"the replay gives the drop as {replay.dp_orientation}, the study as {ORIENTATION}; "
                "a drop is checked for its orientation, never flipped")
    if replay.dp_unit != DP_UNIT or replay.temperature_unit != TEMPERATURE_UNIT:
        return (f"the replay is in {replay.dp_unit} and {replay.temperature_unit}, the study in {DP_UNIT} and "
                f"{TEMPERATURE_UNIT}; units are checked, never converted")
    if int(replay.interval_minutes) != cfg.interval_minutes:
        return f"the replay is on {replay.interval_minutes}-minute intervals, the screen on {cfg.interval_minutes}; a replay is not resampled"
    if list(replay.segment_ids) != cfg.segment_ids:
        return "the replay does not have the study's directed segments in the study's order"
    shape = (cfg.n_intervals, cfg.n_segments)
    if replay.dp_kpa.shape != shape or replay.temperature_c.shape != shape:
        return f"the replay has {replay.dp_kpa.shape[0]} intervals, the study {cfg.n_intervals}"
    if not (np.isfinite(replay.dp_kpa).all() and np.isfinite(replay.temperature_c).all()):
        return "the replay has values missing"
    return ""


def stand_in_replays(cfg: Config, study_id: str, cases: CaseSet, rows: list, anomalies: dict) -> dict:
    """Replays of the queued candidates from the stand-in generator: {row: Replay or None}.

    `anomalies` is {plan_id: (kind, note)} for this study: the casebook's demonstrations of a replay that never
    arrives ("missing"), of one that arrives on other intervals ("interval_mismatch") and of one whose drop is
    written the other way round ("orientation_mismatch").
    """
    out: dict = {}
    wanted = [row for row in rows if anomalies.get(cases.plan_ids[row], ("", ""))[0] != "missing"]
    profiles = physics.reference(cfg, cases.subset(np.array(wanted, dtype=int))) if wanted else None
    for position, row in enumerate(wanted):
        plan = cases.plan_ids[row]
        kind, note = anomalies.get(plan, ("", ""))
        drop, temperature = profiles.dp_kpa[position], profiles.temperature_c[position]
        minutes, orientation = cfg.interval_minutes, ORIENTATION
        if kind == "interval_mismatch":
            # The same replay as a 30-minute export would carry it: every interval twice, and the header says so.
            drop, temperature = np.repeat(drop, 2, axis=0), np.repeat(temperature, 2, axis=0)
            minutes = cfg.interval_minutes // 2
        elif kind == "orientation_mismatch":
            drop, orientation = -drop, "downstream_minus_upstream"
        family = cases.families[cases.family_index[row]]
        out[row] = Replay(study_id, plan, physics.SOURCE_TYPE, cfg.line_id, minutes, list(cfg.segment_ids), drop, temperature,
                          case_key=case_key(cfg, family, plan), dp_orientation=orientation, note=note)
    for row in rows:
        if row not in out:
            out[row] = None
    return out


@dataclass
class Evidence:
    level: list
    replay_status: list
    source_type: list
    standing: list                      # how a matched replay stands against the criteria: inside, touching, outside; "" without one
    agrees: list
    max_dp_diff: np.ndarray             # the largest |replay - prediction| of the case, kPa of differential
    max_temperature_diff: np.ndarray    # the same in degrees C
    share_within_band: np.ndarray       # share of replayed values inside the prediction's error band
    replay_drop_headroom: np.ndarray    # the replay's own headrooms, compared directly with the criteria
    replay_temperature_headroom: np.ndarray
    note: list
    replays: dict                       # row -> the matched Replay


def empty(n: int) -> Evidence:
    nan = float("nan")
    return Evidence([SCREENED] * n, [NOT_REQUESTED] * n, [""] * n, [""] * n, [""] * n, np.full(n, nan), np.full(n, nan), np.full(n, nan),
                    np.full(n, nan), np.full(n, nan), [""] * n, {})


def collect(cfg: Config, cases: CaseSet, predicted: physics.Profiles, screened_status: list, band: dict | None, replays: dict,
            anomalies: dict, out: Evidence | None = None) -> Evidence:
    """Evidence for the candidates of a study whose replay was requested. `replays` is {row: Replay or None}.
    `screened_status` is what the screen said before any replay was looked at: it is what a replay confirms or not."""
    out = out or empty(len(cases))
    for row, replay in replays.items():
        plan = cases.plan_ids[row]
        if replay is None:
            out.replay_status[row] = MISSING
            out.note[row] = anomalies.get(plan, ("", "A replay was requested and none was supplied."))[1]
            continue
        why = mismatch(cfg, replay, case_key(cfg, cases.families[cases.family_index[row]], plan))
        if why:
            out.replay_status[row] = MISMATCHED
            out.source_type[row] = replay.source_type
            out.note[row] = (replay.note + " " if replay.note else "") + f"Not compared: {why}."
            continue
        profile = physics.Profiles(predicted.flow_m3h[row][None], replay.dp_kpa[None], replay.temperature_c[None])
        stands = screening.replay_standing(cfg, profile)[0]
        room = screening.headroom(cfg, profile)
        out.level[row], out.replay_status[row], out.source_type[row] = REFERENCE_CHECKED, MATCHED, replay.source_type
        out.standing[row] = stands
        status = screened_status[row]
        if stands == screening.TOUCHING:
            out.agrees[row] = TOUCHES
        elif status == screening.FLAGGED:
            out.agrees[row] = RESOLVES_IN if stands == screening.INSIDE else RESOLVES_OUT
        else:
            out.agrees[row] = CONFIRMS if (status == screening.ELIGIBLE) == (stands == screening.INSIDE) else CONTRADICTS
        out.max_dp_diff[row] = float(np.max(np.abs(replay.dp_kpa - predicted.dp_kpa[row])))
        out.max_temperature_diff[row] = float(np.max(np.abs(replay.temperature_c - predicted.temperature_c[row])))
        out.replay_drop_headroom[row] = float(room["drop_headroom_kpa"][0])
        out.replay_temperature_headroom[row] = float(room["temperature_headroom_c"][0])
        if band is not None:
            inside_band, counted = 0, 0
            for quantity, values in (("dp_kpa", replay.dp_kpa), ("temperature_c", replay.temperature_c)):
                difference = np.abs(values - predicted.of(quantity)[row]) - band[quantity][row][None, :]
                known = ~np.isnan(difference)
                inside_band += int((difference[known] <= 0).sum())
                counted += int(known.sum())
            out.share_within_band[row] = inside_band / counted if counted else float("nan")
        out.note[row] = replay.note
        out.replays[row] = replay
    return out


def outcome_of(found: Evidence, row: int) -> str:
    """What screening.add_replay needs to know of a requested replay: how it stands, or that it is missing or mismatched."""
    status = found.replay_status[row]
    return found.standing[row] if status == MATCHED else {MISSING: "missing", MISMATCHED: "mismatched"}.get(status, "")
