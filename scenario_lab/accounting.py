"""One pricing path for every estimator and every replay.

Costs are priced from the interval ledger (ledger.py) and from nothing else. The ledger does not depend on which
model screened a case or on whether the case was replayed, so a plan has one modeled cost in a study:

  electricity   the sum over the intervals of kWh x CU/kWh of that interval.
  DRA           total litres x CU/litre.
  total         the two added once. Per delivered m3: the total divided by the delivered volume, and only when the
                delivery promise is met, because a partial delivery is not comparable.

Left out, and said so wherever a cost is shown: demand charges, fixed charges, pump starts, maintenance, labour,
DRA logistics, losses, carbon, and every capital cost. There is no credit for energy saved: a difference between
two plans is the difference of their totals, counted once. A modeled difference is not a booked saving.

Currency is CU, a fictional unit.
"""
from __future__ import annotations

import numpy as np

from .config import Config
from .ledger import Ledger

OMITTED = ("demand and fixed charges", "pump starts and maintenance", "labour", "DRA logistics and storage", "losses and shrinkage",
           "carbon costs", "every capital cost")


def cost(cfg: Config, ledger: Ledger, tariff_id: str, met: np.ndarray | None = None) -> dict:
    """Totals for each case under one tariff. Every value is an array with one entry for each case. `met` says where
    the delivery promise is met; elsewhere the cost per m3 is left empty."""
    prices = cfg.tariffs[tariff_id]
    electricity_cu = (ledger.electricity_kwh * prices[None, :]).sum(axis=1)
    dra_litres = ledger.dra_litres.sum(axis=1)
    dra_cu = dra_litres * cfg.dra_price
    delivered = ledger.delivered_m3.sum(axis=1)
    total = electricity_cu + dra_cu
    valid = delivered > 0 if met is None else (delivered > 0) & met
    with np.errstate(divide="ignore", invalid="ignore"):
        per_m3 = np.where(valid, total / np.where(delivered > 0, delivered, 1.0), np.nan)
    return {"electricity_kwh": ledger.electricity_kwh.sum(axis=1), "electricity_cu": electricity_cu, "dra_litres": dra_litres,
            "dra_cu": dra_cu, "total_cu": total, "delivered_m3": delivered, "cu_per_m3": per_m3,
            "throughput_m3h": delivered / float(ledger.hours.sum())}


def price_and_consumption(base: float, price_only: float, consumption_only: float, both: float) -> dict:
    """Splits a change of cost between two studies of one plan into what the tariff did and what consumption did.

    base              first conditions at the first tariff
    price_only        first conditions at the second tariff
    consumption_only  second conditions at the first tariff
    both              second conditions at the second tariff

    The four parts add up to the whole change exactly. The interaction is what cannot be given to either alone.
    """
    price = price_only - base
    used = consumption_only - base
    return {"total_change": both - base, "price_effect": price, "consumption_effect": used,
            "interaction": both - base - price - used}
