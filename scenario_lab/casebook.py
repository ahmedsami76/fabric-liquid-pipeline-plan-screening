"""The casebook: scenario families, candidate plans, cases and studies, all from the configuration and its seed.

Words used here and everywhere else:

  plan      one candidate: a pump-mix class, a DRA class and a delivery-profile class. Study labels, not settings.
  family    one independent scenario: liquid and ground conditions, a target volume, an optional planned outage.
            Everything that belongs to a family (its plans, its intervals, its replicates) stays in one split.
  case      one family, one replicate, one plan: the unit that has a ledger and a profile of segment drops and
            temperatures.
  study     one comparison: a family, a tariff and the declared same-season reference plan. Its candidates are
            every plan, and each (study, plan) is a study case.

Families of the pool are drawn from the seasons' ranges; study families are written out in the configuration.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import rng
from .config import Config

SPLITS = ("train", "tune", "calibrate", "test")
POOL, STUDY, CHALLENGE = "pool", "study", "challenge"


@dataclass
class Family:
    family_id: str
    season: str
    load_band: str
    target_volume_m3: float
    ground_temp_c: float
    inlet_temp_c: float
    viscosity_cst_15c: float
    density_kg_m3: float
    split: str
    purpose: str
    replicates: int = 1
    outage_station_id: str = ""
    outage_units: int = 0
    plan_ordinals: list = field(default_factory=list)
    effects_key: str = ""            # the family whose unmodelled effects this one shares; itself when empty

    @property
    def effects_of(self) -> str:
        return self.effects_key or self.family_id


@dataclass
class Casebook:
    cfg: Config
    families: list
    studies: list

    def family(self, family_id: str) -> Family:
        return self._by_id[family_id]

    def __post_init__(self):
        self._by_id = {family.family_id: family for family in self.families}

    def cases(self, splits=None, families=None) -> "CaseSet":
        """The cases of the named splits (or families), in a fixed order."""
        chosen = [family for family in self.families
                  if (splits is None or family.split in splits) and (families is None or family.family_id in families)]
        return CaseSet.build(self.cfg, chosen)


def case_id(family_id: str, replicate: int, plan_ordinal: int) -> str:
    return f"C-{family_id}-r{replicate}-p{plan_ordinal:02d}"


def _split_counts(count: int, shares: dict) -> dict:
    """How many families of a cell go to each split: every split gets at least one when there are enough, and what
    rounding leaves over goes to train."""
    counts = {name: int(round(count * shares[name])) for name in SPLITS}
    if count >= len(SPLITS):
        for name in SPLITS:
            counts[name] = max(1, counts[name])
    counts["train"] += count - sum(counts.values())
    if counts["train"] < 1:
        raise ValueError(f"A cell of {count} families leaves none for training with these shares.")
    return counts


def build(cfg: Config) -> Casebook:
    raw, seed = cfg.raw, cfg.seed
    book = raw["casebook"]
    challenge = {tuple(cell) for cell in book["challenge_cells"]}
    n_plans = len(cfg.plan_ids)
    families: list[Family] = []
    for season, cells in book["families_per_cell"].items():
        ground, inlet = raw["seasons"][season]["ground_temp_c"], raw["seasons"][season]["inlet_temp_c"]
        for band, count in cells.items():
            low, high = raw["load_bands"][band]
            cell_id = f"F-{season[0].upper()}{band[0].upper()}"
            if (season, band) in challenge:
                splits = [CHALLENGE] * count
            else:
                counts = _split_counts(count, book["split_shares"])
                labels = [name for name in SPLITS for _ in range(counts[name])]
                splits = [""] * count
                for label, position in zip(labels, rng.order(seed, f"split/{season}/{band}", count)):
                    splits[position] = label
            for number in range(count):
                name = f"{cell_id}-{number + 1:02d}"
                family = Family(
                    family_id=name, season=season, load_band=band,
                    target_volume_m3=round(rng.scalar_uniform(seed, f"family/{name}/volume", low, high), 0),
                    ground_temp_c=round(rng.scalar_uniform(seed, f"family/{name}/ground", *ground), 2),
                    inlet_temp_c=round(rng.scalar_uniform(seed, f"family/{name}/inlet", *inlet), 2),
                    viscosity_cst_15c=round(rng.scalar_uniform(seed, f"family/{name}/viscosity", *raw["liquid"]["viscosity_cst_15c"]), 2),
                    density_kg_m3=round(rng.scalar_uniform(seed, f"family/{name}/density", *raw["liquid"]["density_kg_m3"]), 1),
                    split=splits[number], purpose=POOL,
                    replicates=2 if rng.scalar_uniform(seed, f"family/{name}/replicated") < book["replicate_share"] else 1)
                family.plan_ordinals = sorted(rng.order(seed, f"plans/{name}", n_plans)[:book["plans_per_family"]])
                families.append(family)
    for name, entry in book["study_families"].items():
        families.append(Family(
            family_id=name, season=entry["season"], load_band=cfg.load_band(entry["target_volume_m3"]),
            target_volume_m3=float(entry["target_volume_m3"]), ground_temp_c=float(entry["ground_temp_c"]),
            inlet_temp_c=float(entry["inlet_temp_c"]), viscosity_cst_15c=float(entry["viscosity_cst_15c"]),
            density_kg_m3=float(entry["density_kg_m3"]), split=STUDY, purpose=STUDY,
            outage_station_id=entry.get("outage_station_id", ""), outage_units=int(entry.get("outage_units", 0)),
            plan_ordinals=list(range(n_plans)), effects_key=entry.get("same_unmodelled_effects_as", "")))
    known = {family.family_id for family in families}
    studies = []
    for entry in book["studies"]:
        if entry["family_id"] not in known or entry["tariff_id"] not in cfg.tariffs:
            raise ValueError(f"Study {entry['study_id']} names a family or a tariff that the configuration does not have.")
        studies.append(dict(entry, reference_plan_id=cfg.named_plans["reference"]))
    return Casebook(cfg, families, studies)


@dataclass
class CaseSet:
    """Cases as arrays, one row for each case: what the generator, the features and the screen all read."""
    cfg: Config
    case_ids: list
    family_ids: list
    family_index: np.ndarray        # row -> position in `families`
    families: list
    replicate: np.ndarray
    plan_ordinal: np.ndarray
    season: list
    load_band: list
    split: list
    target_volume: np.ndarray
    ground_temp: np.ndarray
    inlet_temp: np.ndarray
    viscosity: np.ndarray
    density: np.ndarray
    available: np.ndarray           # False: the plan asks for a pump unit that the planned outage takes away

    def __len__(self) -> int:
        return len(self.case_ids)

    @property
    def units(self) -> np.ndarray:
        return self.cfg.plan_units[self.plan_ordinal]

    @property
    def ppm(self) -> np.ndarray:
        return self.cfg.plan_ppm[self.plan_ordinal]

    @property
    def weights(self) -> np.ndarray:
        return self.cfg.plan_weights[self.plan_ordinal]

    @property
    def rated(self) -> np.ndarray:
        return self.cfg.plan_rated[self.plan_ordinal]

    @property
    def plan_ids(self) -> list:
        return [self.cfg.plan_ids[ordinal] for ordinal in self.plan_ordinal]

    def subset(self, mask) -> "CaseSet":
        mask = np.asarray(mask)
        rows = np.flatnonzero(mask) if mask.dtype == bool else mask
        take = lambda values: [values[row] for row in rows]      # noqa: E731
        return CaseSet(self.cfg, take(self.case_ids), take(self.family_ids), self.family_index[rows], self.families,
                       self.replicate[rows], self.plan_ordinal[rows], take(self.season), take(self.load_band), take(self.split),
                       self.target_volume[rows], self.ground_temp[rows], self.inlet_temp[rows], self.viscosity[rows],
                       self.density[rows], self.available[rows])

    @staticmethod
    def build(cfg: Config, families: list) -> "CaseSet":
        ids, family_ids, family_index, replicate, plan, available = [], [], [], [], [], []
        for position, family in enumerate(families):
            installed = cfg.units_installed.copy()
            if family.outage_station_id:
                installed[cfg.pump_station_ids.index(family.outage_station_id)] -= family.outage_units
            for rep in range(family.replicates):
                for ordinal in family.plan_ordinals:
                    ids.append(case_id(family.family_id, rep, ordinal))
                    family_ids.append(family.family_id)
                    family_index.append(position)
                    replicate.append(rep)
                    plan.append(ordinal)
                    available.append(bool((cfg.plan_units[ordinal] <= installed).all()))
        index = np.array(family_index, dtype=int)
        pick = lambda name: np.array([getattr(families[i], name) for i in index], dtype=float)      # noqa: E731
        return CaseSet(cfg, ids, family_ids, index, list(families), np.array(replicate, dtype=int), np.array(plan, dtype=int),
                       [families[i].season for i in index], [families[i].load_band for i in index],
                       [families[i].split for i in index], pick("target_volume_m3"), pick("ground_temp_c"),
                       pick("inlet_temp_c"), pick("viscosity_cst_15c"), pick("density_kg_m3"), np.array(available, dtype=bool))
