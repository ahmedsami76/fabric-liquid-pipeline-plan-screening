"""The inputs of the screening models: only what is known before a study is run.

A feature row describes one steady-state slice, that is one interval of one case: the liquid and ground assumptions
of the family, the plan's choices, and the flow the delivery profile schedules. No reference output is among them,
and no identifier of a family, a case or a replicate, because an identifier would let a model memorise what it is
asked to predict.

The transforms below (a flow power for friction, a saturating term for DRA, an exponential for heat exchange, the
work of each running pump unit) are modelling assumptions with their own constants, set in the configuration under
"model". They are deliberately not the generator's constants: a screening model does not get to read the physics it
stands in for.

What is predicted, for each slice and each directed segment:

  dp_kpa          the signed pressure drop, upstream minus downstream (kPa differential)
  temperature_c   the temperature at the segment outlet (degrees C)
"""
from __future__ import annotations

import numpy as np

from .casebook import CaseSet
from .config import ORIENTATION, QUANTITIES, UNITS, Config, digest
from .physics import Profiles, scheduled_flow

__all__ = ["QUANTITIES", "UNITS", "ORIENTATION", "channels", "channel_names", "build", "column_names", "schema_hash", "targets",
           "to_profiles", "by_quantity"]


def channels(cfg: Config) -> list[tuple[int, str]]:
    """The model's outputs: (segment position, quantity)."""
    return [(position, quantity) for quantity in QUANTITIES for position in range(cfg.n_segments)]


def channel_names(cfg: Config) -> list[str]:
    return [f"{cfg.segment_ids[position]}:{quantity}" for position, quantity in channels(cfg)]


def _columns(cfg: Config, q: np.ndarray, ground, inlet, viscosity, density, ppm, units) -> dict:
    """Every feature column from the base inputs. q is [cases, intervals]; the others are one value for each case."""
    model = cfg.raw["model"]
    n_t = q.shape[1]
    wide = lambda values: np.repeat(np.asarray(values, dtype=float)[:, None], n_t, axis=1)      # noqa: E731
    tg, ti = wide((ground - 10.0) / 10.0), wide((inlet - 25.0) / 10.0)
    lv, rd = wide(np.log(viscosity / 12.0)), wide((density - 868.0) / 20.0)
    d = wide(ppm / (ppm + model["dra_half_ppm_assumed"]))
    fr = q ** 1.8
    # Friction with a textbook correction for viscosity at the inlet temperature: an assumed exponent and an assumed
    # temperature coefficient, not the generator's.
    fv = fr * wide((viscosity / 12.0) ** model["viscosity_exponent_assumed"]
                   * np.exp(-model["viscosity_exponent_assumed"] * model["viscosity_temp_coeff_assumed"] * (inlet - 15.0)))
    keep = np.exp(-model["heat_exchange_assumed"] / np.maximum(q, 0.05))
    columns = {
        "bias": np.ones_like(q), "q": q, "q2": q ** 2, "fr": fr,
        "fr*lv": fr * lv, "fr*tg": fr * tg, "fr*ti": fr * ti, "fr*rd": fr * rd, "fr*tg*ti": fr * tg * ti,
        "fr*tg2": fr * tg ** 2, "fr*ti2": fr * ti ** 2, "fr*lv*tg": fr * lv * tg, "fr*lv*ti": fr * lv * ti,
        "fr*d": fr * d, "fr*d*tg": fr * d * tg, "fr*d*ti": fr * d * ti, "fr*d*lv": fr * d * lv, "fr*d2": fr * d ** 2,
        "tg": tg, "ti": ti, "lv": lv, "rd": rd, "d": d, "tg*ti": tg * ti, "d*tg": d * tg, "d*ti": d * ti,
        "keep": keep, "ti*keep": ti * keep, "tg*keep": tg * keep, "fr*keep": fr * keep, "fr*d*keep": fr * d * keep,
        "keep2": keep ** 2, "ti*keep2": ti * keep ** 2, "tg*keep2": tg * keep ** 2,
        "fv": fv, "fv*d": fv * d, "fv*tg": fv * tg, "fv*d*tg": fv * d * tg, "fv*d2": fv * d ** 2, "fv*keep": fv * keep,
        "fv*q": fv * q, "fv*d*q": fv * d * q, "tg*q": tg * q, "ti*q": ti * q,
    }
    # The work of the running units at each station: an assumed lift for each unit, and how far that is from an
    # assumed best point. Heat that a station wastes warms the liquid downstream of it.
    lift = fv * (1.0 - 0.5 * d)
    for position in range(cfg.n_pump):
        running = wide(units[:, position])
        per_unit = lift / running
        columns[f"u{position + 1}"] = running
        columns[f"w{position + 1}"] = per_unit
        columns[f"w{position + 1}^2"] = (per_unit - model["unit_bep_head_assumed"] / 3600.0) ** 2 * lift
    return columns


def build(cfg: Config, cases: CaseSet) -> tuple[np.ndarray, list[str]]:
    """The feature matrix, one row for each (case, interval) in that order, and the names of its columns."""
    n, n_t = len(cases), cfg.n_intervals
    flow = scheduled_flow(cfg, cases)
    columns = _columns(cfg, flow / cfg.q_ref, cases.ground_temp, cases.inlet_temp, cases.viscosity, cases.density, cases.ppm, cases.units)
    names = list(columns)
    return np.stack([columns[name].reshape(n * n_t) for name in names], axis=1), names


def column_names(cfg: Config) -> list[str]:
    one = np.ones(1)
    return list(_columns(cfg, np.ones((1, cfg.n_intervals)), one, one, one, one, one, np.ones((1, cfg.n_pump))))


def schema_hash(cfg: Config) -> str:
    """Names the feature schema: the columns, the outputs, and the constants of the transforms."""
    return "fs-" + digest({"columns": column_names(cfg), "channels": channel_names(cfg), "constants": cfg.raw["model"],
                           "q_ref": cfg.q_ref, "interval_minutes": cfg.interval_minutes})


def targets(cfg: Config, profiles: Profiles) -> np.ndarray:
    """The reference values of every output, one row for each (case, interval): [rows, channels]."""
    n, n_t = profiles.flow_m3h.shape
    return np.stack([profiles.of(quantity)[:, :, position].reshape(n * n_t) for position, quantity in channels(cfg)], axis=1)


def to_profiles(cfg: Config, cases: CaseSet, values: np.ndarray) -> Profiles:
    """Predicted outputs [rows, channels] laid out as profiles, with the plan's own scheduled flows."""
    n, n_t, n_seg = len(cases), cfg.n_intervals, cfg.n_segments
    out = {quantity: np.full((n, n_t, n_seg), np.nan) for quantity in QUANTITIES}
    for column, (position, quantity) in enumerate(channels(cfg)):
        out[quantity][:, :, position] = values[:, column].reshape(n, n_t)
    return Profiles(scheduled_flow(cfg, cases), out["dp_kpa"], out["temperature_c"])


def by_quantity(cfg: Config, per_channel: np.ndarray) -> dict:
    """Values for each output [cases, channels] laid out by quantity: {quantity: [cases, segment]}."""
    n, n_seg = per_channel.shape[0], cfg.n_segments
    out = {quantity: np.full((n, n_seg), np.nan) for quantity in QUANTITIES}
    for column, (position, quantity) in enumerate(channels(cfg)):
        out[quantity][:, position] = per_channel[:, column]
    return out
