"""The reference stand-in: a seeded, physically inspired generator of segment pressure drops and temperatures.

THIS IS NOT A HYDRAULIC SOLVER. It is a set of textbook-shaped relations with invented constants, built so that the
lab has reference data with plausible trade-offs. docs/22-limitations-and-evidence.md lists what it leaves out.

What it emits, for each steady-state slice (one interval of one case) and each directed segment:

  dp_kpa          the signed pressure drop on the segment: upstream minus downstream, a differential in kPa.
                  Liquid condition and load set a resistance; DRA reduces it; a static term may be negative.
  temperature_c   the temperature of the liquid at the outlet of the segment, in degrees C.

It emits no absolute or gauge pressure at any station, and nothing in the lab reconstructs one: a difference
between two points cannot say what the pressure at either of them is.

Slices are independent. Each is the state the line would settle in at that interval's flow; what happens between
two slices (a transient) is not modeled.

The pump stations appear only through the heat they add: the station at the head of a segment lifts what the
segment drops, and the part of that work that its running units waste warms the liquid. Electricity is not an
output of the stand-in. It is estimated in ledger.py, from assumptions, before anything is simulated.

What no study input describes is drawn once for each scenario family from the seed (how rough each segment is,
how well a batch of DRA works, pump wear, local ground temperature), and each value carries measurement-like noise.
These are what a screening model cannot know, and they are why it is wrong by a measurable amount.

Units: pressure drop in kPa (differential), temperature in degrees C, flow in m3/h.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import rng
from .casebook import CaseSet
from .config import Config

SOURCE_TYPE = "synthetic_stand_in"


@dataclass
class Profiles:
    """Profiles of a set of cases, [case, interval, segment], and the flow they were worked out at, [case, interval]."""
    flow_m3h: np.ndarray
    dp_kpa: np.ndarray                 # signed: upstream minus downstream on the directed segment
    temperature_c: np.ndarray          # at the outlet of the directed segment

    def of(self, quantity: str) -> np.ndarray:
        return {"dp_kpa": self.dp_kpa, "temperature_c": self.temperature_c}[quantity]


def scheduled_flow(cfg: Config, cases: CaseSet) -> np.ndarray:
    """The flow of each interval, [case, interval]: the delivery profile's share of the target volume, capped at the
    rated flow of the pump-mix class. The same rule as the ledger's, which is where delivery is accounted for."""
    requested = cases.target_volume[:, None] * cases.weights / cfg.dt_hours
    return np.minimum(requested, cases.rated[:, None])


def unit_efficiency(eta_max: float, bep_head: float, droop: float, head_per_unit: np.ndarray) -> np.ndarray:
    """Efficiency of a running pump unit that adds this much pressure: highest at its best point, lower to both sides.
    Never below 0.3."""
    return np.maximum(0.3, eta_max * (1.0 - droop * ((head_per_unit - bep_head) / bep_head) ** 2))


def hidden_effects(cfg: Config, cases: CaseSet) -> dict:
    """What no study input describes, drawn once for each family from the seed."""
    hidden = cfg.standin["hidden"]
    n_seg = cfg.n_segments
    per_family = {}
    for family in cases.families:
        name, season = family.effects_of, family.season
        sd_dra = hidden["dra_batch_sd"].get(season, max(hidden["dra_batch_sd"].values()))
        per_family[family.family_id] = {
            "roughness": 1.0 + hidden["roughness_sd"] * rng.normal(cfg.seed, f"hidden/{name}/roughness", np.arange(n_seg)),
            "wear": 1.0 + hidden["pump_wear_sd"] * rng.normal(cfg.seed, f"hidden/{name}/wear", np.arange(n_seg)),
            "ground_local": hidden["ground_local_sd_c"] * rng.normal(cfg.seed, f"hidden/{name}/ground", np.arange(n_seg)),
            "dra_batch": 1.0 + sd_dra * rng.scalar_normal(cfg.seed, f"hidden/{name}/dra"),
        }
    stack = lambda key: np.array([per_family[name][key] for name in cases.family_ids])      # noqa: E731
    return {"roughness": stack("roughness"), "wear": stack("wear"), "ground_local": stack("ground_local"),
            "dra_batch": stack("dra_batch")}


def simulate(cfg: Config, cases: CaseSet, with_hidden: bool = True, heat_exchange_factor: float = 1.0,
             ground_offset_c: float = 0.0) -> Profiles:
    """The stand-in's profiles for a set of cases, without measurement noise. The two last arguments exist for the
    optional thermal illustration, which asks what the stand-in gives with another heat exchange."""
    s = cfg.standin
    n, n_t, n_seg = len(cases), cfg.n_intervals, cfg.n_segments
    units, ppm = cases.units, cases.ppm
    flow = scheduled_flow(cfg, cases)
    if with_hidden:
        hidden = hidden_effects(cfg, cases)
    else:
        hidden = {"roughness": np.ones((n, n_seg)), "wear": np.ones((n, n_seg)), "ground_local": np.zeros((n, n_seg)),
                  "dra_batch": np.ones(n)}
    rho = cases.density
    heat_capacity = rho * s["cp_kj_per_kg_k"]                  # kJ/(m3 K); a pressure in kPa is an energy in kJ/m3
    density_ratio = rho / s["density_ref_kg_m3"]
    dra_base = s["dra_max_reduction"] * ppm / (ppm + s["dra_half_ppm"]) * hidden["dra_batch"]
    drop = np.zeros((n, n_t, n_seg))
    temperature = np.zeros((n, n_t, n_seg))
    for t in range(n_t):
        q = flow[:, t] / cfg.q_ref
        arriving = cases.inlet_temp.astype(float).copy()      # the liquid as it reaches the head of the next segment
        for i in range(n_seg):
            keep = np.exp(-cfg.seg_heat[i] * heat_exchange_factor / np.maximum(q, 0.05))
            ground = cases.ground_temp + hidden["ground_local"][:, i] + ground_offset_c
            mean_temp = arriving
            for _ in range(3):                                 # the drop depends on the temperature, and the temperature on the drop
                viscosity = cases.viscosity * np.exp(-s["viscosity_temp_coeff_per_k"] * (mean_temp - s["viscosity_ref_temp_c"]))
                reduction = np.clip(dra_base * np.clip(1.0 + s["dra_temp_coeff_per_k"] * (mean_temp - s["dra_temp_ref_c"]), 0.5, 1.2), 0.0, 0.8)
                friction = (cfg.seg_k[i] * hidden["roughness"][:, i] * q ** s["friction_flow_exponent"]
                            * (viscosity / s["viscosity_ref_cst"]) ** s["friction_viscosity_exponent"] * density_ratio * (1.0 - reduction))
                dp = friction + cfg.seg_static[i] * density_ratio
                lift = np.maximum(dp, 0.0)                     # what the station at the head of the segment adds
                eta = unit_efficiency(s["pump_eta_max"], s["unit_bep_head_kpa"], s["pump_eta_droop"], lift / units[:, i]) * hidden["wear"][:, i]
                leaving = arriving + lift * (1.0 / eta - 1.0) / heat_capacity
                outlet = ground + (leaving - ground) * keep + friction / heat_capacity * (1.0 + keep) / 2.0
                mean_temp = 0.5 * (leaving + outlet)
            drop[:, t, i], temperature[:, t, i] = dp, outlet
            arriving = outlet
    return Profiles(flow, drop, temperature)


def add_noise(cfg: Config, cases: CaseSet, profiles: Profiles) -> Profiles:
    """Measurement-like noise, seeded for each family and replicate. A case's noise is the same whichever cases are
    generated with it: it is indexed by the plan's place among all candidates, not by the row."""
    noise = cfg.standin["noise"]
    n_t, n_seg = cfg.n_intervals, cfg.n_segments
    block = n_t * n_seg
    drop, temperature = profiles.dp_kpa.copy(), profiles.temperature_c.copy()
    groups: dict = {}
    for row, (position, replicate) in enumerate(zip(cases.family_index, cases.replicate)):
        groups.setdefault((cases.families[position].effects_of, int(replicate)), []).append(row)
    for (family, replicate), rows in groups.items():
        rows = np.array(rows)
        base = (cases.plan_ordinal[rows][:, None] * block + np.arange(block)[None, :]).ravel()
        for channel, (target, sd) in enumerate(((drop, noise["dp_sd_kpa"]), (temperature, noise["temperature_sd_c"]))):
            draws = rng.normal(cfg.seed, f"noise/{family}/r{replicate}/{channel}", base).reshape(len(rows), n_t, n_seg)
            target[rows] = target[rows] + sd * draws
    return Profiles(profiles.flow_m3h, drop, temperature)


def reference(cfg: Config, cases: CaseSet) -> Profiles:
    """The reference profiles of a set of cases: the stand-in with its hidden effects and noise."""
    return add_noise(cfg, cases, simulate(cfg, cases))
