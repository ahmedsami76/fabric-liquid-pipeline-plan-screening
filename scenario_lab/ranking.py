"""Ranking the eligible candidates of one comparison, without making a winner out of a coin toss.

Only eligible candidates are ranked, by total variable cost in the comparison's own tariff, from the ledger.
Candidates whose cost is within the declared tolerance of the lowest in their group share a rank: a near-tie is
reported as a tie. Inside a tie the listing follows the cost and then the plan's name, and says that it is a tie.

Beside the lowest-cost choice the ranking names a higher-margin alternative when there is one: the cheapest eligible
candidate of a later rank that has more headroom than the lowest-cost choice, by at least the declared gain, on the
segment-drop allowance (in kPa of differential) or on the temperature band (in degrees C). The two headrooms are
never combined into one number. The alternative is shown with the margin it gains and with any margin it gives up.

Cost differences are taken against the declared same-season reference plan. When that plan is not eligible in the
comparison, its reason is shown and no difference against it is: nothing is "saved" against a plan that cannot run.
A modeled difference is not a booked saving.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import Config
from .screening import ELIGIBLE, FLAGGED, INSUFFICIENT, REJECTED, Screen

NO_SHORTLIST = "no feasible shortlist"
SHORTLIST = "shortlist"
ROLE_LOWEST, ROLE_TIED = "lowest cost eligible", "tied for lowest cost"
ROLE_MARGIN, ROLE_REFERENCE = "higher margin alternative", "reference plan"
MARGINS = (("dp_kpa", "drop_headroom_kpa", "kPa", "drop headroom"), ("temperature_c", "temperature_headroom_c", "degC", "temperature headroom"))


@dataclass
class Ranking:
    rank: np.ndarray                    # 0 for a candidate that is not ranked
    tie_group: np.ndarray               # 0 when the candidate's rank is its own
    lowest: int                         # the first-listed candidate of rank 1, -1 when nothing is eligible
    order: list                         # the eligible candidates in listing order
    tied_with_lowest: list
    higher_margin: int                  # -1 when there is none
    margin_gained: list                 # of the higher-margin alternative: (quantity, amount, unit), each in its own unit
    margin_traded: list                 # what it gives up against the lowest-cost choice, the same way
    reference: int
    reference_status: str
    delta_vs_reference_cu: np.ndarray   # NaN where it is suppressed
    delta_suppressed_reason: str
    outcome: str
    outcome_detail: str                 # for no shortlist: whether the candidates fail, or the evidence is insufficient
    queue: list = field(default_factory=list)       # (index, why) of the cases to check next, in order
    roles: dict = field(default_factory=dict)       # index -> role


def margin_text(gained: list, traded: list) -> str:
    """The trade of a higher-margin alternative in words, each margin in its own unit."""
    name = {quantity: label for quantity, _, _, label in MARGINS}
    amount = lambda value, unit: f"{abs(value):.0f} kPa" if unit == "kPa" else f"{abs(value):.1f} degC"      # noqa: E731
    parts = [f"gains {amount(value, unit)} of {name[quantity]}" for quantity, value, unit in gained]
    parts += [f"gives up {amount(value, unit)} of {name[quantity]}" for quantity, value, unit in traded]
    return "; ".join(parts)


def rank(cfg: Config, screen: Screen, total_cu: np.ndarray, plan_ids: list, reference_plan_id: str) -> Ranking:
    settings = cfg.raw["screening"]
    tolerance, gains = settings["tie_tolerance_fraction"], settings["higher_margin_min_gain"]
    n = len(plan_ids)
    money = np.round(total_cu, 2)
    eligible = [i for i in range(n) if screen.status[i] == ELIGIBLE and np.isfinite(money[i])]
    by_cost = sorted(eligible, key=lambda i: (money[i], plan_ids[i]))
    # Groups: a candidate joins the group of the cheapest candidate before it when its cost is within the tolerance of
    # that cheapest cost. The order never depends on chance or on the order of the input.
    ranks, groups = np.zeros(n, dtype=int), np.zeros(n, dtype=int)
    ordered: list = []
    place, group_number, start = 0, 0, 0
    while start < len(by_cost):
        end = start + 1
        while end < len(by_cost) and money[by_cost[end]] <= money[by_cost[start]] * (1.0 + tolerance):
            end += 1
        place += 1
        members = by_cost[start:end]
        if len(members) > 1:
            group_number += 1
        for index in members:
            ranks[index] = place
            groups[index] = group_number if len(members) > 1 else 0
        ordered.extend(members)
        start = end
    lowest = ordered[0] if ordered else -1
    tied = [i for i in ordered[1:] if ranks[i] == 1]
    higher, gained, traded = -1, [], []
    if lowest >= 0:
        for index in ordered:
            if ranks[index] == 1:
                continue
            change = [(quantity, float(getattr(screen, attribute)[index] - getattr(screen, attribute)[lowest]), unit)
                      for quantity, attribute, unit, _ in MARGINS]
            won = [entry for entry in change if np.isfinite(entry[1]) and entry[1] >= gains[entry[0]]]
            if won:
                higher, gained = index, won
                traded = [entry for entry in change if np.isfinite(entry[1]) and entry[1] < 0 and entry not in won]
                break
    reference = plan_ids.index(reference_plan_id) if reference_plan_id in plan_ids else -1
    reference_status = screen.status[reference] if reference >= 0 else "not among the candidates"
    delta = np.full(n, np.nan)
    suppressed = ""
    if reference >= 0 and reference_status == ELIGIBLE and np.isfinite(money[reference]):
        delta = money - money[reference]
    else:
        suppressed = (f"the reference plan is {reference_status} in this comparison" if reference >= 0
                      else "the reference plan is not among the candidates")
    roles = {}
    if reference >= 0:
        roles[reference] = ROLE_REFERENCE
    if higher >= 0:
        roles[higher] = ROLE_MARGIN
    for index in ([lowest] if lowest >= 0 else []) + tied:
        role = ROLE_TIED if tied else ROLE_LOWEST
        roles[index] = role if index != reference else f"{role} and {ROLE_REFERENCE}"
    detail = ""
    if lowest < 0:
        flagged_count = screen.count(FLAGGED)
        unsure = sum(1 for i in range(n) if screen.status[i] == FLAGGED and any(code in INSUFFICIENT for code in screen.reasons[i]))
        failing = screen.count(REJECTED)
        fail = f"{failing} fails a check" if failing == 1 else f"{failing} fail a check"
        if flagged_count == 0:
            detail = f"definite failures: all {failing} candidates fail a check"
        elif unsure == flagged_count:
            detail = f"insufficient evidence: {flagged_count} candidates could not be judged, {fail}"
        else:
            detail = f"{flagged_count} candidates are too close to a study criterion or lack evidence, {fail}; none could be cleared"
    # What to check next, in order: the lowest-cost choice and what ties with it, the roomier alternative, the reference
    # plan whatever the screen said of it, then flagged candidates that would undercut the lowest-cost choice.
    queue: list = []

    def add(index: int, why: str) -> None:
        if index >= 0 and all(index != known for known, _ in queue) and len(queue) < settings["replay_budget_per_study"]:
            queue.append((index, why))

    add(lowest, "lowest cost among the eligible candidates")
    for index in tied:
        add(index, "within the tie tolerance of the lowest cost")
    add(higher, "eligible with more margin, at a higher cost")
    if reference >= 0 and "pump_unit_unavailable" not in screen.reasons[reference]:
        # Always, whatever the screen said of it: the comparison is against this plan, so its status is worth a check.
        add(reference, "the same-season reference plan" + {ELIGIBLE: "", FLAGGED: ", which the screen could not clear"}.get(
            reference_status, ", to check why the screen ruled it out"))
    ceiling = money[lowest] * (1.0 + tolerance) if lowest >= 0 else np.inf
    # Flagged candidates whose error band reaches a study criterion. Candidates from outside the model's coverage are
    # not offered in any order: the screen has no order to give them.
    flagged = sorted((i for i in range(n) if screen.status[i] == FLAGGED and np.isfinite(money[i]) and money[i] <= ceiling
                      and not any(code in INSUFFICIENT for code in screen.reasons[i])), key=lambda i: (money[i], plan_ids[i]))
    why = ("no dearer than the lowest eligible cost, and its error band reaches a study criterion" if lowest >= 0 else
           "nothing is eligible; of the candidates whose error band reaches a study criterion, among the lowest costs")
    for index in flagged[:settings["flagged_checks_per_study"]]:
        add(index, why)
    return Ranking(ranks, groups, lowest, ordered, tied, higher, gained, traded, reference, reference_status, delta, suppressed,
                   SHORTLIST if lowest >= 0 else NO_SHORTLIST, detail, queue, roles)
