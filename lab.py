#!/usr/bin/env python3
"""The one local entry point of the Liquid Pipeline Scenario Lab.

    python lab.py run          the whole lab from the seed: casebook, training, screening, views, review packets, verification
    python lab.py story        the numbers of the ten-minute story, from the last run
    python lab.py verify       compare the last run with the expected measures
    python lab.py views        draw the three local views and the review packets again from the last run
    python lab.py thermal      the optional thermal illustration, from the file of invented observations (not part of `run`)
    python lab.py expected     write fabric/expected-measures.json from the last run (maintainers)
    python lab.py clean        remove the output folder

Everything runs offline on Python 3.10 or later with numpy. Nothing here signs in to anything or reaches a network.
The build and its outputs are internal working material: see the notice in README.md.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from scenario_lab import __version__, config, jobs, lineview, store, thermal, verify, views      # noqa: E402

EXPECTED = HERE / "fabric" / "expected-measures.json"
EXPECTED_SCHEMA = "scenario-lab-expected/2"


def say(text: str = "") -> None:
    """Prints a line. A character the console cannot show is replaced, so that a label never stops a run."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(text.encode(encoding, "replace").decode(encoding), flush=True)


def lab_store(args) -> store.LocalStore:
    return store.LocalStore(args.out)


def has_thermal(target) -> bool:
    return all(target.has(name) for name in verify.THERMAL_TABLES)


def thermal_line(summary: dict) -> str:
    return (f"{summary['families']['calibration']} calibration-only and {summary['families']['replay']} replay families read from {summary['observations_file']}; "
            f"{summary['parameter']} fitted at {summary['fitted_value']:.2f}; RMSE on the replay families {summary['replay_rmse_c'][0]:.2f} -> "
            f"{summary['replay_rmse_c'][1]:.2f} degC. Label: {summary['label']}.")


def run(args) -> int:
    cfg = config.load(args.config)
    target = lab_store(args)
    started = time.perf_counter()
    say(f"Liquid Pipeline Scenario Lab {__version__}: a synthetic casebook, a screening model and a shortlist to review. Seed {cfg.seed}.")
    say("Internal working material. Synthetic and illustrative: nothing here describes a real pipeline or authorizes an operation.")
    say(f"Configuration: {cfg.path}")
    say(f"Output folder: {Path(args.out).resolve()}")
    say()

    def report(name: str, summary: dict) -> None:
        if name == "casebook":
            say(f"  1/3 casebook   {summary['families']} scenario families, {summary['pool_cases']} reference cases, {summary['studies']} studies of "
                f"{summary['candidates']} candidates, one interval ledger. File contracts: {', '.join(f'{k} {v}' for k, v in summary['adapters'].items())}.")
        elif name == "train":
            mae = summary["test_mae"]
            say(f"  2/3 train      held-out error on unseen families: segment drop {mae['surrogate:dp_kpa']:.0f} kPa, outlet temperature "
                f"{mae['surrogate:temperature_c']:.2f} degC (baseline: {mae['baseline:dp_kpa']:.0f} kPa, {mae['baseline:temperature_c']:.2f} degC).")
        else:
            lists = sum(1 for outcome in summary["outcomes"].values() if outcome == "shortlist")
            say(f"  3/3 screen     {summary['candidates']} candidates screened in {summary['studies']} studies: {lists} shortlists, "
                f"{summary['studies'] - lists} with no feasible shortlist.")

    summaries = jobs.run_all(cfg, target, report)
    if cfg.raw["thermal_illustration"]["enabled"]:
        say("  optional       thermal illustration: " + thermal_line(thermal.run(cfg, target)))
    else:
        for name in verify.THERMAL_TABLES:          # the illustration is off: this run's output carries none of an earlier one
            target.drop(name)
    made = views.build(cfg, target, args.out)
    seconds = time.perf_counter() - started
    say()
    say(f"Done in {seconds:.1f} s on this machine: computation only, measured locally.")
    for page, path in made["pages"].items():
        say(f"  {page:14s} {path}")
    say(f"  review packets {Path(args.out) / 'exports'}")
    say()
    failed = summaries["screen"]["failed_checks"]
    if failed:
        say("The run's own checks FAILED: " + ", ".join(failed) + ". See the quality_check table.")
        return 1
    code = verify_run(args)
    say()
    say("Next: python lab.py story")
    return code


def verify_run(args) -> int:
    target = lab_store(args)
    observed = verify.measures(target)
    failed = verify.failed_checks(observed)
    if failed:
        say("Verification FAILED. The run's own checks did not pass: " + ", ".join(failed))
        return 1
    cfg = config.load(args.config)
    if not EXPECTED.exists():
        say(f"The run's own {len(observed['checks'])} checks pass. There is no {EXPECTED.relative_to(HERE)} to compare with.")
        return 0
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
    if expected.get("schema") != EXPECTED_SCHEMA or expected.get("config_hash") != cfg.config_hash:
        say(f"The run's own {len(observed['checks'])} checks pass. The configuration is not the shipped one, so the expected measures do not "
            "apply and were not compared.")
        return 0
    differences = verify.compare(expected["measures"], observed)
    if has_thermal(target) and expected.get("thermal"):
        differences += ["thermal illustration" + line for line in verify.compare(expected["thermal"], verify.thermal_measures(target))]
    if differences:
        say(f"Verification FAILED: {len(differences)} measures differ from {EXPECTED.relative_to(HERE)}.")
        for line in differences[:20]:
            say("  " + line)
        return 1
    say(f"Verified: the run's own {len(observed['checks'])} checks pass, and its measures match {EXPECTED.relative_to(HERE)} "
        f"({len(observed['rows'])} tables, {len(observed['studies'])} studies"
        + (", and the optional thermal illustration" if has_thermal(target) and expected.get("thermal") else "") + ").")
    return 0


def write_expected(args) -> int:
    cfg = config.load(args.config)
    target = lab_store(args)
    observed = verify.measures(target)
    if not has_thermal(target):
        say("The optional thermal illustration is not in this output folder. Run `python lab.py thermal` first, so that its measures are recorded too.")
        return 2
    EXPECTED.parent.mkdir(parents=True, exist_ok=True)
    EXPECTED.write_text(json.dumps({"schema": EXPECTED_SCHEMA, "config_hash": cfg.config_hash, "seed": cfg.seed,
                                    "note": "Measures of a local run of config/lab.json, and of the optional thermal illustration on the shipped file of "
                                            "invented observations. Written by `python lab.py expected`.",
                                    "measures": observed, "thermal": verify.thermal_measures(target)}, indent=1, sort_keys=True) + "\n",
                        encoding="utf-8", newline="\n")
    say(f"Wrote {EXPECTED.relative_to(HERE)}.")
    return 0


def run_thermal(args) -> int:
    cfg = config.load(args.config)
    target = lab_store(args)
    summary = thermal.run(cfg, target)
    say("Optional thermal illustration. Invented offline observations, not field data: nothing was measured, calibrated or monitored.")
    say("  " + thermal_line(summary))
    say(f"  RMSE on the calibration-only families: {summary['calibration_rmse_c'][0]:.2f} -> {summary['calibration_rmse_c'][1]:.2f} degC.")
    say("  Tables: " + ", ".join(verify.THERMAL_TABLES) + ". No model, status, rank or evidence of the lab uses them.")
    if target.has("scoring_run"):
        made = views.build(cfg, target, args.out)
        say(f"  The engineering view now has its section: {made['pages']['engineering']}")
    else:
        say("  There is no run in this output folder yet, so no view was drawn. Run `python lab.py run`, then this command again.")
    return 0


def story(args) -> int:
    cfg = config.load(args.config)
    target = lab_store(args)
    data = views.payload(cfg, target)
    line = lineview.payload(cfg, target, data)
    meta = data["meta"]
    by_id = {row["study_id"]: row for row in data["studies"]}
    base, winter = by_id[meta["base_study"]], by_id[meta["winter_study"]]
    effect = next(row for row in data["effects"] if row["basis"].startswith("lowest cost"))
    same = next((row for row in data["effects"] if row["basis"] == "same plan" and row["plan_id"] == base["reference_plan_id"]), None)
    agreement = {(row["scope"], row["metric"]): row["value"] for row in data["agreement"]}
    metric = {(row["estimator"], row["split"], row["slice_type"], row["slice"], row["quantity"]): row for row in data["metrics"]}
    overall = lambda estimator, quantity: metric[(estimator, "test", "overall", "all", quantity)]      # noqa: E731
    cu = lambda value: "not shown" if value is None else f"{value:,.0f} CU"      # noqa: E731
    summer_rows = {row["plan_id"]: row for row in data["candidates"][base["study_id"]]}
    winter_rows = {row["plan_id"]: row for row in data["candidates"][winter["study_id"]]}
    signed = views._signed

    def card(title: str, row) -> None:
        if not row:
            say(f"    {title:<26} none")
            return
        if row["status"] == "eligible":
            delta = "not shown" if row["delta_vs_reference_cu"] is None else f"{signed(row['delta_vs_reference_cu'])} CU"
            money = f"{row['total_variable_cost_cu']:>8,.0f} CU  {row['cu_per_m3']:.4f} CU/m3  against the reference {delta}"
        else:
            money = f"not ranked ({row['status']}): {row['reason_text']}"
        say(f"    {title:<26} {row['plan_id']:<20} {row['status']:<9} {row['electricity_kwh']:>9,.0f} kWh {row['dra_litres']:>6,.0f} L  {money}")
        say(f"    {'':<26} delivered {row['delivered_m3']:,.0f} of {row['target_m3']:,.0f} m3, {row['throughput_m3h']:,.0f} m3/h; drop headroom "
            f"{signed(row['drop_headroom_kpa'])} kPa on {row['drop_segment_id']}; temperature headroom {signed(row['temperature_headroom_c'], 1)} degC to the "
            f"{row['temperature_edge']} edge on {row['temperature_segment_id']}; evidence: {row['evidence_level']}")

    say("THE TEN-MINUTE STORY, in numbers from the last run. Everything is synthetic; costs are for one study day, in a fictional currency (CU).")
    say("Internal working material. No status below authorizes an operation, and no shortlist below is a review by a person.")
    say()
    say("0-2 min  What must every comparable option deliver, and by when?")
    say(f"  {base['target_volume_m3']:,.0f} m3 in {cfg.window_hours:.0f} hours ({base['target_volume_m3'] / cfg.window_hours:,.0f} m3/h), within "
        f"{meta['delivery_tolerance'] * 100:.1f} % of the volume. Summer study {base['study_id']}: {base['candidates']} candidate plans, "
        f"{base['eligible']} eligible, {base['flagged']} flagged, {base['rejected']} rejected.")
    reference = summer_rows.get(base["reference_plan_id"])
    if reference:
        say(f"  The commercial reference plan {base['reference_plan_id']} is {base['reference_status']}"
            + (f" at {cu(base['reference_cost_cu'])}" if base["reference_cost_cu"] is not None else "")
            + f": {reference['electricity_kwh']:,.0f} kWh and {reference['dra_litres']:,.0f} L of DRA.")
    say(f"  Cost basis: one interval ledger for every plan. Electricity is kWh times the interval's tariff price; DRA is litres times "
        f"{cfg.raw['prices']['dra_cu_per_litre']} CU/L. Left out: {', '.join(data['omitted'])}.")
    say("2-4 min  Did price, consumption or both change? Does the plan still qualify?")
    if same and same["price_effect_cu"] is not None:
        say(f"  Tariff only: the same plan at the winter tariff and summer conditions changes its cost by {signed(same['price_effect_cu'])} CU. Its kWh, "
            "litres, segment drops and temperatures do not move.")
    if effect["shown"]:
        say(f"  Lowest eligible cost, summer study to winter study: tariff alone {signed(effect['price_effect_cu'])} CU, conditions alone "
            f"{signed(effect['consumption_effect_cu'])} CU, both together beyond the two {signed(effect['interaction_cu'])} CU.")
    say("  " + meta["answer"])
    reference = base["reference_plan_id"]
    say(f"  On the line view, as it opens, plan {reference} in the interval of its least drop headroom:")
    for row in (base, winter):
        drawn = lineview.case_of(line, row["study_id"], reference)
        mix = next(plan["pump_mix_id"] for plan in line["plans"] if plan["plan_id"] == reference)
        units = ", ".join(f"{entry['station_id']} {entry['running']} of {entry['installed']}" for entry in line["units"][row["study_id"]][mix])
        say(f"    {row['study_id']} ({drawn['status']}): " + lineview.words(line, row["study_id"], reference, "dp_kpa", drawn["drop_interval"]) + f". Units running: {units}.")
    say("4-6 min  Does electricity saved justify extra DRA? Which margin changes?")
    say("  Summer study:")
    card("reference plan", summer_rows.get(base["reference_plan_id"]))
    card("lowest-cost eligible", summer_rows.get(base["lowest_cost_plan_id"]))
    card("higher-margin alternative", summer_rows.get(base["higher_margin_plan_id"]))
    say("  Winter study:")
    card("reference plan", winter_rows.get(winter["reference_plan_id"]))
    card("lowest-cost eligible", winter_rows.get(winter["lowest_cost_plan_id"]))
    card("higher-margin alternative", winter_rows.get(winter["higher_margin_plan_id"]))
    low, high = winter_rows.get(winter["lowest_cost_plan_id"]), winter_rows.get(winter["higher_margin_plan_id"])
    if low and high:
        say(f"  The winter alternative against the lowest-cost choice: {signed(high['electricity_kwh'] - low['electricity_kwh'])} kWh, "
            f"{signed(high['dra_litres'] - low['dra_litres'])} L of DRA, {signed(high['total_variable_cost_cu'] - low['total_variable_cost_cu'])} CU. "
            f"It gains {winter['margin_gained']}" + (f" and gives up {winter['margin_traded']}." if winter["margin_traded"] else " and gives up no margin."))
    say("  Against the reference plan in winter: " + (f"no difference is shown, because {winter['delta_suppressed_reason']}."
                                                      if winter["delta_suppressed_reason"] else f"{signed(winter['lowest_vs_reference_cu'])} CU."))
    say(f'  FINANCE LINE: "{views.FINANCE_LINE}"')
    say("6-8 min  Where is agreement weakest, and does it change the shortlist?")
    say(f"  Held-out error on unseen families: segment drop {overall('surrogate', 'dp_kpa')['mae']:.0f} kPa (baseline {overall('baseline', 'dp_kpa')['mae']:.0f}), "
        f"outlet temperature {overall('surrogate', 'temperature_c')['mae']:.2f} degC (baseline {overall('baseline', 'temperature_c')['mae']:.2f}).")
    cells = [row for row in data["metrics"] if row["estimator"] == "surrogate" and row["quantity"] == "dp_kpa" and row["slice_type"] == "season_and_load"]
    if cells:
        worst = max(cells, key=lambda row: row["mae"])
        say(f"  Agreement is weakest in {worst['slice']} ({worst['split']} families): segment drop {worst['mae']:.0f} kPa, with "
            f"{worst['band_coverage_observed'] * 100:.0f} % of values inside an error band calibrated for {worst['band_coverage_nominal'] * 100:.0f} %.")
    replayed = [row for row in winter_rows.values() if row["replay_status"] == "matched" and row["replay_share_within_band"] is not None]
    if replayed:
        weakest = min(replayed, key=lambda row: row["replay_share_within_band"])
        say(f"  In the winter study the replay agrees least with the prediction on {weakest['plan_id']}: {weakest['replay_share_within_band'] * 100:.0f} % of its "
            f"replayed values are inside the error band, and its drop headroom is {signed(weakest['replay_drop_headroom_kpa'])} kPa in the replay against "
            f"{signed(weakest['drop_headroom_kpa'])} kPa predicted. Status: {weakest['status']} (the screen said {weakest['screened_status']}).")
    flagged = next((row for row in sorted(winter_rows.values(), key=lambda row: row["check_order"] or 99) if row["screened_status"] == "flagged"
                    and row["replay_status"] == "matched" and row["replay_standing"] == "outside"
                    and (row["drop_headroom_kpa"] or 0) > 0 and (row["temperature_headroom_c"] or 0) > 0), None)
    if flagged:
        say(f"  {flagged['plan_id']} is cheaper by the ledger ({cu(flagged['total_variable_cost_cu'])}) and its point prediction is inside every criterion, by "
            f"{flagged['drop_headroom_kpa']:,.0f} kPa on {flagged['drop_segment_id']}. Its error band reaches a study criterion, so it was flagged.")
        say(f"  Its replay ({flagged['replay_source_type']}) is outside a criterion: it is now {flagged['status']}. A point prediction alone would have cleared it. "
            "The shortlist does not change: it was never on it.")
        drawn = lineview.case_of(line, winter["study_id"], flagged["plan_id"])
        say(f"  On the line view, {flagged['plan_id']} under {winter['study_id']}, at the interval of its least drop headroom and at that of its least temperature headroom:")
        for quantity, t in (("dp_kpa", drawn["drop_interval"]), ("dp_kpa", drawn["temperature_interval"]), ("temperature_c", drawn["temperature_interval"])):
            say("    " + lineview.words(line, winter["study_id"], flagged["plan_id"], quantity, t) + ".")
    changed = sum(1 for row in winter_rows.values() if row["status"] != row["screened_status"])
    say(f"  Replays changed the status of {changed} winter candidate{'' if changed == 1 else 's'}; none was upgraded. Across all studies: "
        f"{agreement[('study replays', 'replays requested')]:.0f} replays asked for, {agreement[('study replays', 'replays matched')]:.0f} matched, "
        f"{agreement[('study replays', 'replays missing')]:.0f} missing, {agreement[('study replays', 'replays mismatched')]:.0f} mismatched.")
    say(f"  Of {agreement[('test', 'eligible')]:.0f} held-out cases the screen cleared, {agreement[('test', 'eligible but reference outside a criterion')]:.0f} "
        f"were outside a criterion in the reference data; a point prediction alone would have cleared "
        f"{agreement[('test', 'point prediction alone false-feasible')]:.0f} such cases.")
    say(f'  ENGINEERING LINE: "{views.ENGINEERING_LINE}"')
    say("8-10 min Which cases would a qualified engineer choose for an approved solver check, and why?")
    say(f"  The winter study asked for the replay of {winter['queued_for_check']} of {winter['candidates']} candidates. Its review packet is "
        f"{Path(args.out) / 'exports' / ('review-packet-' + winter['study_id'] + '.md')}:")
    say("  shortlist, exclusions, assumptions, evidence and open questions. It is a local file; it selects nothing and approves nothing.")
    say(f"  Evidence ladder: {data['ladder']['screened']} screened by {meta['estimator']} {meta['model_version_id']}, {data['ladder']['reference_checked']} "
        f"reference-checked against {', '.join(data['ladder']['replay_sources']) or 'nothing'}. Solver-checked: not performed. Engineer-reviewed: not performed.")
    say("  Timing, its own panel:")
    for stage in data["timing_stages"]:
        if stage["seconds"] is None:
            amount = "not measured"
        elif stage["seconds_per_unit"] is not None:
            amount = (f"{stage['seconds_per_unit'] * 1000:.2f} ms for each {stage['batch_unit']}, over a batch of {stage['batch_size']} "
                      f"({stage['status']})")
        else:
            amount = f"{stage['seconds']:.1f} s ({stage['status']})"
        say(f"    {stage['stage']}: {amount}")
    say()
    say("Edge cases, for questions:")
    for row in data["studies"]:
        if row["purpose"] != "story":
            if row["outcome"] != "shortlist":
                tail = row["outcome_detail"]
            elif row["tied_for_lowest"]:
                tail = f"tie between {row['lowest_cost_plan_id']} and {row['tied_plan_ids'].replace(';', ', ')}"
            else:
                tail = f"lowest cost {row['lowest_cost_plan_id']}"
            say(f"  {row['study_id']:22s} {row['outcome']:22s} {row['coverage']:19s} eligible {row['eligible']:2d}  flagged {row['flagged']:2d}  "
                f"rejected {row['rejected']:2d}  {tail}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="lab.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("verb", choices=("run", "story", "verify", "views", "thermal", "expected", "clean"))
    parser.add_argument("--config", default=None, help="another configuration file; default config/lab.json")
    parser.add_argument("--out", default=str(HERE / "out"), help="output folder; default ./out")
    args = parser.parse_args(argv)
    try:
        if args.verb == "run":
            return run(args)
        if args.verb == "verify":
            return verify_run(args)
        if args.verb == "story":
            return story(args)
        if args.verb == "expected":
            return write_expected(args)
        if args.verb == "views":
            made = views.build(config.load(args.config), lab_store(args), args.out)
            say("\n".join(list(made["pages"].values()) + [str(Path(args.out) / "exports")]))
            return 0
        if args.verb == "thermal":
            return run_thermal(args)
        if args.verb == "clean":
            out = Path(args.out).resolve()
            if out == HERE or HERE not in out.parents:
                say(f"Not removing {out}: only an output folder inside the repository is removed by this command.")
                return 2
            shutil.rmtree(out, ignore_errors=True)
            say(f"Removed {out}.")
            return 0
    except (config.ConfigError, store.StoreError, ValueError) as error:
        say(f"Stopped: {error}")
        return 2
    except BrokenPipeError:          # the reader of the output went away, for example `python lab.py story | head`
        try:                         # nothing more can be written; keep the interpreter from complaining as it closes
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
