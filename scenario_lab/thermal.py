"""The optional thermal illustration. Off by default, and separate from everything else in the lab.

Thermal calibration is one of the jobs a hydraulics team does: simulate, compare the modeled temperatures with
observed ones, revise a thermal parameter, check again. It is a different thing from comparing a screening model
with a simulator, which is what the rest of the lab does. This module only illustrates its shape:

  1. it reads a file of INVENTED, noisy offline observations of segment outlet temperature from disk;
  2. it models the same temperatures with the stand-in, for the invented conditions written in the same file;
  3. on the families marked "calibration" it finds the one value of a heat-exchange factor that brings the modeled
     temperatures closest to the invented observations;
  4. it replays that value on the other families, marked "replay", and reports the difference before and after.

Every row it reads and writes carries the label of the configuration, which says that the observations are invented
and offline and are not field data. No measurement was collected. Nothing was calibrated, monitored or deployed,
and no model of the lab is changed by the adjustment: the stand-in, the ledger, the surrogate, the screen, the
ranking and the evidence ladder never see these families or the fitted value.

A difference here is modeled minus observed.
"""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from . import bundle, physics, rng
from .casebook import CaseSet, Family
from .config import Config, plan_id

LAYOUT = "scenario-lab-invented-observations/1"
COLUMNS = ("observation_family_id", "role", "season_id", "target_volume_m3", "ground_temp_c", "inlet_temp_c", "viscosity_cst_15c",
           "density_kg_m3", "plan_id", "interval_index", "segment_id", "observed_temperature_c", "label")
CALIBRATION, REPLAY = "calibration", "replay"
DEFAULT_FILE = Path("data") / "fixtures" / "invented_offline_observations.csv"
NOTE = ("An illustration of the shape of a thermal adjustment on invented numbers. Nothing was calibrated, monitored or deployed, "
        "and no model of the lab uses the fitted value.")


class ThermalError(ValueError):
    """The observations file cannot be used, and why."""


def default_path() -> Path:
    return bundle.root() / DEFAULT_FILE


def _cases(cfg: Config, families: list, plan: str) -> CaseSet:
    for family in families:
        family.plan_ordinals = [cfg.plan_index[plan]]
    return CaseSet.build(cfg, families)


def invented_families(cfg: Config) -> list:
    """The conditions of the invented observation families, from the seed: half in each season, in the middle of the
    seasons' ranges. Their identifiers say what they are."""
    settings = cfg.raw["thermal_illustration"]
    out = []
    for role, short in ((CALIBRATION, "CAL"), (REPLAY, "REP")):
        for number in range(int(settings["observation_families"][role])):
            season = ("summer", "winter")[number % 2]
            name = f"OBS-{short}-{number + 1:02d}"
            between = lambda key, low, high: round(low + (high - low) * (0.25 + 0.5 * rng.scalar_uniform(cfg.seed, f"thermal/{name}/{key}")), 2)      # noqa: E731
            out.append(Family(
                family_id=name, season=season, load_band="medium", target_volume_m3=float(round(between("volume", *cfg.raw["load_bands"]["medium"]), 0)),
                ground_temp_c=between("ground", *cfg.raw["seasons"][season]["ground_temp_c"]),
                inlet_temp_c=between("inlet", *cfg.raw["seasons"][season]["inlet_temp_c"]),
                viscosity_cst_15c=between("viscosity", *cfg.raw["liquid"]["viscosity_cst_15c"]),
                density_kg_m3=between("density", *cfg.raw["liquid"]["density_kg_m3"]), split="thermal illustration", purpose=role))
    return out


def invent(cfg: Config) -> list:
    """The rows of the invented observations file: the stand-in with another heat exchange and ground temperature
    than the lab's, plus noise. This is how the fixture is made, and the only place that knows how it was made."""
    settings = cfg.raw["thermal_illustration"]
    made, plan = settings["invention"], plan_id(*settings["plan"])
    families = invented_families(cfg)
    cases = _cases(cfg, families, plan)
    truth = physics.simulate(cfg, cases, with_hidden=False, heat_exchange_factor=made["heat_exchange_factor"], ground_offset_c=made["ground_offset_c"])
    rows = []
    for position, family in enumerate(families):
        block = np.arange(cfg.n_intervals * cfg.n_segments)
        noise = made["noise_sd_c"] * rng.normal(cfg.seed, f"thermal/{family.family_id}/noise", block).reshape(cfg.n_intervals, cfg.n_segments)
        for t in range(cfg.n_intervals):
            for s, segment in enumerate(cfg.segment_ids):
                rows.append([family.family_id, family.purpose, family.season, f"{family.target_volume_m3:.0f}", f"{family.ground_temp_c:.2f}",
                             f"{family.inlet_temp_c:.2f}", f"{family.viscosity_cst_15c:.2f}", f"{family.density_kg_m3:.2f}", plan, t, segment,
                             f"{truth.temperature_c[position, t, s] + noise[t, s]:.2f}", settings["label"]])
    return rows


def read(cfg: Config, path: str | Path | None) -> dict:
    """Reads the observations file, for reading only, and checks that it is what it says: the layout, the label on
    every row, the line's segments and intervals, one observation for each family, interval and segment."""
    source = Path(path) if path else default_path()
    label = cfg.raw["thermal_illustration"]["label"]
    if not source.is_file():
        raise ThermalError(f"No observations file at {source}.")
    with source.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or [name.strip() for name in reader.fieldnames] != list(COLUMNS):
            raise ThermalError(f"{source.name} is not in the {LAYOUT} layout. Expected: {', '.join(COLUMNS)}.")
        rows = list(reader)
    if not rows:
        raise ThermalError(f"{source.name} has no rows.")
    if any(row["label"] != label for row in rows):
        raise ThermalError(f"{source.name} has rows that do not carry the label {label!r}. This illustration reads invented observations only.")
    families, values = {}, {}
    for row in rows:
        name = row["observation_family_id"]
        if row["role"] not in (CALIBRATION, REPLAY) or row["segment_id"] not in cfg.segment_ids or row["plan_id"] not in cfg.plan_index:
            raise ThermalError(f"{source.name}: a row of {name} names a role, a segment or a plan that the lab does not have.")
        try:
            t, s = int(row["interval_index"]), cfg.segment_ids.index(row["segment_id"])
            entry = (row["role"], row["season_id"], row["plan_id"], float(row["target_volume_m3"]), float(row["ground_temp_c"]),
                     float(row["inlet_temp_c"]), float(row["viscosity_cst_15c"]), float(row["density_kg_m3"]))
            observed = float(row["observed_temperature_c"])
        except ValueError:
            raise ThermalError(f"{source.name}: a value of {name} that should be a number is not.") from None
        if families.setdefault(name, entry) != entry:
            raise ThermalError(f"{source.name}: the conditions of {name} change inside the family.")
        grid = values.setdefault(name, np.full((cfg.n_intervals, cfg.n_segments), np.nan))
        if not 0 <= t < cfg.n_intervals or not np.isnan(grid[t, s]):
            raise ThermalError(f"{source.name}: {name} has an interval outside the window, or an observation twice.")
        grid[t, s] = observed
    if any(np.isnan(grid).any() for grid in values.values()):
        raise ThermalError(f"{source.name}: a family does not have one observation for each interval and segment.")
    plans = {entry[2] for entry in families.values()}
    if len(plans) != 1 or not any(entry[0] == CALIBRATION for entry in families.values()) or not any(entry[0] == REPLAY for entry in families.values()):
        raise ThermalError(f"{source.name} needs one plan, and families of both roles.")
    return {"path": str(source), "label": label, "plan": plans.pop(), "names": sorted(families), "families": families, "observed": values}


def run(cfg: Config, store, path: str | Path | None = None) -> dict:
    """Runs the illustration from the observations file and writes its four tables."""
    settings = cfg.raw["thermal_illustration"]
    found = read(cfg, path if path else settings.get("observations_path"))
    names, label = found["names"], found["label"]
    families = []
    for name in names:
        role, season, _, volume, ground, inlet, viscosity, density = found["families"][name]
        families.append(Family(family_id=name, season=season, load_band=cfg.load_band(volume), target_volume_m3=volume, ground_temp_c=ground,
                               inlet_temp_c=inlet, viscosity_cst_15c=viscosity, density_kg_m3=density, split="thermal illustration", purpose=role))
    cases = _cases(cfg, families, found["plan"])
    observed = np.stack([found["observed"][name] for name in names])
    role = np.array([found["families"][name][0] for name in names])
    modeled = lambda factor: physics.simulate(cfg, cases, with_hidden=False, heat_exchange_factor=factor).temperature_c      # noqa: E731
    rmse = lambda values, mask: float(np.sqrt(((values[mask] - observed[mask]) ** 2).mean()))      # noqa: E731
    low, high = settings["adjustment"]["search"]
    steps = int(settings["adjustment"]["steps"])
    grid = [low + (high - low) * number / (steps - 1) for number in range(steps)]
    calibration = role == CALIBRATION
    scores = [rmse(modeled(factor), calibration) for factor in grid]
    best = min(range(steps), key=lambda number: (round(scores[number], 9), number))
    before, after = modeled(1.0), modeled(grid[best])
    n_t, n_s = cfg.n_intervals, cfg.n_segments
    per_family = lambda values: np.repeat(np.asarray(values, dtype=object), n_t * n_s).tolist()      # noqa: E731
    store.write("thermal_family", {
        "observation_family_id": names, "role": role.tolist(), "season_id": [family.season for family in families],
        "target_volume_m3": [family.target_volume_m3 for family in families], "ground_temp_c": [family.ground_temp_c for family in families],
        "inlet_temp_c": [family.inlet_temp_c for family in families], "viscosity_cst_15c": [family.viscosity_cst_15c for family in families],
        "density_kg_m3": [family.density_kg_m3 for family in families], "plan_id": [found["plan"]] * len(names), "label": [label] * len(names)})
    count = len(names) * n_t * n_s
    store.write("thermal_observation", {
        "observation_family_id": per_family(names), "role": per_family(role.tolist()),
        "interval_index": np.tile(np.repeat(np.arange(n_t), n_s), len(names)).tolist(),
        "segment_id": np.tile(np.asarray(cfg.segment_ids, dtype=object), len(names) * n_t).tolist(),
        "observed_temperature_c": observed.reshape(-1), "modeled_before_c": np.round(before, 3).reshape(-1),
        "modeled_after_c": np.round(after, 3).reshape(-1), "label": [label] * count})
    store.write("thermal_adjustment", {
        "parameter": [settings["adjustment"]["parameter"]], "search_low": [float(low)], "search_high": [float(high)], "steps": [steps],
        "fitted_value": [float(grid[best])], "calibration_families": [int(calibration.sum())], "calibration_rows": [int(calibration.sum()) * n_t * n_s],
        "rmse_before_c": [rmse(before, calibration)], "rmse_after_c": [rmse(after, calibration)], "label": [label], "note": [NOTE]})
    rows = []
    for position, name in enumerate(names):
        one = np.zeros(len(names), dtype=bool)
        one[position] = True
        rows.append({"observation_family_id": name, "role": role[position], "season_id": families[position].season, "observations": n_t * n_s,
                     "bias_before_c": float((before[position] - observed[position]).mean()), "rmse_before_c": rmse(before, one),
                     "bias_after_c": float((after[position] - observed[position]).mean()), "rmse_after_c": rmse(after, one), "label": label})
    store.write("thermal_comparison", {key: [row[key] for row in rows] for key in rows[0]})
    replayed = role == REPLAY
    return {"observations_file": Path(found["path"]).name, "label": label, "families": {CALIBRATION: int(calibration.sum()), REPLAY: int(replayed.sum())},
            "parameter": settings["adjustment"]["parameter"], "fitted_value": float(grid[best]),
            "calibration_rmse_c": [round(rmse(before, calibration), 4), round(rmse(after, calibration), 4)],
            "replay_rmse_c": [round(rmse(before, replayed), 4), round(rmse(after, replayed), 4)]}
