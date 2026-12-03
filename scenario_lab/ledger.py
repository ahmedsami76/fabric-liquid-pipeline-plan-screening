"""The interval ledger: what a plan delivers and what it uses, estimated before anything is simulated.

For each case and each interval the ledger holds the volume delivered, the electricity and the DRA. It is worked out
from the study's assumptions (liquid, ground and inlet temperature, target volume) and the plan's choices (pump-mix
class, DRA class, delivery profile), with planning constants of its own that are written in the configuration under
"ledger". It reads no reference output and no prediction, so it is available when a case is scored, and it is the
same ledger whichever estimator screens the case and whether or not the case is replayed.

  delivered     the delivery profile's share of the target volume in each interval, capped at the rated flow of the
                pump-mix class. m3 = m3/h x hours.
  electricity   for each pump station, the lift it is assumed to add for its segment times the flow, divided by the
                efficiency of its running units, plus a fixed draw for each running unit.
                kWh = (kPa x m3/h / 3600 / efficiency + units x kW) x hours.
                The assumed lift is the ledger's own estimate of the segment's resistance: liquid condition and load
                set it, DRA reduces it. It is an accounting assumption. It is not a predicted pressure drop, it is
                compared with no study criterion, and no chart shows it as a result.
  DRA           the plan's concentration times the delivered volume times the number of injection points.
                litres = ppm x m3 x points x 0.001.

Every quantity is counted once for each case and interval. Nothing here is counted for each profile row: a case
has several segments, and a table of profiles must never be summed to get a volume, an energy or a cost.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .casebook import CaseSet
from .config import Config
from .physics import unit_efficiency

PPM_TO_LITRES_PER_M3 = 1e-3          # 1 ppm by volume is 0.001 litre of DRA for each m3 of liquid
SOURCE = "ledger estimate from assumptions"


@dataclass
class Ledger:
    """Arrays are [case, interval], except hours, which is [interval]."""
    hours: np.ndarray
    requested_m3: np.ndarray
    delivered_m3: np.ndarray
    flow_m3h: np.ndarray
    electricity_kwh: np.ndarray
    dra_litres: np.ndarray
    assumed_lift_kpa: np.ndarray        # the sum over the pump stations of the lift the ledger assumed


def build(cfg: Config, cases: CaseSet) -> Ledger:
    a = cfg.raw["ledger"]
    hours = np.full(cfg.n_intervals, cfg.dt_hours)
    requested_flow = cases.target_volume[:, None] * cases.weights / hours[None, :]
    flow = np.minimum(requested_flow, cases.rated[:, None])
    q = flow / cfg.q_ref
    weight = a["nominal_temperature_inlet_weight"]
    nominal = weight * cases.inlet_temp + (1.0 - weight) * cases.ground_temp
    viscosity = cases.viscosity * np.exp(-a["viscosity_temp_coeff_per_k"] * (nominal - a["viscosity_ref_temp_c"]))
    density_ratio = cases.density / a["density_ref_kg_m3"]
    condition = (viscosity / a["viscosity_ref_cst"]) ** a["friction_viscosity_exponent"] * density_ratio
    reduction = a["dra_max_reduction"] * cases.ppm / (cases.ppm + a["dra_half_ppm"])
    # [case, interval, segment]: the resistance the ledger assumes, and what each station adds for its segment
    friction = (cfg.seg_k[None, None, :] * (q ** a["friction_flow_exponent"])[:, :, None]
                * (condition * (1.0 - reduction))[:, None, None])
    lift = np.maximum(friction + cfg.seg_static[None, None, :] * density_ratio[:, None, None], 0.0)
    units = cases.units[:, None, :]
    eta = unit_efficiency(a["pump_eta_max"], a["unit_bep_head_kpa"], a["pump_eta_droop"], lift / units)
    power_kw = (lift * flow[:, :, None] / 3600.0 / eta).sum(axis=2) + cases.units.sum(axis=1)[:, None] * a["unit_overhead_kw"]
    delivered = flow * hours[None, :]
    dra = cases.ppm[:, None] * delivered * a["dra_injection_points"] * PPM_TO_LITRES_PER_M3
    return Ledger(hours, requested_flow * hours[None, :], delivered, flow, power_kw * hours[None, :], dra, lift.sum(axis=2))


STORED = ("requested_m3", "delivered_m3", "flow_m3h", "electricity_kwh", "dra_litres", "assumed_lift_kpa")


def from_stored(cfg: Config, arrays: dict) -> Ledger:
    """The ledger of a set of cases as job 1 stored it: {name: [case, interval]} with the names of STORED and
    interval_hours. What is priced is what was stored, so that every job and every view reads one ledger."""
    return Ledger(arrays["interval_hours"][0].copy() if len(arrays["interval_hours"]) else np.full(cfg.n_intervals, cfg.dt_hours),
                  arrays["requested_m3"], arrays["delivered_m3"], arrays["flow_m3h"], arrays["electricity_kwh"], arrays["dra_litres"],
                  arrays["assumed_lift_kpa"])


def delivery(cfg: Config, cases: CaseSet, ledger: Ledger) -> dict:
    """What was promised and what the ledger delivers, one value for each case.

    shortfall is the part of the target that is not delivered, as a fraction of the target. The promise is met when
    it is within the declared tolerance. hours_to_target is the time at which the cumulative delivery first reaches
    the target less the tolerance, and is empty when it never does."""
    tolerance = cfg.raw["screening"]["delivery_tolerance_fraction"]
    target = cases.target_volume
    total = ledger.delivered_m3.sum(axis=1)
    shortfall = np.maximum(0.0, (target - total) / target)
    cumulative = np.cumsum(ledger.delivered_m3, axis=1)
    reached = cumulative >= (target * (1.0 - tolerance))[:, None] - 1e-9
    elapsed = np.cumsum(ledger.hours)
    first = np.where(reached.any(axis=1), elapsed[np.argmax(reached, axis=1)], np.nan)
    window = float(ledger.hours.sum())
    return {"target_m3": target, "delivered_m3": total, "shortfall_fraction": shortfall, "met": shortfall <= tolerance + 1e-12,
            "hours_to_target": first, "window_hours": np.full(len(target), window), "throughput_m3h": total / window}
