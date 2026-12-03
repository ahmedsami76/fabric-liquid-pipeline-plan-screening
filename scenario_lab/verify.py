"""Verification: a short list of measures taken from the tables, and their comparison with what is expected.

The measures are what a reader would check by hand: how many rows each reproducible table has, what each study
concluded, how large the held-out error is. `fabric/expected-measures.json` holds the measures of a local run of the
shipped configuration; a run anywhere else (another laptop, a Fabric notebook) is compared with it. Counts and
names must be equal. Numbers must agree to a relative tolerance, because two builds of numpy do not add in the same
order.
"""
from __future__ import annotations

from .contracts import MEASURED, TABLES

SCHEMA = "scenario-lab-measures/2"
THERMAL_TABLES = ("thermal_family", "thermal_observation", "thermal_adjustment", "thermal_comparison")
RELATIVE_TOLERANCE = 1e-6


def measures(store) -> dict:
    out: dict = {"schema": SCHEMA, "rows": {}, "studies": {}, "line": {}, "model": {}, "versions": {}, "checks": {}}
    for name, entry in sorted(TABLES.items()):
        if entry.job != "thermal" and store.has(name):
            out["rows"][name] = len(store.read(name)[entry.names[0]])
    summary = store.read("study_summary")
    ranking = store.read("study_ranking")
    screening = store.read("case_screening")
    evidence = store.read("case_evidence")
    for number, study in enumerate(summary["study_id"]):
        out["studies"][study] = {key: summary[key][number] for key in (
            "outcome", "outcome_detail", "coverage", "eligible", "flagged", "rejected", "lowest_cost_plan_id", "lowest_cost_cu", "tied_plan_ids",
            "higher_margin_plan_id", "higher_margin_cost_cu", "margin_gained", "margin_traded", "reference_plan_id", "reference_status",
            "lowest_vs_reference_cu", "queued_for_check")}
        rows = [row for row in range(len(ranking["study_id"])) if ranking["study_id"][row] == study]
        listed = sorted((ranking["list_order"][row], ranking["plan_id"][row]) for row in rows if ranking["in_shortlist"][row] and ranking["list_order"][row])
        out["studies"][study]["shortlist"] = ";".join(plan for _, plan in listed)
        out["studies"][study]["cost_total_of_all_candidates_cu"] = float(sum(ranking["total_variable_cost_cu"][row] for row in rows))
        # Where the reference plan has its least drop headroom, and which replays came back outside a criterion: what
        # a reader finds by following a candidate to its screening result and to its evidence.
        reference = summary["reference_plan_id"][number]
        for row in range(len(screening["study_id"])):
            if screening["study_id"][row] == study and screening["plan_id"][row] == reference:
                out["studies"][study]["reference_drop_segment_id"] = screening["drop_segment_id"][row]
                out["studies"][study]["reference_drop_headroom_kpa"] = screening["drop_headroom_kpa"][row]
        out["studies"][study]["replays_outside"] = ";".join(sorted(
            evidence["plan_id"][row] for row in range(len(evidence["study_id"]))
            if evidence["study_id"][row] == study and evidence["replay_standing"][row] == "outside"))
    out["line"] = _line(store)
    metric = store.read("model_metric")
    for number in range(len(metric["split"])):
        if metric["slice_type"][number] == "overall":
            key = f"{metric['estimator'][number]}|{metric['split'][number]}|{metric['quantity'][number]}"
            out["model"][key] = {name: metric[name][number] for name in ("mae", "rmse", "p95_abs_error", "max_abs_error", "bias",
                                                                        "band_coverage_observed", "families", "cases", "profile_rows")}
    agreement = store.read("agreement_metric")
    out["agreement"] = {f"{scope}|{name}": value for scope, name, value in zip(agreement["scope"], agreement["metric"], agreement["value"])}
    run = store.read("scoring_run")
    out["versions"] = {key: run[key][0] for key in ("casebook_version", "assumptions_version", "model_version_id", "baseline_version_id", "code_version")}
    quality = store.read("quality_check")
    out["checks"] = dict(zip(quality["check_id"], quality["passed"]))
    return out


def _line(store) -> dict:
    """Two facts about the fictional line that are found by following relationships between reference tables."""
    stations, segments = store.read("ref_station"), store.read("ref_segment")
    first = min(zip(stations["station_ordinal"], stations["station_id"]))[1]
    last = max(zip(segments["segment_ordinal"], segments["segment_id"]))[1]
    bridge = store.read("ref_pump_mix_station")
    most = max(units for units, station in zip(bridge["units_running"], bridge["station_id"]) if station == first)
    mixes = sorted(mix for mix, station, units in zip(bridge["pump_mix_id"], bridge["station_id"], bridge["units_running"])
                   if station == first and units == most)
    criteria = store.read("ref_study_criterion")
    on_last = {f"{quantity}|{edge}": value for segment, quantity, edge, value
               in zip(criteria["segment_id"], criteria["quantity"], criteria["edge"], criteria["value"]) if segment == last}
    return {"first_station_id": first, "most_units_running_at_first_station": most, "pump_mixes_with_most_units_at_first_station": ";".join(mixes),
            "last_segment_id": last, "criteria_on_last_segment": on_last}


def thermal_measures(store) -> dict:
    """The measures of the optional thermal illustration, when it was run."""
    adjustment, comparison = store.read("thermal_adjustment"), store.read("thermal_comparison")
    out = {"schema": SCHEMA, "rows": {name: len(store.read(name)[TABLES[name].names[0]]) for name in THERMAL_TABLES},
           "fitted_value": adjustment["fitted_value"][0], "label": adjustment["label"][0], "families": {}}
    for number, name in enumerate(comparison["observation_family_id"]):
        out["families"][name] = {key: comparison[key][number] for key in ("role", "bias_before_c", "rmse_before_c", "bias_after_c", "rmse_after_c")}
    return out


def _walk(expected, observed, path: str, differences: list) -> None:
    if isinstance(expected, dict):
        if not isinstance(observed, dict):
            differences.append(f"{path}: expected a group of values, found {observed!r}")
            return
        for key in sorted(set(expected) | set(observed)):
            if key not in observed:
                differences.append(f"{path}/{key}: missing")
            elif key not in expected:
                differences.append(f"{path}/{key}: not expected")
            else:
                _walk(expected[key], observed[key], f"{path}/{key}", differences)
    elif isinstance(expected, float) and not isinstance(expected, bool) and isinstance(observed, (int, float)) and not isinstance(observed, bool):
        if abs(expected - observed) > RELATIVE_TOLERANCE * max(1.0, abs(expected)):
            differences.append(f"{path}: expected {expected!r}, found {observed!r}")
    elif expected != observed:
        differences.append(f"{path}: expected {expected!r}, found {observed!r}")


def compare(expected: dict, observed: dict) -> list:
    """The differences between two sets of measures, as sentences. An empty list means they agree."""
    differences: list = []
    _walk(expected, observed, "", differences)
    return differences


def failed_checks(observed: dict) -> list:
    return sorted(name for name, passed in observed.get("checks", {}).items() if not passed)


def reproducible_tables() -> list:
    return sorted(name for name, entry in TABLES.items() if entry.nature != MEASURED and entry.job != "thermal")
