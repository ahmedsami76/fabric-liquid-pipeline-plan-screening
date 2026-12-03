"""Job 3, screen and shortlist: every study's candidates priced, predicted, screened, ranked and given evidence.

For each study: read the stored ledger of every candidate and price it once under the study's tariff; predict the
segment drops and temperatures of every candidate; screen them against the illustrative study criteria with the
model's own error band; rank what is eligible; ask for a replay of the few cases the shortlist says to check next;
bring what the replays say into the statuses, and rank again. Then the run measures how its verdicts stand against
reference data it has not used, splits cost changes into price and consumption, lays the modeled cost out by
planning period, records what was timed, and checks its own outputs.

What this job never does: let a replay or a point prediction clear a case, let a flagged or a rejected case take a
place on a shortlist, show a cost difference against a reference plan that is not eligible, price a plan from
anything but the ledger, or call anything solver-checked or engineer-reviewed.
"""
from __future__ import annotations

import json
import time

import numpy as np

from . import CODE_VERSION, accounting, adapters, casebook, evidence, features, job_train, ledger, models, physics, ranking, screening
from .casebook import CHALLENGE
from .config import Config, digest
from .contracts import table as contract
from .screening import ELIGIBLE, FLAGGED, REJECTED
from .tables import CHECKS, EVIDENCE, SCREENING, SETUP, TRIAGE, Timer, interval_arrays, interval_columns, profile_arrays, profile_columns

BASIS_LOWEST, BASIS_MARGIN, BASIS_REFERENCE = "lowest cost eligible", "higher margin alternative", "reference plan"
STUDY_REPLAYS, SUPPLIED_MODEL = "study replays", "model predictions (supplied file)"
ESTIMATOR = models.SURROGATE
MEASURED, NOT_MEASURED = "measured locally: computation only", "not measured"
TIMING_BASIS = "wall clock of one process on the machine that ran the lab"


def _none(value):
    """A number for a table: None instead of NaN."""
    return None if value is None or (isinstance(value, float) and np.isnan(value)) else value


def _amounts(entries: list) -> str:
    """Margins of a higher-margin alternative in words, each in its own unit."""
    label = {quantity: name for quantity, _, _, name in ranking.MARGINS}
    return "; ".join((f"{abs(value):.0f} kPa" if unit == "kPa" else f"{abs(value):.1f} degC") + f" of {label[quantity]}"
                     for quantity, value, unit in entries)


def stored_ledger(cfg: Config, rows: dict, cases) -> ledger.Ledger:
    return ledger.from_stored(cfg, interval_arrays(cfg, rows, cases.case_ids, ledger.STORED + ("interval_hours",)))


def screen_study(cfg: Config, book: casebook.Casebook, model: dict, study: dict, ledger_rows: dict, supplied: dict, anomalies: dict) -> dict:
    """Everything the lab works out for one study, from its fixed brief to its shortlist with evidence."""
    seconds, mark = {}, time.perf_counter()

    def lap(name: str) -> None:
        nonlocal mark
        now = time.perf_counter()
        seconds[name] = seconds.get(name, 0.0) + now - mark
        mark = now

    settings = cfg.raw["screening"]
    sid = study["study_id"]
    family = book.family(study["family_id"])
    cases = book.cases(families={family.family_id})
    plans, n = cases.plan_ids, len(cases)
    books = stored_ledger(cfg, ledger_rows, cases)
    delivered = ledger.delivery(cfg, cases, books)
    cost = accounting.cost(cfg, books, study["tariff_id"], delivered["met"])
    lap("inputs")
    predicted = features.to_profiles(cfg, cases, model[ESTIMATOR].predict(features.build(cfg, cases)[0]))
    coverage, why = screening.coverage_of(cfg, model["coverage"], family)
    band = features.by_quantity(cfg, model["bands"][ESTIMATOR].halfwidth(cases.season))
    screen = screening.screen(cfg, cases, predicted, band, [coverage] * n, delivered)
    screened = list(screen.status)                      # what the screen said before any replay was looked at
    rank = ranking.rank(cfg, screen, cost["total_cu"], plans, study["reference_plan_id"])
    lap("screening")
    requested: dict = {}
    found = evidence.empty(n)
    for _ in range(int(settings["replay_rounds"])):
        new = [(row, reason) for row, reason in rank.queue if row not in requested][:settings["replay_budget_per_study"] - len(requested)]
        if not new:
            break
        for row, reason in new:
            requested[row] = (len(requested) + 1, reason)
        rows = [row for row, _ in new]
        arrived = {row: supplied[(sid, plans[row])] for row in rows if (sid, plans[row]) in supplied}
        stand_in = evidence.stand_in_replays(cfg, sid, cases, [row for row in rows if row not in arrived], anomalies)
        evidence.collect(cfg, cases, predicted, screened, band, {**stand_in, **arrived}, anomalies, found)
        for row in rows:
            screening.add_replay(screen, row, evidence.outcome_of(found, row))
        rank = ranking.rank(cfg, screen, cost["total_cu"], plans, study["reference_plan_id"])
    lap("evidence and triage")
    return {"study": study, "family": family, "cases": cases, "predicted": predicted, "coverage": coverage, "coverage_note": "; ".join(why),
            "band": band, "screen": screen, "screened": screened, "ledger": books, "delivered": delivered, "cost": cost, "rank": rank,
            "requested": requested, "evidence": found, "seconds": seconds}


# ------------------------------------------------------------------------------------------------- table rows
def study_tables(cfg: Config, results: list, version: str) -> dict:
    out: dict = {name: [] for name in ("case_screening", "study_ranking", "study_summary", "case_evidence", "case_cost")}
    settings = cfg.raw["screening"]
    screened_by = f"{ESTIMATOR} {version}"
    for result in results:
        study, cases, screen, rank, cost, ev, delivered = (result[key] for key in ("study", "cases", "screen", "rank", "cost", "evidence", "delivered"))
        sid, plans, n = study["study_id"], cases.plan_ids, len(cases)
        money = np.round(cost["total_cu"], 2)
        order = {row: number + 1 for number, row in enumerate(rank.order)}
        queue = result["requested"]
        shortlist = set(rank.order[:settings["shortlist_size"]]) | ({rank.reference} if rank.reference >= 0 else set())
        gained, traded = _amounts(rank.margin_gained), _amounts(rank.margin_traded)
        for row in range(n):
            reasons = screen.reasons[row]
            status = screen.status[row]
            whole = lambda value: None if value < 0 else int(value)      # noqa: E731
            out["case_screening"].append({
                "study_case_id": f"{sid}|{plans[row]}", "study_id": sid, "plan_id": plans[row], "case_id": cases.case_ids[row], "status": status,
                "status_kind": "" if status == ELIGIBLE else screening.kind_of(reasons), "screened_status": result["screened"][row],
                "reason_code": reasons[0] if reasons and status != ELIGIBLE else "",
                "reason_text": screening.REASON_TEXT[reasons[0]] if reasons and status != ELIGIBLE else "",
                "all_reason_codes": ";".join(reasons), "coverage": screen.coverage[row],
                "temperature_headroom_c": _none(float(screen.temperature_headroom_c[row])), "temperature_edge": screen.temperature_edge[row],
                "temperature_segment_id": screen.temperature_segment[row], "temperature_interval": whole(screen.temperature_interval[row]),
                "temperature_standing": screen.temperature_standing[row],
                "drop_headroom_kpa": _none(float(screen.drop_headroom_kpa[row])), "drop_segment_id": screen.drop_segment[row],
                "drop_interval": whole(screen.drop_interval[row]), "drop_standing": screen.drop_standing[row],
                "delivered_m3": float(screen.delivered_m3[row]), "target_m3": float(screen.target_m3[row]),
                "shortfall_m3": float(screen.shortfall_m3[row]), "estimator": ESTIMATOR, "model_version_id": version})
            out["study_ranking"].append({
                "study_case_id": f"{sid}|{plans[row]}", "study_id": sid, "plan_id": plans[row], "status": status, "rank": int(rank.rank[row]) or None,
                "tie_group": int(rank.tie_group[row]) or None, "list_order": order.get(row), "shortlist_role": rank.roles.get(row, ""),
                "total_variable_cost_cu": float(money[row]), "cu_per_m3": _none(float(cost["cu_per_m3"][row])),
                "delta_vs_reference_cu": None if status == REJECTED else _none(float(rank.delta_vs_reference_cu[row])),
                "margin_gained": gained if row == rank.higher_margin else "", "margin_traded": traded if row == rank.higher_margin else "",
                "in_shortlist": row in shortlist, "check_order": queue.get(row, (None, ""))[0], "check_reason": queue.get(row, (None, ""))[1]})
            out["case_evidence"].append({
                "study_case_id": f"{sid}|{plans[row]}", "study_id": sid, "plan_id": plans[row], "evidence_level": ev.level[row],
                "screened_by": screened_by, "replay_status": ev.replay_status[row], "replay_source_type": ev.source_type[row],
                "replay_standing": ev.standing[row], "replay_agrees": ev.agrees[row],
                "max_abs_dp_diff_kpa": _none(float(ev.max_dp_diff[row])), "max_abs_temperature_diff_c": _none(float(ev.max_temperature_diff[row])),
                "replay_share_within_band": _none(float(ev.share_within_band[row])),
                "replay_drop_headroom_kpa": _none(float(ev.replay_drop_headroom[row])),
                "replay_temperature_headroom_c": _none(float(ev.replay_temperature_headroom[row])),
                "solver_check": evidence.NOT_PERFORMED, "engineer_review": evidence.NOT_PERFORMED, "note": ev.note[row]})
            out["case_cost"].append({
                "study_case_id": f"{sid}|{plans[row]}", "study_id": sid, "plan_id": plans[row], "tariff_id": study["tariff_id"],
                "cost_source": ledger.SOURCE, "electricity_kwh": float(cost["electricity_kwh"][row]),
                "electricity_cu": float(cost["electricity_cu"][row]), "dra_litres": float(cost["dra_litres"][row]),
                "dra_cu": float(cost["dra_cu"][row]), "total_variable_cost_cu": float(cost["total_cu"][row]),
                "delivered_m3": float(cost["delivered_m3"][row]), "target_m3": float(delivered["target_m3"][row]),
                "delivery_met": bool(delivered["met"][row]), "cu_per_m3": _none(float(cost["cu_per_m3"][row])),
                "window_hours": float(delivered["window_hours"][row]), "hours_to_target": _none(float(delivered["hours_to_target"][row])),
                "throughput_m3h": float(cost["throughput_m3h"][row])})
        reference = rank.reference
        reference_ok = reference >= 0 and rank.reference_status == ELIGIBLE
        reference_reasons = screen.reasons[reference] if reference >= 0 else []
        spent = result["seconds"]
        out["study_summary"].append({
            "study_id": sid, "outcome": rank.outcome, "outcome_detail": rank.outcome_detail, "coverage": result["coverage"],
            "coverage_note": result["coverage_note"], "candidates": n, "eligible": screen.count(ELIGIBLE), "flagged": screen.count(FLAGGED),
            "rejected": screen.count(REJECTED),
            "lowest_cost_plan_id": plans[rank.lowest] if rank.lowest >= 0 else "",
            "lowest_cost_cu": float(money[rank.lowest]) if rank.lowest >= 0 else None, "tied_for_lowest": len(rank.tied_with_lowest),
            "tied_plan_ids": ";".join(plans[row] for row in rank.tied_with_lowest),
            "higher_margin_plan_id": plans[rank.higher_margin] if rank.higher_margin >= 0 else "",
            "higher_margin_cost_cu": float(money[rank.higher_margin]) if rank.higher_margin >= 0 else None,
            "margin_gained": gained, "margin_traded": traded,
            "reference_plan_id": study["reference_plan_id"], "reference_status": rank.reference_status,
            "reference_reason": "" if reference_ok or not reference_reasons else screening.REASON_TEXT[reference_reasons[0]],
            "reference_cost_cu": float(money[reference]) if reference_ok else None,
            "lowest_vs_reference_cu": float(money[rank.lowest] - money[reference]) if reference_ok and rank.lowest >= 0 else None,
            "delta_suppressed_reason": rank.delta_suppressed_reason, "queued_for_check": len(queue), "estimator": ESTIMATOR,
            "model_version_id": version, "screening_seconds": round(spent["screening"], 4),
            "seconds_to_shortlist": round(sum(spent.values()), 4), "timing_label": MEASURED})
    return {name: {column: [row[column] for row in rows] for column in contract(name).names} for name, rows in out.items()}


def profile_tables(cfg: Config, results: list) -> dict:
    """The long tables: predicted profiles with their bands, the priced ledger by interval, and the matched replays."""
    n_t = cfg.n_intervals
    prediction, intervals, replays = [], [], []
    for result in results:
        study, cases, predicted, band, books = result["study"], result["cases"], result["predicted"], result["band"], result["ledger"]
        sid, n = study["study_id"], len(cases)
        wide = lambda values: np.repeat(values[:, None, :], n_t, axis=1)      # noqa: E731
        prediction.append(profile_columns(cfg, {"study_id": [sid] * n, "plan_id": cases.plan_ids}, {
            "dp_kpa": predicted.dp_kpa, "temperature_c": predicted.temperature_c, "dp_band_kpa": wide(band["dp_kpa"]),
            "temperature_band_c": wide(band["temperature_c"])}))
        prices = np.repeat(cfg.tariffs[study["tariff_id"]][None, :], n, axis=0)
        intervals.append(interval_columns(cfg, {"study_id": [sid] * n, "plan_id": cases.plan_ids}, {
            "interval_hours": np.tile(books.hours, (n, 1)), "flow_m3h": books.flow_m3h, "delivered_m3": books.delivered_m3,
            "electricity_kwh": books.electricity_kwh, "cu_per_kwh": prices, "electricity_cu": books.electricity_kwh * prices,
            "dra_litres": books.dra_litres, "dra_cu": books.dra_litres * cfg.dra_price}))
        matched = sorted(result["evidence"].replays.items())
        if matched:
            block = profile_columns(cfg, {"study_id": [sid] * len(matched), "plan_id": [cases.plan_ids[row] for row, _ in matched]}, {
                name: np.stack([getattr(replay, name) for _, replay in matched]) for name in ("dp_kpa", "temperature_c")})
            block["source_type"] = [replay.source_type for _, replay in matched for _ in range(n_t * cfg.n_segments)]
            replays.append(block)

    def joined(blocks: list, name: str) -> dict:
        out = {}
        for column in contract(name).names:
            parts = [block[column] for block in blocks]
            out[column] = [value for part in parts for value in (part.tolist() if hasattr(part, "tolist") else part)]
        return out

    return {"case_profile_prediction": joined(prediction, "case_profile_prediction"), "case_interval_cost": joined(intervals, "case_interval_cost"),
            "replay_profile": joined(replays, "replay_profile")}


# ------------------------------------------------------------------------------------------------- agreement
def held_out_agreement(cfg: Config, book: casebook.Casebook, model: dict, store, split: str, ledger_rows: dict) -> list:
    """How the screen's verdicts on held-out families stand against their stored reference profiles: the feasibility
    classes, and which plan a shortlist would put first."""
    cases = book.cases(splits={split})
    n = len(cases)
    stored = profile_arrays(cfg, store.read("case_profile_reference"), cases.case_ids, features.QUANTITIES)
    predicted = features.to_profiles(cfg, cases, model[ESTIMATOR].predict(features.build(cfg, cases)[0]))
    reference = physics.Profiles(predicted.flow_m3h, stored["dp_kpa"], stored["temperature_c"])
    coverage = {family.family_id: screening.coverage_of(cfg, model["coverage"], family)[0] for family in cases.families}
    band = features.by_quantity(cfg, model["bands"][ESTIMATOR].halfwidth(cases.season))
    books = stored_ledger(cfg, ledger_rows, cases)
    delivered = ledger.delivery(cfg, cases, books)
    screen = screening.screen(cfg, cases, predicted, band, [coverage[name] for name in cases.family_ids], delivered)
    able = delivered["met"] & cases.available
    stands = np.array(screening.replay_standing(cfg, reference))
    inside, touching = (stands == screening.INSIDE) & able, (stands == screening.TOUCHING) & able
    outside = ~inside & ~touching
    point = (np.array(screening.replay_standing(cfg, predicted)) == screening.INSIDE) & able
    status = np.array(screen.status)
    eligible, flagged, out = status == ELIGIBLE, status == FLAGGED, status == REJECTED
    share = lambda part, whole: float(part) / float(whole) if whole else None      # noqa: E731
    room = screening.headroom(cfg, reference)
    wrongly = eligible & outside
    excess = lambda values: float(-values[wrongly].min()) if wrongly.any() and values[wrongly].min() < 0 else None      # noqa: E731
    close = flagged & point
    # Shortlist membership: for each held-out family and replicate, the plan a shortlist would put first, by the screen
    # and by the reference data. Costs are the ledger's under the season's own tariff, so they are the same for both.
    tariff_of = {entry.get("season", ""): name for name, entry in cfg.raw["tariffs"].items() if entry.get("season")}
    groups: dict = {}
    for row in range(n):
        groups.setdefault((cases.family_ids[row], int(cases.replicate[row])), []).append(row)
    with_shortlist = first_feasible = same_first = missed = 0
    for (family_id, _), rows in sorted(groups.items()):
        rows = np.array(rows)
        season = cases.season[rows[0]]
        money = np.round(accounting.cost(cfg, stored_ledger(cfg, ledger_rows, cases.subset(rows)), tariff_of[season])["total_cu"], 2)
        names = [cases.plan_ids[row] for row in rows]
        first = lambda mask: min((i for i in range(len(rows)) if mask[rows[i]]), key=lambda i: (money[i], names[i]), default=-1)      # noqa: E731
        by_screen, by_reference = first(eligible), first(inside)
        if by_screen >= 0:
            with_shortlist += 1
            first_feasible += int(inside[rows[by_screen]])
            same_first += int(by_screen == by_reference)
        elif by_reference >= 0:
            missed += 1
    rows = [
        ("families", len({name for name in cases.family_ids}), "Independent held-out scenario families of the split."),
        ("cases", n, "Held-out cases screened: every plan of every family of the split. Cases of one family are not independent."),
        ("eligible", int(eligible.sum()), "Cleared by the screen with room for the model's own error."),
        ("flagged", int(flagged.sum()), "The screen could not rule: a review is needed."),
        ("rejected", int(out.sum()), "Ruled out by the screen."),
        ("reference inside every criterion", int(inside.sum()), "Cases whose reference profile is inside every study criterion and whose ledger delivers the target."),
        ("reference touching a criterion", int(touching.sum()), "Cases whose reference profile is within the declared resolution of an edge."),
        ("eligible and reference inside", int((eligible & inside).sum()), "Cleared, and the reference data agrees."),
        ("eligible but reference outside a criterion", int(wrongly.sum()), "FALSE-FEASIBLE: cleared, and the reference data disagrees."),
        ("eligible but reference touching a criterion", int((eligible & touching).sum()), "Cleared, and the reference data is at an edge."),
        ("rejected but reference inside", int((out & inside).sum()), "FALSE-REJECT: ruled out, and the reference data disagrees."),
        ("flagged and reference inside", int((flagged & inside).sum()), "Flagged cases that reference data shows inside the criteria."),
        ("flagged and reference outside a criterion", int((flagged & outside).sum()), "Flagged cases that reference data shows outside a criterion."),
        ("false-feasible share of eligible", share(wrongly.sum(), eligible.sum()), "Empty when nothing is eligible."),
        ("share of feasible cases cleared without review", share((eligible & inside).sum(), inside.sum()),
         "Of the cases the reference data shows feasible, the share the screen cleared on its own."),
        ("share of cases needing review", share(flagged.sum(), n), "Flagged cases over all cases."),
        ("largest drop excess among false-feasible cases, kPa", excess(room["drop_headroom_kpa"]),
         "How far beyond the segment-drop allowance the reference profile of a wrongly cleared case goes. Empty when there is none."),
        ("largest temperature excess among false-feasible cases, degC", excess(room["temperature_headroom_c"]),
         "How far beyond an edge of the temperature band the reference profile of a wrongly cleared case goes. Empty when there is none."),
        ("flagged with the point prediction inside every criterion", int(close.sum()), "Cases the error band holds back although the point prediction is inside."),
        ("of those, reference outside a criterion", int((close & outside).sum()), "Held back, and rightly: the reference profile is outside a criterion."),
        ("point prediction alone would clear", int(point.sum()), "Cases a point prediction puts inside every criterion, with no error band and no coverage check."),
        ("point prediction alone false-feasible", int((point & outside).sum()),
         "Of those, the cases whose reference profile is outside a criterion: why a point prediction alone never clears a case."),
        ("comparisons", len(groups), "One for each held-out family and replicate: its plans, costed under its season's tariff."),
        ("comparisons with a shortlist", with_shortlist, "The screen clears at least one plan."),
        ("first choice feasible in the reference data", first_feasible, "Of those, the screen's lowest-cost plan is inside every criterion in the reference data."),
        ("first choice the same as from the reference data", same_first, "Of those, the screen's lowest-cost plan is the lowest-cost feasible plan of the reference data."),
        ("comparisons with no shortlist although one is feasible", missed, "The screen clears nothing, and the reference data has a feasible plan."),
    ]
    return [{"scope": split, "metric": metric, "value": value, "detail": detail} for metric, value, detail in rows]


def replay_agreement(results: list) -> list:
    count = lambda test: sum(1 for result in results for value in test(result) if value)      # noqa: E731
    status = lambda name: count(lambda r: [value == name for value in r["evidence"].replay_status])      # noqa: E731
    agrees = lambda name: count(lambda r: [value == name for value in r["evidence"].agrees])      # noqa: E731
    shortlists = [result for result in results if result["rank"].lowest >= 0]
    lowest_inside = sum(1 for result in shortlists if result["evidence"].standing[result["rank"].lowest] == screening.INSIDE)
    removed = count(lambda r: [before == ELIGIBLE and after != ELIGIBLE for before, after in zip(r["screened"], r["screen"].status)])
    rows = [
        ("replays requested", sum(len(result["requested"]) for result in results), "Cases the shortlists asked to check, within the budget for each study."),
        ("replays matched", status(evidence.MATCHED), "Arrived, matched the case and were compared."),
        ("replays missing", status(evidence.MISSING), "Requested and not supplied. The case is flagged."),
        ("replays mismatched", status(evidence.MISMATCHED), "Arrived for other assumptions, another orientation, interval, segment list or unit. Not compared; the case is flagged."),
        ("replay confirms the screen", agrees(evidence.CONFIRMS), "An eligible case inside the criteria, or a rejected case outside one."),
        ("replay contradicts the screen", agrees(evidence.CONTRADICTS), "An eligible case outside a criterion, or a rejected case inside them."),
        ("replay touches a criterion", agrees(evidence.TOUCHES), "The replay is within the declared resolution of an edge. The case is flagged."),
        ("replay resolves a flagged case: inside", agrees(evidence.RESOLVES_IN), "A flagged case that the replay shows inside every criterion. It stays flagged."),
        ("replay resolves a flagged case: outside", agrees(evidence.RESOLVES_OUT), "A flagged case that the replay shows outside a criterion. It is rejected."),
        ("cases taken off the eligible list by a replay", removed, "Cleared by the screen, then flagged or rejected by what the replay said or by its absence."),
        ("studies with a shortlist", len(shortlists), "Studies in which at least one candidate is eligible after the replays."),
        ("lowest-cost choices replayed inside the criteria", lowest_inside, "Of those studies, where the first-listed lowest-cost candidate's replay is inside every criterion."),
    ]
    return [{"scope": STUDY_REPLAYS, "metric": metric, "value": value, "detail": detail} for metric, value, detail in rows]


def supplied_model_agreement(cfg: Config, results: list, loaded: adapters.Loaded) -> list:
    """What can be said of a supplied model's predictions: only what matches a case is compared, and they clear nothing."""
    if loaded.status != adapters.LOADED:
        return []
    by_study = {result["study"]["study_id"]: result for result in results}
    comparable, mismatched, inside, drop, temperature = 0, 0, 0, [], []
    for (study_id, plan_id), replay in loaded.replays.items():
        result = by_study[study_id]
        cases = result["cases"]
        row = cases.plan_ids.index(plan_id)
        if evidence.mismatch(cfg, replay, evidence.case_key(cfg, result["family"], plan_id)):
            mismatched += 1
            continue
        comparable += 1
        one = cases.subset(np.array([row]))
        profile = physics.Profiles(result["predicted"].flow_m3h[row][None], replay.dp_kpa[None], replay.temperature_c[None])
        verdict = screening.screen(cfg, one, profile, None, [result["coverage"]], ledger.delivery(cfg, one, stored_one(result, row)))
        assert verdict.status[0] != ELIGIBLE, "a prediction without a calibrated error band must never be eligible"
        inside += int(screening.replay_standing(cfg, profile)[0] == screening.INSIDE)
        drop.append(float(np.max(np.abs(replay.dp_kpa - result["predicted"].dp_kpa[row]))))
        temperature.append(float(np.max(np.abs(replay.temperature_c - result["predicted"].temperature_c[row]))))
    rows = [("candidates supplied", len(loaded.replays), "Study candidates in the supplied file."),
            ("candidates comparable", comparable, "Matched the case's assumptions, quantities, orientation, segments, units and intervals."),
            ("candidates not comparable", mismatched, "Did not match. Not compared: for these the supplied model is unavailable."),
            ("cleared by the screen", 0, "None can be: the file carries no error band calibrated in this lab, so every candidate is flagged."),
            ("point prediction inside every criterion", inside, "For information only. A point prediction alone clears nothing."),
            ("largest drop difference from this lab's surrogate, kPa", max(drop) if drop else None, "Over comparable candidates."),
            ("largest temperature difference from this lab's surrogate, degC", max(temperature) if temperature else None, "Over comparable candidates.")]
    return [{"scope": SUPPLIED_MODEL, "metric": metric, "value": value, "detail": detail} for metric, value, detail in rows]


def stored_one(result: dict, row: int) -> ledger.Ledger:
    """The ledger of one candidate of a study, cut out of the study's ledger."""
    books = result["ledger"]
    cut = lambda values: values[row][None]      # noqa: E731
    return ledger.Ledger(books.hours, cut(books.requested_m3), cut(books.delivered_m3), cut(books.flow_m3h), cut(books.electricity_kwh),
                         cut(books.dra_litres), cut(books.assumed_lift_kpa))


# ------------------------------------------------------------------------------- price, consumption, cost plan
def effect_rows(cfg: Config, results: list) -> list:
    by_study = {result["study"]["study_id"]: result for result in results}
    rows = []
    for entry in cfg.raw["casebook"].get("effect_comparisons", []):
        four = [by_study[entry[key]] for key in ("base", "price", "consumption", "both")]
        names = [result["study"]["study_id"] for result in four]

        def row(basis: str, plan: str, costs: list, problems: list) -> dict:
            base, price_only, consumption_only, both = costs
            usable = lambda *values: all(value is not None for value in values)      # noqa: E731
            parts = accounting.price_and_consumption(base, price_only, consumption_only, both) if usable(*costs) else {}
            return {"comparison_id": f"{entry['comparison_id']}|{basis}|{plan or 'each study'}", "basis": basis, "plan_id": plan,
                    "base_study_id": names[0], "price_study_id": names[1], "consumption_study_id": names[2], "both_study_id": names[3],
                    "shown": not problems, "suppressed_reason": "; ".join(problems), "base_cu": base,
                    "price_effect_cu": price_only - base if usable(base, price_only) else None,
                    "consumption_effect_cu": consumption_only - base if usable(base, consumption_only) else None,
                    "interaction_cu": parts.get("interaction"), "total_change_cu": parts.get("total_change")}

        costs, problems = [], []
        for result in four:
            lowest = result["rank"].lowest
            costs.append(float(np.round(result["cost"]["total_cu"][lowest], 2)) if lowest >= 0 else None)
            if lowest < 0:
                problems.append(f"nothing is eligible in {result['study']['study_id']}")
        rows.append(row("lowest cost eligible in each study", "", costs, problems))
        plans = list(cfg.named_plans.values())
        for result in (four[0], four[3]):
            if result["rank"].lowest >= 0 and result["cases"].plan_ids[result["rank"].lowest] not in plans:
                plans.append(result["cases"].plan_ids[result["rank"].lowest])
        for plan in plans:
            costs, problems = [], []
            for result in four:
                index = result["cases"].plan_ids.index(plan)
                status = result["screen"].status[index]
                costs.append(float(np.round(result["cost"]["total_cu"][index], 2)) if status == ELIGIBLE else None)
                if status != ELIGIBLE:
                    problems.append(f"the plan is {status} in {result['study']['study_id']}")
            rows.append(row("same plan", plan, costs, problems))
    return rows


def cost_plan_rows(cfg: Config, results: list) -> list:
    plan = cfg.raw["cost_plan"]
    by_study = {result["study"]["study_id"]: result for result in results}
    days = int(plan["study_days_per_period"])
    rows = []
    for number, season in enumerate(plan["season_of_period"], start=1):
        result = by_study[plan["study_of_season"][season]]
        rank, cost = result["rank"], result["cost"]
        picks = {BASIS_LOWEST: rank.lowest, BASIS_MARGIN: rank.higher_margin,
                 BASIS_REFERENCE: rank.reference if rank.reference_status == ELIGIBLE else -1}
        for basis, index in picks.items():
            for line, quantity, money, unit in (("Electricity", "electricity_kwh", "electricity_cu", "kWh"), ("DRA", "dra_litres", "dra_cu", "L")):
                rows.append({"month_id": f"P{number:02d}", "season_id": season, "study_id": result["study"]["study_id"], "plan_basis": basis,
                             "plan_id": result["cases"].plan_ids[index] if index >= 0 else "", "cost_line": line,
                             "quantity": float(cost[quantity][index]) * days if index >= 0 else None, "quantity_unit": unit,
                             "modeled_cost_cu": float(np.round(cost[money][index] * days, 2)) if index >= 0 else None,
                             "delivered_m3": float(cost["delivered_m3"][index]) * days if index >= 0 else None, "study_days": days})
    return rows


# ------------------------------------------------------------------------------------------------- timing
def timing_stage_rows(results: list, steps: list, environment: str) -> list:
    """What was timed, and what was not. Only computation is timed here. Nobody's work was observed, so no stage that
    has people in it carries a time, and nothing is added up into an end-to-end duration."""
    setup = sum(step["seconds"] for step in steps if step["stage"] == SETUP)
    candidates = sum(len(result["cases"]) for result in results)
    screening_seconds = sum(result["seconds"]["screening"] for result in results)
    to_shortlist = sum(sum(result["seconds"].values()) for result in results)
    basis = f"{TIMING_BASIS} ({environment})"
    return [
        {"stage_order": 1, "stage": "Input preparation and setup",
         "start_event": "the configuration with the fixed brief is read",
         "stop_event": "the casebook, the ledger, the reference profiles and the fitted model version are stored",
         "seconds": round(setup, 4), "batch_size": None, "batch_unit": "", "seconds_per_unit": None, "basis": basis,
         "human_work_observed": "no", "status": MEASURED,
         "note": "Generating a synthetic casebook and fitting the models. Preparing real inputs is work for people; it was not observed and is not measured."},
        {"stage_order": 2, "stage": "Local screening time for each case",
         "start_event": "a study's candidates are handed to the estimator",
         "stop_event": "every candidate has a status, two headrooms and a rank",
         "seconds": round(screening_seconds, 4), "batch_size": candidates, "batch_unit": "candidate case",
         "seconds_per_unit": round(screening_seconds / candidates, 6) if candidates else None,
         "basis": basis + "; the time of the whole batch divided by its size", "human_work_observed": "no", "status": MEASURED,
         "note": "Predicting, screening and ranking. This is not the time of a reference simulation and says nothing about one."},
        {"stage_order": 3, "stage": "Elapsed time to a decision-ready shortlist: the computation",
         "start_event": "the fixed brief of a study is read",
         "stop_event": "the study has its comparable inputs, statuses, evidence and shortlist",
         "seconds": round(to_shortlist, 4), "batch_size": len(results), "batch_unit": "study",
         "seconds_per_unit": round(to_shortlist / len(results), 6) if results else None, "basis": basis, "human_work_observed": "no",
         "status": MEASURED, "note": "Comparable inputs, screening, evidence assembly and shortlist triage, as far as code does them."},
        {"stage_order": 4, "stage": "Elapsed time to a decision-ready shortlist: end to end, with the people in it",
         "start_event": "a planner fixes the brief", "stop_event": "a planner and an engineer hold a shortlist they would review",
         "seconds": None, "batch_size": None, "batch_unit": "", "seconds_per_unit": None, "basis": "nobody's work was observed",
         "human_work_observed": "no", "status": NOT_MEASURED,
         "note": "Agreeing the brief, preparing comparable inputs and triaging the shortlist are human stages. No time is assumed for them and none is added."},
        {"stage_order": 5, "stage": "Eventual case-specific engineering signoff",
         "start_event": "a case is selected for an approved solver study", "stop_event": "a qualified engineer signs the case off",
         "seconds": None, "batch_size": None, "batch_unit": "", "seconds_per_unit": None, "basis": "not performed in this lab",
         "human_work_observed": "no", "status": NOT_MEASURED,
         "note": "No solver check and no engineering review exist here. Being on a shortlist is not a signoff, and no schedule is extrapolated."},
    ]


# ---------------------------------------------------------------------------------------------- self-checks
def quality_rows(cfg: Config, book: casebook.Casebook, results: list, tables: dict, store) -> list:
    rows = []

    def check(check_id: str, area: str, passed: bool, observed, expected) -> None:
        rows.append({"check_id": check_id, "area": area, "passed": bool(passed), "observed": str(observed), "expected": str(expected)})

    families = store.read("scenario_family")
    split_of = dict(zip(families["family_id"], families["split"]))
    check("splits-one-family-one-split", "splits", len(split_of) == len(families["family_id"]), f"{len(split_of)} families, each in one split",
          "no family in two splits")
    cases = store.read("scenario_case")
    wrong = sum(1 for family, split in zip(cases["family_id"], cases["split"]) if split_of[family] != split)
    check("splits-cases-follow-families", "splits", wrong == 0, f"{wrong} cases outside their family's split", "0")
    challenge = {tuple(cell) for cell in cfg.raw["casebook"]["challenge_cells"]}
    leaked = sum(1 for family in book.families if family.split in ("train", "tune", "calibrate", "test") and (family.season, family.load_band) in challenge)
    check("splits-challenge-cell-unseen", "splits", leaked == 0, f"{leaked} families of a challenge cell in another split", "0")
    studies_used = sum(1 for family in book.families if family.purpose == "study" and family.split != "study")
    check("splits-studies-not-used", "splits", studies_used == 0, f"{studies_used} study families in a model split", "0")

    interval, totals = tables["case_interval_cost"], tables["case_cost"]
    sums: dict = {}
    for sid, plan, hours, electricity, dra, kwh, price, volume in zip(interval["study_id"], interval["plan_id"], interval["interval_hours"],
                                                                      interval["electricity_cu"], interval["dra_cu"], interval["electricity_kwh"],
                                                                      interval["cu_per_kwh"], interval["delivered_m3"]):
        entry = sums.setdefault((sid, plan), [0.0, 0.0, 0.0, 0.0, 0.0])
        entry[0] += electricity
        entry[1] += dra
        entry[2] = max(entry[2], abs(electricity - kwh * price))
        entry[3] += hours
        entry[4] += volume
    worst_interval = max(entry[2] for entry in sums.values())
    check("accounting-interval-is-kwh-times-price", "accounting", worst_interval < 1e-9, f"largest difference {worst_interval:.2e} CU", "< 1e-9 CU")
    worst_hours = max(abs(entry[3] - cfg.window_hours) for entry in sums.values())
    check("ledger-interval-durations-add-up-to-the-window", "ledger", worst_hours < 1e-9, f"largest difference {worst_hours:.2e} h",
          f"every case covers {cfg.window_hours:g} h")
    worst_electricity = worst_dra = worst_total = worst_unit = worst_volume = 0.0
    unit_without_delivery = 0
    for sid, plan, electricity, dra, total, delivered, per, met in zip(totals["study_id"], totals["plan_id"], totals["electricity_cu"],
                                                                      totals["dra_cu"], totals["total_variable_cost_cu"], totals["delivered_m3"],
                                                                      totals["cu_per_m3"], totals["delivery_met"]):
        worst_total = max(worst_total, abs(total - electricity - dra))
        if per is not None:
            worst_unit = max(worst_unit, abs(per * delivered - total))
            unit_without_delivery += int(not met)
        worst_electricity = max(worst_electricity, abs(sums[(sid, plan)][0] - electricity))
        worst_dra = max(worst_dra, abs(sums[(sid, plan)][1] - dra))
        worst_volume = max(worst_volume, abs(sums[(sid, plan)][4] - delivered))
    check("ledger-interval-deliveries-add-up-to-the-total", "ledger", worst_volume < 1e-6, f"largest difference {worst_volume:.2e} m3", "< 1e-6 m3")
    check("accounting-intervals-add-up-to-electricity", "accounting", worst_electricity < 1e-6, f"largest difference {worst_electricity:.2e} CU", "< 1e-6 CU")
    check("accounting-intervals-add-up-to-dra", "accounting", worst_dra < 1e-6, f"largest difference {worst_dra:.2e} CU", "< 1e-6 CU")
    check("accounting-total-is-electricity-plus-dra", "accounting", worst_total < 1e-6, f"largest difference {worst_total:.2e} CU", "< 1e-6 CU")
    check("accounting-unit-cost-times-volume-is-total", "accounting", worst_unit < 1e-6, f"largest difference {worst_unit:.2e} CU", "< 1e-6 CU")
    check("accounting-no-unit-cost-for-a-partial-delivery", "accounting", unit_without_delivery == 0,
          f"{unit_without_delivery} cases with a cost per m3 although the delivery promise is not met", "0")
    once = len(totals["study_id"]) == len(set(zip(totals["study_id"], totals["plan_id"])))
    check("accounting-one-cost-for-each-case", "accounting", once, f"{len(totals['study_id'])} cost rows for {len(set(zip(totals['study_id'], totals['plan_id'])))} cases",
          "one row for each study and plan, whatever screened it")
    by_study = {result["study"]["study_id"]: result for result in results}
    moved = []
    for entry in cfg.raw["casebook"].get("effect_comparisons", []):
        base, price = by_study[entry["base"]], by_study[entry["price"]]
        same = (np.array_equal(base["predicted"].dp_kpa, price["predicted"].dp_kpa) and np.array_equal(base["predicted"].temperature_c, price["predicted"].temperature_c)
                and np.array_equal(base["ledger"].electricity_kwh, price["ledger"].electricity_kwh)
                and np.array_equal(base["ledger"].dra_litres, price["ledger"].dra_litres)
                and np.array_equal(base["ledger"].delivered_m3, price["ledger"].delivered_m3))
        if not same:
            moved.append(f"{entry['base']} and {entry['price']}")
    check("tariff-only-change-leaves-physical-quantities-unchanged", "accounting", not moved, "; ".join(moved) or "drops, temperatures, kWh, litres and m3 identical",
          "a change of tariff alone changes prices and nothing else")
    line = store.read("ref_line")
    declared = line["pressure_drop_unit"][0].startswith("kPa") and "differential" in line["pressure_drop_unit"][0] \
        and "upstream minus downstream" in line["pressure_drop_orientation"][0] and line["temperature_unit"][0] == "degC"
    check("units-and-orientation-declared", "units", declared,
          f"{line['pressure_drop_unit'][0]}, {line['pressure_drop_orientation'][0]}; {line['temperature_unit'][0]}",
          "kPa (differential), upstream minus downstream on a directed segment; degC")

    ranking_table = tables["study_ranking"]
    ranked_not_eligible = sum(1 for status, rank in zip(ranking_table["status"], ranking_table["rank"]) if rank and status != ELIGIBLE)
    check("ranking-only-eligible-ranked", "ranking", ranked_not_eligible == 0, f"{ranked_not_eligible} ranked candidates that are not eligible", "0")
    winners = (ranking.ROLE_LOWEST, ranking.ROLE_TIED, ranking.ROLE_MARGIN)
    silent = sum(1 for status, role in zip(ranking_table["status"], ranking_table["shortlist_role"])
                 if status != ELIGIBLE and any(role.startswith(name) for name in winners))
    check("ranking-no-flagged-or-rejected-case-wins", "ranking", silent == 0, f"{silent} flagged or rejected candidates with a winning role", "0")
    summary = tables["study_summary"]
    wrong = sum(1 for outcome, eligible in zip(summary["outcome"], summary["eligible"]) if (outcome == ranking.SHORTLIST) != (eligible > 0))
    check("ranking-shortlist-only-with-eligible", "ranking", wrong == 0, f"{wrong} studies whose outcome does not follow the eligible count", "0")
    leaked = 0
    suppressed = {sid for sid, reason in zip(summary["study_id"], summary["delta_suppressed_reason"]) if reason}
    for sid, delta in zip(ranking_table["study_id"], ranking_table["delta_vs_reference_cu"]):
        leaked += int(sid in suppressed and delta is not None)
    check("ranking-no-difference-against-ineligible-reference", "ranking", leaked == 0, f"{leaked} differences shown where they are suppressed", "0")

    ev = tables["case_evidence"]
    status_of = dict(zip(tables["case_screening"]["study_case_id"], tables["case_screening"]["status"]))
    beyond = sum(1 for level in ev["evidence_level"] if level not in (evidence.SCREENED, evidence.REFERENCE_CHECKED))
    check("evidence-nothing-beyond-reference-checked", "evidence", beyond == 0, f"{beyond} candidates above reference-checked", "0")
    performed = sum(1 for a, b in zip(ev["solver_check"], ev["engineer_review"]) if a != evidence.NOT_PERFORMED or b != evidence.NOT_PERFORMED)
    check("evidence-solver-and-engineer-not-performed", "evidence", performed == 0, f"{performed} candidates marked otherwise", "0")
    unmatched = sum(1 for level, status in zip(ev["evidence_level"], ev["replay_status"]) if (level == evidence.REFERENCE_CHECKED) != (status == evidence.MATCHED))
    check("evidence-reference-checked-needs-a-matched-replay", "evidence", unmatched == 0, f"{unmatched} candidates whose level and replay disagree", "0")
    cleared = sum(1 for key, status in zip(ev["study_case_id"], ev["replay_status"])
                  if status in (evidence.MISSING, evidence.MISMATCHED) and status_of[key] == ELIGIBLE)
    check("evidence-a-missing-or-mismatched-replay-flags-the-case", "evidence", cleared == 0,
          f"{cleared} eligible candidates whose expected replay is missing or mismatched", "0")
    kept = sum(1 for key, stands in zip(ev["study_case_id"], ev["replay_standing"])
               if (stands == screening.BEYOND and status_of[key] != REJECTED) or (stands == screening.TOUCHING and status_of[key] == ELIGIBLE))
    check("evidence-a-replay-outside-fails-and-touching-flags", "evidence", kept == 0, f"{kept} candidates whose status ignores their replay", "0")
    upgraded = sum(1 for before, after in zip(tables["case_screening"]["screened_status"], tables["case_screening"]["status"])
                   if screening.STATUSES.index(after) < screening.STATUSES.index(before))
    check("evidence-no-status-is-upgraded", "evidence", upgraded == 0, f"{upgraded} candidates whose status got better after the screen", "0")
    configured = cfg.raw["casebook"].get("replay_anomalies", [])
    queued = {(result["study"]["study_id"], result["cases"].plan_ids[row]) for result in results for row in result["requested"]}
    unused = [f"{a['study_id']} {'_'.join(a['plan'])}" for a in configured if (a["study_id"], "_".join(a["plan"])) not in queued]
    check("evidence-demonstration-replays-are-queued", "evidence", not unused, "; ".join(unused) or "every configured demonstration is in a check queue",
          "the replay demonstrations of the configuration apply to queued candidates")
    return rows


# --------------------------------------------------------------------------------------------------- the job
def _need(done, step: str) -> None:
    if done is None:
        raise RuntimeError(f"Run the step {step}() first: the steps of a job build on each other, in their order.")


class Screening:
    """Job 3 in four steps, so that a notebook can run them one at a time and show what each did. run() calls them in
    their order. The steps and their order are the job, whoever calls them: nothing is computed differently."""

    STEPS = ("read", "screen", "evidence", "write")

    def __init__(self, cfg: Config, store):
        self.cfg, self.store, self.timer = cfg, store, Timer()
        self.book = self.model = self.supplied = self.other_model = self.anomalies = self.ledger_rows = None
        self.version = self.baseline_version = None
        self.results = self.candidates = self.requested = None
        self.tables = self.agreement = self.run_id = None
        self.written = self.quality = self.summary = None

    def read(self) -> "Screening":
        """Step 1: the pinned model version, the stored ledger and the two file contracts. Nothing is fitted here."""
        self.timer.resume()
        cfg, store = self.cfg, self.store
        book = casebook.build(cfg)
        model = job_train.load(store)
        if model["casebook_version"] != cfg.casebook_version or model["feature_schema"] != features.schema_hash(cfg):
            raise ValueError("The stored model was fitted on another casebook or feature schema. Run the train job again with this configuration.")
        self.version, self.baseline_version = model["versions"][models.SURROGATE], model["versions"][models.BASELINE]
        known = {study["study_id"] for study in book.studies}
        self.supplied = adapters.read(cfg, adapters.REFERENCE_EXPORT, cfg.raw["adapters"].get(adapters.CONFIG_KEY[adapters.REFERENCE_EXPORT]), known)
        self.other_model = adapters.read(cfg, adapters.MODEL_PREDICTIONS, cfg.raw["adapters"].get(adapters.CONFIG_KEY[adapters.MODEL_PREDICTIONS]), known)
        anomalies: dict = {}
        for entry in cfg.raw["casebook"].get("replay_anomalies", []):
            anomalies.setdefault(entry["study_id"], {})["_".join(entry["plan"])] = (entry["anomaly"], entry["note"])
        ledger_rows = store.read("case_interval_ledger")
        self.book, self.model, self.anomalies, self.ledger_rows = book, model, anomalies, ledger_rows
        self.timer.step("screen: read the stored model, the ledger and the file contracts", len(ledger_rows["case_id"]), SCREENING)
        return self

    def screen(self) -> "Screening":
        """Step 2: every candidate of every study is priced, predicted, screened on its error band and ranked; the cases a
        shortlist asks to re-check are replayed, and the study is ranked again."""
        _need(self.model, "read")
        self.timer.resume()
        cfg = self.cfg
        self.results = [screen_study(cfg, self.book, self.model, study, self.ledger_rows, self.supplied.replays, self.anomalies.get(study["study_id"], {}))
                        for study in self.book.studies]
        self.candidates = sum(len(result["cases"]) for result in self.results)
        self.requested = sum(len(result["requested"]) for result in self.results)
        self.timer.step("screen: price, predict, screen and rank every candidate; replay the queued cases; rank again", self.candidates, TRIAGE)
        return self

    def evidence(self) -> "Screening":
        """Step 3: agreement with held-out reference data, the price and consumption effects, the cost plan and the scoring run."""
        _need(self.results, "screen")
        self.timer.resume()
        cfg, book, model, store, results, ledger_rows, version = self.cfg, self.book, self.model, self.store, self.results, self.ledger_rows, self.version
        tables = {**study_tables(cfg, results, version), **profile_tables(cfg, results)}
        agreement = held_out_agreement(cfg, book, model, store, "test", ledger_rows) + held_out_agreement(cfg, book, model, store, CHALLENGE, ledger_rows)
        agreement += replay_agreement(results) + supplied_model_agreement(cfg, results, self.other_model)
        columns = _columns
        tables["agreement_metric"] = columns(agreement, "agreement_metric")
        tables["price_consumption_effect"] = columns(effect_rows(cfg, results), "price_consumption_effect")
        tables["cost_plan_month"] = columns(cost_plan_rows(cfg, results), "cost_plan_month")
        run_id = "run-" + digest([version, cfg.assumptions_version, cfg.casebook_version, CODE_VERSION])
        tables["scoring_run"] = {"run_id": [run_id], "estimator": [ESTIMATOR], "model_version_id": [version], "baseline_version_id": [self.baseline_version],
                                 "casebook_version": [cfg.casebook_version], "assumptions_version": [cfg.assumptions_version],
                                 "feature_schema": [model["feature_schema"]], "code_version": [CODE_VERSION], "seed": [cfg.seed],
                                 "studies": [len(results)], "candidates": [self.candidates], "replays_requested": [self.requested]}
        self.tables, self.agreement, self.run_id = tables, agreement, run_id
        self.timer.step("screen: agreement with held-out reference data, price and consumption, cost plan", len(agreement), EVIDENCE)
        return self

    def write(self) -> "Screening":
        """Step 4: the tables are written and the run checks its own outputs; the timing stages of the three jobs follow."""
        _need(self.tables, "evidence")
        self.timer.resume()
        cfg, store, results, tables, columns = self.cfg, self.store, self.results, self.tables, _columns
        written = sum(store.write(name, tables[name]) for name in tables)
        quality = quality_rows(cfg, self.book, results, tables, store)
        written += store.write("quality_check", columns(quality, "quality_check"))
        self.timer.step("screen: write the tables and check them", written, CHECKS)
        steps = []
        for earlier in ("timings/casebook.json", "timings/train.json"):
            try:
                steps += json.loads(store.get_text(earlier))
            except ValueError:
                pass
        steps += self.timer.steps
        store.write("run_timing", {"step": [step["step"] for step in steps], "stage": [step["stage"] for step in steps],
                                   "seconds": [step["seconds"] for step in steps], "rows": [step["rows"] for step in steps],
                                   "environment": [store.environment] * len(steps), "timing_label": [MEASURED] * len(steps)})
        store.write("timing_stage", columns(timing_stage_rows(results, steps, store.environment), "timing_stage"))
        failed = [row["check_id"] for row in quality if not row["passed"]]
        self.written, self.quality = written, quality
        self.summary = {"run_id": self.run_id, "model_version_id": self.version, "studies": len(results), "candidates": self.candidates, "rows_written": written,
                        "failed_checks": failed, "adapters": {self.supplied.adapter: self.supplied.status, self.other_model.adapter: self.other_model.status},
                        "outcomes": {result["study"]["study_id"]: result["rank"].outcome for result in results}}
        return self

    def run(self) -> dict:
        for step in self.STEPS:
            getattr(self, step)()
        return self.summary

    # ---------------------------------------------------------------------- what a notebook shows after a step
    def model_view(self) -> list:
        _need(self.model, "read")
        return [{"what": "pinned surrogate version", "value": self.version}, {"what": "baseline version", "value": self.baseline_version},
                {"what": "casebook version", "value": self.model["casebook_version"]}, {"what": "feature schema", "value": self.model["feature_schema"]},
                {"what": f"file contract {self.supplied.adapter}", "value": self.supplied.status},
                {"what": f"file contract {self.other_model.adapter}", "value": self.other_model.status}]

    def study_view(self) -> list:
        """Each study after the screen: how many candidates are eligible, flagged or rejected, and how many it asks to re-check."""
        _need(self.results, "screen")
        rows = []
        for result in self.results:
            status = list(result["screen"].status)
            rows.append({"study_id": result["study"]["study_id"], "coverage": result["coverage"], "candidates": len(status),
                         "eligible": status.count(ELIGIBLE), "flagged": status.count(FLAGGED), "rejected": status.count(REJECTED),
                         "re_checks_asked": len(result["requested"]), "outcome": result["rank"].outcome})
        return rows

    def agreement_view(self, scope: str = "test") -> list:
        _need(self.agreement, "evidence")
        return [{"metric": row["metric"], "value": row["value"], "detail": row["detail"]} for row in self.agreement if row["scope"] == scope]

    def check_view(self) -> list:
        _need(self.quality, "write")
        return [{"check_id": row["check_id"], "area": row["area"], "passed": row["passed"]} for row in self.quality]


def _columns(rows: list, name: str) -> dict:
    return {column: [row[column] for row in rows] for column in contract(name).names}


def run(cfg: Config, store) -> dict:
    return Screening(cfg, store).run()
