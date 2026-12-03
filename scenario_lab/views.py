"""The three local views and the review packets: one view for the planner and the finance partner, one for the
engineer who checks the evidence, one that draws the line with a plan under two studies (lineview.py), and for
each study a packet that can be handed on.

Each view is one self-contained HTML file: no network, no external script, font or style, so it opens from a
folder on a laptop with no connection. Every chart and every drawing has the same numbers in a table beside it,
every status is written in words as well as marked, and the pages follow the reader's light or dark setting.

The views and the packets are drawn from the tables of a finished run and from nothing else: a number on a page is a
number in a table. They are a local stand-in for the Power BI report of the Fabric package, not a copy of it.
"""
from __future__ import annotations

import csv
import html
import json
from pathlib import Path

from . import __version__, accounting, evidence, lineview
from .config import QUANTITIES, Config
from .contracts import THERMAL, of_job

ASSETS = Path(__file__).resolve().parent / "assets"
PAGES = {"planner": "Planner view", "engineering": "Engineering evidence view", "line": "Line view"}
FINANCE_LINE = "This is modeled energy and chemical spend, not booked savings."
ENGINEERING_LINE = "A band reaching a study edge is a reason for review, not a clearance to operate."
INTERNAL = ("Internal working material. Keep the build and its outputs internal: being able to rehearse it locally is not an authorization to publish "
            "or share it, to connect it to a tenant or to operate equipment.")
DATA_NOTE = "synthetic casebook; illustrative study criteria; modeled costs, not savings; no status authorizes an operation"


def _records(columns: dict) -> list:
    names = list(columns)
    return [dict(zip(names, values)) for values in zip(*(columns[name] for name in names))]


def payload(cfg: Config, store) -> dict:
    """Everything the planner page, the engineering page and the packets show, read from the store."""
    read = lambda name: _records(store.read(name))      # noqa: E731
    plans = {row["plan_id"]: row for row in read("plan_candidate")}
    tariffs = {row["tariff_id"]: row for row in read("ref_tariff")}
    summary = {row["study_id"]: row for row in read("study_summary")}
    families = {row["family_id"]: row for row in read("scenario_family")}
    studies = []
    for row in read("study"):
        family = families[row["family_id"]]
        studies.append({**row, **summary[row["study_id"]], "tariff_label": tariffs[row["tariff_id"]]["tariff_label"],
                        **{name: family[name] for name in ("ground_temp_c", "inlet_temp_c", "viscosity_cst_15c", "density_kg_m3", "outage_station_id", "outage_units")}})
    screening = {(row["study_id"], row["plan_id"]): row for row in read("case_screening")}
    ranking = {(row["study_id"], row["plan_id"]): row for row in read("study_ranking")}
    proof = {(row["study_id"], row["plan_id"]): row for row in read("case_evidence")}
    cost = {(row["study_id"], row["plan_id"]): row for row in read("case_cost")}
    candidates: dict = {}
    rejected: dict = {}
    excluded: dict = {}
    queued = set()
    for key, screen in screening.items():
        study_id, plan_id = key
        rank = ranking[key]
        if rank["check_order"]:
            queued.add(key)
        if screen["status"] != "eligible":
            excluded.setdefault(study_id, []).append({
                "plan_id": plan_id, "plan_label": plans[plan_id]["plan_label"], "status": screen["status"], "status_kind": screen["status_kind"],
                "reason_code": screen["reason_code"], "reason_text": screen["reason_text"], "total_variable_cost_cu": rank["total_variable_cost_cu"],
                "delivery_met": cost[key]["delivery_met"], "drop_headroom_kpa": screen["drop_headroom_kpa"],
                "temperature_headroom_c": screen["temperature_headroom_c"], "check_order": rank["check_order"]})
        if screen["status"] == "rejected" and not rank["in_shortlist"] and not rank["check_order"]:
            reasons = rejected.setdefault(study_id, {})
            reasons[screen["reason_text"]] = reasons.get(screen["reason_text"], 0) + 1
            continue
        candidates.setdefault(study_id, []).append({
            **{name: screen[name] for name in ("plan_id", "status", "status_kind", "screened_status", "reason_text", "coverage", "temperature_headroom_c",
                                                "temperature_edge", "temperature_segment_id", "temperature_interval", "temperature_standing",
                                                "drop_headroom_kpa", "drop_segment_id", "drop_interval", "drop_standing", "delivered_m3", "target_m3",
                                                "shortfall_m3")},
            **{name: rank[name] for name in ("rank", "tie_group", "list_order", "shortlist_role", "total_variable_cost_cu", "cu_per_m3",
                                              "delta_vs_reference_cu", "margin_gained", "margin_traded", "in_shortlist", "check_order", "check_reason")},
            **{name: proof[key][name] for name in ("evidence_level", "screened_by", "replay_status", "replay_source_type", "replay_standing", "replay_agrees",
                                                    "max_abs_dp_diff_kpa", "max_abs_temperature_diff_c", "replay_share_within_band",
                                                    "replay_drop_headroom_kpa", "replay_temperature_headroom_c", "note")},
            **{name: cost[key][name] for name in ("electricity_kwh", "electricity_cu", "dra_litres", "dra_cu", "delivery_met", "window_hours",
                                                   "hours_to_target", "throughput_m3h")},
            "plan_label": plans[plan_id]["plan_label"], "plan_role": plans[plan_id]["plan_role"]})
    for rows in candidates.values():
        rows.sort(key=lambda row: (row["list_order"] is None, row["list_order"] or 0, row["total_variable_cost_cu"], row["plan_id"]))
    for rows in excluded.values():
        rows.sort(key=lambda row: (row["status"], row["reason_code"], row["total_variable_cost_cu"], row["plan_id"]))
    segment_rows = sorted(read("ref_segment"), key=lambda row: row["segment_ordinal"])
    segments = [row["segment_id"] for row in segment_rows]
    place = {name: number for number, name in enumerate(segments)}
    n_t, n_s = cfg.n_intervals, len(segments)
    profiles: dict = {}

    def grid() -> list:
        return [[None] * n_s for _ in range(n_t)]

    for row in read("case_profile_prediction"):
        key = (row["study_id"], row["plan_id"])
        if key not in queued:
            continue
        entry = profiles.setdefault("|".join(key), {"predicted": {q: grid() for q in QUANTITIES}, "band": {q: [None] * n_s for q in QUANTITIES}, "replay": None})
        t, s = row["interval_index"], place[row["segment_id"]]
        for quantity, width in (("dp_kpa", "dp_band_kpa"), ("temperature_c", "temperature_band_c")):
            entry["predicted"][quantity][t][s] = None if row[quantity] is None else round(row[quantity], 2)
            entry["band"][quantity][s] = None if row[width] is None else round(row[width], 2)
    for row in read("replay_profile"):
        entry = profiles["|".join((row["study_id"], row["plan_id"]))]
        if entry["replay"] is None:
            entry["replay"] = {q: grid() for q in QUANTITIES}
            entry["replay_source"] = row["source_type"]
        for quantity in QUANTITIES:
            entry["replay"][quantity][row["interval_index"]][place[row["segment_id"]]] = None if row[quantity] is None else round(row[quantity], 2)
    criteria = {"temperature_lower": [None] * n_s, "temperature_upper": [None] * n_s, "drop_allowance": [None] * n_s}
    for row in read("ref_study_criterion"):
        name = "drop_allowance" if row["quantity"] == "dp_kpa" else f"temperature_{row['edge']}"
        criteria[name][place[row["segment_id"]]] = row["value"]
    line, run = read("ref_line")[0], read("scoring_run")[0]
    by_study = {row["study_id"]: row for row in studies}
    comparison = cfg.raw["casebook"]["effect_comparisons"][0]
    base, both = by_study[comparison["base"]], by_study[comparison["both"]]
    reference = screening[(both["study_id"], both["reference_plan_id"])]
    if both["reference_status"] == "eligible":
        answer = (f"In this casebook: yes. Under the winter study's conditions the summer reference plan stays eligible, at "
                  f"{both['reference_cost_cu']:,.0f} CU for the study day.")
    else:
        answer = (f"In this casebook: no. Holding the delivery promise fixed, the summer reference plan is {both['reference_status']} under the "
                  f"winter study's conditions: {reference['reason_text']}. Its smallest allowance minus drop is "
                  f"{reference['drop_headroom_kpa']:,.0f} kPa, on {reference['drop_segment_id']}; its least temperature headroom is "
                  f"{reference['temperature_headroom_c']:.1f} degC, to the {reference['temperature_edge']} edge.")
    ladder = {"screened": sum(1 for row in proof.values() if row["evidence_level"] == evidence.SCREENED),
              "reference_checked": sum(1 for row in proof.values() if row["evidence_level"] == evidence.REFERENCE_CHECKED),
              "replay_sources": sorted({row["replay_source_type"] for row in proof.values() if row["replay_status"] == "matched"})}
    thermal = None
    if all(store.has(entry.name) for entry in of_job(THERMAL)):
        observed = read("thermal_observation")
        series: dict = {}
        for row in observed:
            entry = series.setdefault(row["observation_family_id"], {name: grid() for name in ("observed", "before", "after")})
            t, s = row["interval_index"], place[row["segment_id"]]
            entry["observed"][t][s], entry["before"][t][s], entry["after"][t][s] = row["observed_temperature_c"], row["modeled_before_c"], row["modeled_after_c"]
        thermal = {"families": read("thermal_family"), "adjustment": read("thermal_adjustment")[0], "comparison": read("thermal_comparison"),
                   "series": series, "label": cfg.raw["thermal_illustration"]["label"], "note": cfg.raw["thermal_illustration"]["note"]}
    data = {
        "meta": {"line_name": line["line_name"], "notice": line["notice"], "internal": INTERNAL, "pressure_drop_unit": line["pressure_drop_unit"],
                 "pressure_drop_orientation": line["pressure_drop_orientation"], "currency": line["currency_unit"],
                 "casebook_version": run["casebook_version"], "model_version_id": run["model_version_id"], "estimator": run["estimator"],
                 "assumptions_version": run["assumptions_version"], "run_id": run["run_id"], "code_version": run["code_version"],
                 "lab_version": __version__, "seed": cfg.seed, "environment": store.environment, "interval_minutes": cfg.interval_minutes,
                 "window_hours": cfg.window_hours, "delivery_tolerance": cfg.raw["screening"]["delivery_tolerance_fraction"],
                 "tie_tolerance": cfg.raw["screening"]["tie_tolerance_fraction"], "band_quantile": cfg.raw["screening"]["band_quantile"],
                 "margin_gain": cfg.raw["screening"]["higher_margin_min_gain"], "replay_touch": cfg.raw["screening"]["replay_touch"],
                 "comparison": comparison, "answer": answer, "base_study": base["study_id"], "winter_study": both["study_id"],
                 "finance_line": FINANCE_LINE, "engineering_line": ENGINEERING_LINE},
        "studies": studies, "candidates": candidates, "rejected": rejected, "excluded": excluded, "profiles": profiles, "criteria": criteria,
        "segments": segments, "segment_names": {row["segment_id"]: row["segment_name"] for row in segment_rows},
        "segment_ends": {row["segment_id"]: [row["from_station_id"], row["to_station_id"]] for row in segment_rows},
        "intervals": [row["interval_label"] for row in read("ref_tariff_interval") if row["tariff_id"] == base["tariff_id"]],
        "effects": read("price_consumption_effect"), "metrics": read("model_metric"), "bands": read("band_calibration"),
        "coverage": read("coverage_envelope"), "agreement": read("agreement_metric"), "splits": read("split_manifest"),
        "quality": read("quality_check"), "timing": read("run_timing"), "timing_stages": read("timing_stage"), "models": read("model_version"),
        "ladder": ladder, "omitted": list(accounting.OMITTED), "adapters": read("adapter_status"), "unknowns": read("import_unknown"),
        "scope": read("ref_study_function"), "cost_plan": read("cost_plan_month"), "thermal": thermal,
    }
    data["packets"] = {study["study_id"]: review_packet(data, study) for study in studies}
    return data


def render(page: str, data: dict) -> str:
    """One page as a single file. `data` is what the page draws: views.payload for the planner and the engineering
    page, lineview.payload for the line view, whose drawing code follows the shared script."""
    style = (ASSETS / "view.css").read_text(encoding="utf-8")
    script = (ASSETS / "view.js").read_text(encoding="utf-8")
    if page == "line":
        script += "\n" + (ASSETS / "line.js").read_text(encoding="utf-8")
    script += "\nstart();\n"
    body = (ASSETS / f"{page}.html").read_text(encoding="utf-8")
    blob = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    title = f"{PAGES[page]} | Liquid Pipeline Scenario Lab"
    others = "".join(f"<a href=\"{name}.html\">{html.escape(PAGES[name])}</a>" for name in PAGES if name != page)
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{html.escape(title)}</title>\n<style>\n{style}\n</style>\n</head>\n"
            f"<body class=\"viz-root\" data-page=\"{page}\" data-palette=\"#257de0,#f47230\">\n"
            f"<a class=\"skip\" href=\"#main\">Skip to the content</a>\n"
            f"<header class=\"top\"><div><p class=\"eyebrow\">Liquid Pipeline Scenario Lab</p><h1>{html.escape(PAGES[page])}</h1></div>"
            f"<nav aria-label=\"Views\">{others}</nav></header>\n"
            f"<main id=\"main\">\n{body}\n</main>\n"
            f"<script id=\"lab-data\" type=\"application/json\">{blob}</script>\n<script>\n{script}\n</script>\n</body>\n</html>\n")


def open_question(study: dict, row: dict) -> str:
    """What a person would have to settle about this row before it means anything outside the lab."""
    if row["status"] == "flagged":
        return "Does an approved solver run put this case inside the study criteria? The screen cannot tell."
    if row["status"] == "rejected":
        return "Is the reason confirmed by an approved solver run, or is this a false rejection?"
    if study["coverage"] != "in coverage":
        return f"The study is in {study['coverage']}: is the model's error band meaningful here at all?"
    if row["tie_group"]:
        return "Tied on cost within the tolerance: which difference between the tied plans matters to Planning and to Engineering?"
    return "Does an approved solver confirm it, and does Finance confirm the cost basis (tariff, DRA price, what is left out)?"


def assumptions_text(data: dict, study: dict) -> str:
    return (f"{study['season_id']}; {study['load_band']} load; {study['target_volume_m3']:.0f} m3 in {data['meta']['window_hours']:.0f} h; ground "
            f"{study['ground_temp_c']} degC; inlet {study['inlet_temp_c']} degC; viscosity {study['viscosity_cst_15c']} cSt at 15 degC; density "
            f"{study['density_kg_m3']} kg/m3; tariff {study['tariff_id']}"
            + (f"; planned unavailability of {study['outage_units']} unit at {study['outage_station_id']}" if study["outage_station_id"] else ""))


def _fixed(value, digits: int = 0) -> str:
    return "" if value is None else f"{value:.{digits}f}"


def _signed(value, digits: int = 0) -> str:
    """A signed number, with no sign on a value that rounds to zero."""
    if value is None:
        return ""
    value = round(value, digits)
    return f"{0:.{digits}f}" if value == 0 else f"{value:+,.{digits}f}"


def _signed_money(value) -> str:
    return _signed(value, 0)


def _evidence(row: dict) -> str:
    if row["replay_status"] == "matched":
        agrees = "" if row["replay_agrees"].startswith("resolves") else f", {row['replay_agrees']}"
        return f"{row['evidence_level']}: replay {row['replay_standing']} the criteria{agrees} ({row['replay_source_type']})"
    return row["evidence_level"] if row["replay_status"] == "not requested" else f"{row['evidence_level']}: replay {row['replay_status']}"


def review_packet(data: dict, study: dict) -> str:
    """The review packet of one study as a Markdown document: the brief held fixed, the shortlist, the exclusions,
    the assumptions, the evidence and the open questions. It is what a planner would hand to an engineer who is to
    choose cases for an approved solver check. It selects nothing and approves nothing."""
    meta, sid = data["meta"], study["study_id"]
    rows = data["candidates"].get(sid, [])
    out = [f"# Review packet: {sid}", "", study["study_title"], "",
           f"**Synthetic and illustrative.** {meta['notice']} No status in this packet authorizes an operation, and nothing in it is a review by an engineer.",
           "", f"**{meta['internal']}**", "",
           "## The brief held fixed", "",
           f"- Delivery promise: {study['target_volume_m3']:,.0f} m3 in {meta['window_hours']:.0f} h "
           f"({study['target_volume_m3'] / meta['window_hours']:,.0f} m3/h), within {meta['delivery_tolerance'] * 100:.1f} % of the volume",
           f"- Assumptions: {assumptions_text(data, study)}",
           f"- Same-season reference plan: {study['reference_plan_id']} ({study['reference_status']})",
           f"- Screened by: {study['estimator']} {study['model_version_id']}; casebook {meta['casebook_version']}; assumptions {meta['assumptions_version']}; run {meta['run_id']}",
           f"- Study criteria, illustrative and not operating limits: temperature at each segment outlet between "
           + ", ".join(f"{low:g} and {high:g} degC on {name}" for name, low, high in zip(data["segments"], data["criteria"]["temperature_lower"], data["criteria"]["temperature_upper"]))
           + "; signed drop (upstream minus downstream) no more than "
           + ", ".join(f"{value:,.0f} kPa on {name}" for name, value in zip(data["segments"], data["criteria"]["drop_allowance"])),
           f"- Coverage of the model for these inputs: {study['coverage']}" + (f" ({study['coverage_note']})" if study["coverage_note"] else ""),
           "", "## Outcome", "",
           f"{study['candidates']} candidates screened: {study['eligible']} eligible, {study['flagged']} flagged, {study['rejected']} rejected."]
    if study["outcome"] != "shortlist":
        out.append(f"**No feasible shortlist.** {study['outcome_detail'][:1].upper() + study['outcome_detail'][1:]}. Nothing is ranked and no lowest-cost choice is named.")
    else:
        tied = f", tied with {study['tied_plan_ids'].replace(';', ', ')} within {meta['tie_tolerance'] * 100:.0f} %" if study["tied_for_lowest"] else ""
        out.append(f"Lowest-cost eligible plan: {study['lowest_cost_plan_id']} at {study['lowest_cost_cu']:,.0f} CU for the study day{tied}.")
        if study["higher_margin_plan_id"]:
            trade = f"gains {study['margin_gained']}" + (f"; gives up {study['margin_traded']}" if study["margin_traded"] else "; gives up no margin")
            out.append(f"Higher-margin alternative: {study['higher_margin_plan_id']} at {study['higher_margin_cost_cu']:,.0f} CU. Against the lowest-cost choice it {trade}.")
        else:
            out.append("No eligible candidate offers clearly more margin.")
    if study["delta_suppressed_reason"]:
        out.append(f"No cost difference against the reference plan is shown: {study['delta_suppressed_reason']}.")
    elif study["lowest_vs_reference_cu"] is not None:
        out.append(f"Modeled cost difference of the lowest-cost choice against the reference plan: {_signed_money(study['lowest_vs_reference_cu'])} CU. "
                   f"{FINANCE_LINE}")
    listed = [row for row in rows if row["in_shortlist"]]
    out += ["", "## Shortlist", "", "Eligible candidates in listing order, and the reference plan. Costs are for one study day, from the ledger. "
            "The two headrooms are in different units and are not to be combined.", "",
            "| Role | Plan | Status | Rank | Cost, CU | Against reference, CU | Delivered / target, m3 | Throughput, m3/h | Electricity, kWh | DRA, L | Drop headroom, kPa | Temperature headroom, degC | Evidence |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for row in listed:
        out.append("| " + " | ".join([
            row["shortlist_role"], row["plan_id"], row["status"], (str(row["rank"]) + (" (tie)" if row["tie_group"] else "")) if row["rank"] else "",
            f"{row['total_variable_cost_cu']:,.0f}", "not shown" if row["delta_vs_reference_cu"] is None else _signed_money(row["delta_vs_reference_cu"]),
            f"{row['delivered_m3']:,.0f} / {row['target_m3']:,.0f}", f"{row['throughput_m3h']:,.0f}", f"{row['electricity_kwh']:,.0f}",
            f"{row['dra_litres']:,.0f}", f"{_signed(row['drop_headroom_kpa'])} on {row['drop_segment_id']}",
            f"{_signed(row['temperature_headroom_c'], 1)} to the {row['temperature_edge']} edge on {row['temperature_segment_id']}", _evidence(row)]) + " |")
    if not listed:
        out.append("| | none | | | | | | | | | | | |")
    asked = sorted((row for row in rows if row["check_order"]), key=lambda row: row["check_order"])
    out += ["", "## Cases whose replay was asked for", "", "In this lab a replay comes from the seeded stand-in generator, which is not a solver. "
            "A replay outside a criterion fails the case, one touching a criterion flags it, and one that is missing or mismatched flags it.", "",
            "| # | Plan | Status now | Screen said | Why it was asked for | Replay | Result | Note |", "|---|---|---|---|---|---|---|---|"]
    for row in asked:
        replay = f"{row['replay_status']}" + (f", {row['replay_standing']} the criteria" if row["replay_status"] == "matched" else "")
        out.append(f"| {row['check_order']} | {row['plan_id']} | {row['status']} | {row['screened_status']} | {row['check_reason']} | {replay} | {row['replay_agrees']} | {row['note']} |")
    if not asked:
        out.append("| | none | | | | | | |")
    gone = data["excluded"].get(sid, [])
    flagged, rejected = [row for row in gone if row["status"] == "flagged"], [row for row in gone if row["status"] == "rejected"]
    out += ["", "## Exclusions", "", f"### Flagged, uncertain: {len(flagged)}", "",
            "A flagged candidate is not on the shortlist and is not ruled out. In this lab nothing clears a flag: not a point prediction, and not a replay "
            "from the stand-in generator.", "",
            "| Plan | Why | Kind | Cost, CU | Drop headroom, kPa | Temperature headroom, degC |", "|---|---|---|---|---|---|"]
    for row in sorted(flagged, key=lambda row: (row["total_variable_cost_cu"], row["plan_id"])):
        out.append(f"| {row['plan_id']} | {row['reason_text']} | {row['status_kind']} | {row['total_variable_cost_cu']:,.0f} | "
                   f"{_signed(row['drop_headroom_kpa'])} | {_signed(row['temperature_headroom_c'], 1)} |")
    if not flagged:
        out.append("| none | | | | | |")
    out += ["", f"### Rejected: {len(rejected)}", ""]
    by_reason: dict = {}
    for row in rejected:
        by_reason.setdefault(row["reason_text"], []).append(row["plan_id"])
    for reason, names in sorted(by_reason.items(), key=lambda item: (-len(item[1]), item[0])):
        out.append(f"- **{reason}** ({len(names)}): {', '.join(sorted(names))}")
    if not rejected:
        out.append("- none")
    checked = [row for row in rows if row["evidence_level"] == evidence.REFERENCE_CHECKED]
    sources = sorted({row["replay_source_type"] for row in checked})
    out += ["", "## Evidence", "",
            f"- Screened: all {study['candidates']} candidates, by {study['estimator']} {study['model_version_id']}",
            f"- Reference-checked: {len(checked)} candidates" + (f", source class {', '.join(sources)}" if sources else ""),
            f"- Solver-checked: {evidence.NOT_PERFORMED}", f"- Engineer-reviewed: {evidence.NOT_PERFORMED}",
            "", "Being selected for a study is not an engineering signoff.",
            "", "## Open questions", ""]
    for row in listed + [row for row in asked if not row["in_shortlist"]]:
        out.append(f"- {row['plan_id']} ({row['status']}): {open_question(study, row)}")
    out += [f"- For Finance: is the cost basis right? Left out of every cost here: {', '.join(data['omitted'])}.",
            "- For Engineering: which of these cases would a qualified engineer choose for an approved solver check, with which solver and against which criteria?",
            "- For Planning: are these the comparable options, and is the delivery promise the right one to hold fixed?",
            "", "## What this packet is not", "",
            "It is not a recommendation to operate, not a human review and not a signoff. " + FINANCE_LINE + " " + ENGINEERING_LINE, ""]
    return "\n".join(line for line in out if line is not None)


def packet_export(data: dict, folder: Path) -> list:
    """For each study: the review packet as Markdown, the shortlist with the check queue as CSV, and every excluded
    candidate with its reason as CSV."""
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for study in data["studies"]:
        sid = study["study_id"]
        path = folder / f"review-packet-{sid}.md"
        path.write_text(data["packets"][sid], encoding="utf-8", newline="\n")
        written.append(str(path))
        path = folder / f"shortlist-{sid}.csv"
        assumptions = assumptions_text(data, study)
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["study_id", "outcome", "case_assumptions", "plan_id", "plan", "status", "reason", "shortlist_role", "rank", "tie_group",
                             "delivered_m3", "target_m3", "window_hours", "hours_to_target", "throughput_m3h", "electricity_kwh", "dra_litres",
                             "electricity_cu", "dra_cu", "total_variable_cost_cu", "cu_per_m3", "delta_vs_reference_cu", "delta_note",
                             "drop_headroom_kpa", "drop_segment", "temperature_headroom_c", "temperature_edge", "temperature_segment", "margin_gained",
                             "margin_traded", "estimator", "evidence_level", "replay_status", "replay_source", "replay_standing", "replay_result",
                             "check_order", "open_question", "solver_check", "engineer_review", "model_version", "casebook_version", "data"])
            for row in data["candidates"].get(sid, []):
                if not (row["in_shortlist"] or row["check_order"]):
                    continue
                writer.writerow([sid, study["outcome"], assumptions, row["plan_id"], row["plan_label"], row["status"], row["reason_text"],
                                 row["shortlist_role"], row["rank"] or "", row["tie_group"] or "", _fixed(row["delivered_m3"]), _fixed(row["target_m3"]),
                                 _fixed(row["window_hours"]), _fixed(row["hours_to_target"]), _fixed(row["throughput_m3h"], 1),
                                 _fixed(row["electricity_kwh"]), _fixed(row["dra_litres"]), _fixed(row["electricity_cu"], 2), _fixed(row["dra_cu"], 2),
                                 f"{row['total_variable_cost_cu']:.2f}", _fixed(row["cu_per_m3"], 4),
                                 "" if row["delta_vs_reference_cu"] is None else f"{row['delta_vs_reference_cu']:.2f}",
                                 study["delta_suppressed_reason"], _fixed(row["drop_headroom_kpa"]), row["drop_segment_id"],
                                 _fixed(row["temperature_headroom_c"], 2), row["temperature_edge"], row["temperature_segment_id"], row["margin_gained"],
                                 row["margin_traded"], study["estimator"], row["evidence_level"], row["replay_status"], row["replay_source_type"],
                                 row["replay_standing"], row["replay_agrees"], row["check_order"] or "", open_question(study, row),
                                 evidence.NOT_PERFORMED, evidence.NOT_PERFORMED, data["meta"]["model_version_id"], data["meta"]["casebook_version"], DATA_NOTE])
        written.append(str(path))
        path = folder / f"exclusions-{sid}.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["study_id", "plan_id", "plan", "status", "kind", "reason_code", "reason", "total_variable_cost_cu", "delivery_met",
                             "drop_headroom_kpa", "temperature_headroom_c", "replay_asked_for", "data"])
            for row in data["excluded"].get(sid, []):
                writer.writerow([sid, row["plan_id"], row["plan_label"], row["status"], row["status_kind"], row["reason_code"], row["reason_text"],
                                 f"{row['total_variable_cost_cu']:.2f}", "yes" if row["delivery_met"] else "no", _fixed(row["drop_headroom_kpa"]),
                                 _fixed(row["temperature_headroom_c"], 2), "yes" if row["check_order"] else "no", DATA_NOTE])
        written.append(str(path))
    return written


def build(cfg: Config, store, folder: str | Path) -> dict:
    """Writes the three pages and the review packets under a folder and says where they are."""
    folder = Path(folder)
    data = payload(cfg, store)
    drawn = {"line": lineview.payload(cfg, store, data)}
    (folder / "views").mkdir(parents=True, exist_ok=True)
    pages = {}
    for page in PAGES:
        path = folder / "views" / f"{page}.html"
        path.write_text(render(page, drawn.get(page, data)), encoding="utf-8", newline="\n")
        pages[page] = str(path)
    return {"pages": pages, "exports": packet_export(data, folder / "exports")}
