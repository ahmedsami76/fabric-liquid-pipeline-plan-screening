"""Tests of the local lab. Standard library and numpy only:  python -m unittest discover -s tests

One run of the shipped configuration is made once and shared by the tests that only read it. Tests that change the
configuration make their own run in their own folder.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scenario_lab import (accounting, adapters, bundle, casebook, config, contracts, evidence, features, job_casebook, job_screen, job_train,      # noqa: E402
                          jobs, ledger, lineview, models, notebook, physics, ranking, screening, store, tables, thermal, tracking, verify, views)

_SHARED: dict = {}
SUMMER, TARIFF_ONLY, WINTER = "S01-SUMMER-BASE", "S02-TARIFF-ONLY", "S04-WINTER-BASE"


def shared() -> dict:
    """The shipped configuration run once into a temporary folder."""
    if not _SHARED:
        folder = Path(tempfile.mkdtemp(prefix="scenario-lab-test-"))
        cfg = config.load()
        target = store.LocalStore(folder)
        _SHARED.update(folder=folder, cfg=cfg, store=target, summary=jobs.run_all(cfg, target), book=casebook.build(cfg))
    return _SHARED


def tearDownModule() -> None:
    if _SHARED:
        shutil.rmtree(_SHARED["folder"], ignore_errors=True)


def records(target, name: str) -> list:
    columns = target.read(name)
    return [dict(zip(columns, values)) for values in zip(*columns.values())]


def study_rows(name: str, study_id: str) -> list:
    return [row for row in records(shared()["store"], name) if row["study_id"] == study_id]


def by_plan(name: str, study_id: str) -> dict:
    return {row["plan_id"]: row for row in study_rows(name, study_id)}


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def content_hash(path: Path) -> str:
    """The same for a file that a checkout may have given other line ends."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def study_cases(study_id: str = SUMMER, plan: str | None = None):
    """The cases of a study's family; one case when a plan is named."""
    cfg, book = shared()["cfg"], shared()["book"]
    family = next(study["family_id"] for study in book.studies if study["study_id"] == study_id)
    cases = book.cases(families={family})
    return cases if plan is None else cases.subset(np.array([cases.plan_ids.index(plan)]))


class Repeatability(unittest.TestCase):
    def test_same_seed_gives_identical_tables(self):
        cfg = shared()["cfg"]
        with tempfile.TemporaryDirectory() as second:
            jobs.run_all(cfg, store.LocalStore(second))
            for name in verify.reproducible_tables():
                first = shared()["folder"] / "tables" / f"{name}.csv"
                self.assertEqual(file_hash(first), file_hash(Path(second) / "tables" / f"{name}.csv"), name)

    def test_another_seed_gives_another_casebook(self):
        raw = copy.deepcopy(shared()["cfg"].raw)
        raw["seed"] += 1
        other = casebook.build(config.from_dict(raw))
        mine = shared()["book"]
        self.assertNotEqual([f.target_volume_m3 for f in other.families[:20]], [f.target_volume_m3 for f in mine.families[:20]])
        self.assertNotEqual(config.from_dict(raw).casebook_version, shared()["cfg"].casebook_version)

    def test_a_case_does_not_depend_on_what_is_generated_with_it(self):
        cfg, book = shared()["cfg"], shared()["book"]
        family = book.families[3].family_id
        together = book.cases(splits={book.families[3].split})
        alone = book.cases(families={family})
        rows = [i for i, name in enumerate(together.family_ids) if name == family]
        np.testing.assert_array_equal(physics.reference(cfg, together).dp_kpa[rows], physics.reference(cfg, alone).dp_kpa)
        np.testing.assert_array_equal(ledger.build(cfg, together).electricity_kwh[rows], ledger.build(cfg, alone).electricity_kwh)

    def test_measures_match_the_expected_file(self):
        expected = json.loads((ROOT / "fabric" / "expected-measures.json").read_text(encoding="utf-8"))
        self.assertEqual(expected["config_hash"], shared()["cfg"].config_hash, "run `python lab.py run`, `thermal` and `expected`")
        self.assertEqual(verify.compare(expected["measures"], verify.measures(shared()["store"])), [])

    def test_compare_reports_a_difference(self):
        observed = verify.measures(shared()["store"])
        changed = copy.deepcopy(observed)
        changed["studies"][WINTER]["eligible"] += 1
        changed["model"]["surrogate|test|dp_kpa"]["mae"] *= 1.001
        self.assertEqual(len(verify.compare(observed, changed)), 2)


class Splits(unittest.TestCase):
    def test_every_family_is_in_one_split_and_cases_follow(self):
        families = records(shared()["store"], "scenario_family")
        self.assertEqual(len({row["family_id"] for row in families}), len(families))
        split_of = {row["family_id"]: row["split"] for row in families}
        for row in records(shared()["store"], "scenario_case"):
            self.assertEqual(row["split"], split_of[row["family_id"]])

    def test_challenge_cell_and_studies_are_never_trained_on(self):
        book = shared()["book"]
        challenge = {tuple(cell) for cell in shared()["cfg"].raw["casebook"]["challenge_cells"]}
        for family in book.families:
            if (family.season, family.load_band) in challenge and family.purpose == "pool":
                self.assertEqual(family.split, "challenge")
            if family.purpose == "study":
                self.assertEqual(family.split, "study")
        self.assertEqual({f.split for f in book.families}, {"train", "tune", "calibrate", "test", "challenge", "study"})

    def test_the_manifest_counts_families_cases_and_matched_rows(self):
        cfg = shared()["cfg"]
        cases = records(shared()["store"], "scenario_case")
        for row in records(shared()["store"], "split_manifest"):
            self.assertEqual(row["slices"], row["cases"] * cfg.n_intervals)
            self.assertEqual(row["profile_rows"], row["slices"] * cfg.n_segments)
        manifest = sum(row["cases"] for row in records(shared()["store"], "split_manifest"))
        self.assertEqual(manifest, len(cases))

    def test_scaling_uses_training_rows_only(self):
        cfg, book = shared()["cfg"], shared()["book"]
        train = features.build(cfg, book.cases(splits={"train"}))[0]
        model = job_train.load(shared()["store"])[models.SURROGATE]
        np.testing.assert_allclose(model.mean[1:], train.mean(axis=0)[1:], rtol=1e-12)

    def test_features_hold_no_identifier_and_no_reference_output(self):
        for name in features.column_names(shared()["cfg"]):
            self.assertNotRegex(name, r"case|family|replicate|dp_kpa|temperature_c|kwh|litre")


class LedgerAndAccounting(unittest.TestCase):
    def test_intervals_add_up_to_the_totals_and_the_window(self):
        cfg = shared()["cfg"]
        totals = {(r["study_id"], r["plan_id"]): r for r in records(shared()["store"], "case_cost")}
        sums: dict = {}
        for row in records(shared()["store"], "case_interval_cost"):
            entry = sums.setdefault((row["study_id"], row["plan_id"]), [0.0] * 5)
            self.assertAlmostEqual(row["electricity_cu"], row["electricity_kwh"] * row["cu_per_kwh"], places=9)
            self.assertAlmostEqual(row["delivered_m3"], row["flow_m3h"] * row["interval_hours"], places=6)
            for position, name in enumerate(("electricity_kwh", "electricity_cu", "dra_litres", "delivered_m3", "interval_hours")):
                entry[position] += row[name]
        self.assertEqual(len(sums), len(totals))                    # one cost row for each study and plan, whatever screened it
        for key, (kwh, money, litres, volume, hours) in sums.items():
            total = totals[key]
            self.assertAlmostEqual(hours, cfg.window_hours, places=9)
            self.assertAlmostEqual(kwh, total["electricity_kwh"], places=6)
            self.assertAlmostEqual(money, total["electricity_cu"], places=6)
            self.assertAlmostEqual(volume, total["delivered_m3"], places=6)
            self.assertAlmostEqual(litres * cfg.dra_price, total["dra_cu"], places=6)
            self.assertAlmostEqual(total["electricity_cu"] + total["dra_cu"], total["total_variable_cost_cu"], places=9)
            self.assertAlmostEqual(total["throughput_m3h"], volume / cfg.window_hours, places=6)
            if total["delivery_met"]:
                self.assertAlmostEqual(total["cu_per_m3"] * volume, total["total_variable_cost_cu"], places=6)
            else:
                self.assertIsNone(total["cu_per_m3"])               # a partial delivery has no comparable unit cost

    def test_units_by_hand(self):
        cfg = shared()["cfg"]
        cases = study_cases(SUMMER, cfg.named_plans["reference"])
        book = ledger.build(cfg, cases)
        a, flow = cfg.raw["ledger"], float(book.flow_m3h[0, 0])
        self.assertAlmostEqual(flow, cases.target_volume[0] * cases.weights[0, 0] / cfg.dt_hours, places=9)
        nominal = a["nominal_temperature_inlet_weight"] * cases.inlet_temp[0] + (1 - a["nominal_temperature_inlet_weight"]) * cases.ground_temp[0]
        viscosity = cases.viscosity[0] * np.exp(-a["viscosity_temp_coeff_per_k"] * (nominal - a["viscosity_ref_temp_c"]))
        density = cases.density[0] / a["density_ref_kg_m3"]
        condition = (viscosity / a["viscosity_ref_cst"]) ** a["friction_viscosity_exponent"] * density
        reduction = a["dra_max_reduction"] * cases.ppm[0] / (cases.ppm[0] + a["dra_half_ppm"])
        power_kw = 0.0
        for s in range(cfg.n_segments):
            lift = max(cfg.seg_k[s] * (flow / cfg.q_ref) ** a["friction_flow_exponent"] * condition * (1 - reduction) + cfg.seg_static[s] * density, 0.0)
            eta = physics.unit_efficiency(a["pump_eta_max"], a["unit_bep_head_kpa"], a["pump_eta_droop"], np.array([lift / cases.units[0, s]]))[0]
            power_kw += lift * flow / 3600.0 / eta                  # kPa x m3/h = kJ/h; / 3600 = kW
        power_kw += cases.units[0].sum() * a["unit_overhead_kw"]
        self.assertAlmostEqual(book.electricity_kwh[0, 0], power_kw * cfg.dt_hours, places=6)
        by_hand_litres = cases.ppm[0] * 1e-6 * book.delivered_m3[0, 0] * 1000.0 * a["dra_injection_points"]       # ppm by volume
        self.assertAlmostEqual(book.dra_litres[0, 0], by_hand_litres, places=9)
        self.assertAlmostEqual(book.delivered_m3[0].sum(), cases.target_volume[0], places=6)

    def test_the_ledger_is_available_before_anything_is_simulated_and_is_priced_once(self):
        cfg = shared()["cfg"]
        text = (ROOT / "scenario_lab" / "ledger.py").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"physics\.(simulate|reference)|\.dp_kpa|\.temperature_c")       # no reference output and no prediction
        cases = study_cases(WINTER)
        stored = job_screen.stored_ledger(cfg, shared()["store"].read("case_interval_ledger"), cases)
        np.testing.assert_allclose(stored.electricity_kwh, ledger.build(cfg, cases).electricity_kwh, rtol=0, atol=1e-4)     # stored to four decimals
        priced = accounting.cost(cfg, stored, "TAR-WINTER", ledger.delivery(cfg, cases, stored)["met"])
        costs = by_plan("case_cost", WINTER)
        for row, plan in enumerate(cases.plan_ids):
            self.assertAlmostEqual(priced["total_cu"][row], costs[plan]["total_variable_cost_cu"], places=2)
            self.assertEqual(costs[plan]["cost_source"], ledger.SOURCE)

    def test_profile_rows_never_multiply_a_ledger_total(self):
        cfg = shared()["cfg"]
        profile_rows = len(study_rows("case_profile_prediction", WINTER))
        self.assertEqual(profile_rows, len(cfg.plan_ids) * cfg.n_intervals * cfg.n_segments)
        self.assertEqual(len(study_rows("case_interval_cost", WINTER)), len(cfg.plan_ids) * cfg.n_intervals)
        self.assertEqual(len(study_rows("case_cost", WINTER)), len(cfg.plan_ids))
        for name in ("case_profile_prediction", "replay_profile", "case_profile_reference"):
            names = contracts.TABLES[name].names
            self.assertFalse({"electricity_kwh", "dra_litres", "delivered_m3", "total_variable_cost_cu"} & set(names), name)

    def test_a_tariff_only_change_moves_price_and_no_physical_quantity(self):
        studies = {study["study_id"]: study for study in shared()["book"].studies}
        self.assertEqual(studies[SUMMER]["family_id"], studies[TARIFF_ONLY]["family_id"])
        self.assertNotEqual(studies[SUMMER]["tariff_id"], studies[TARIFF_ONLY]["tariff_id"])
        a, b = by_plan("case_cost", SUMMER), by_plan("case_cost", TARIFF_ONLY)
        for plan, row in a.items():
            for name in ("electricity_kwh", "dra_litres", "dra_cu", "delivered_m3", "throughput_m3h", "hours_to_target"):
                self.assertEqual(row[name], b[plan][name], name)
        self.assertNotEqual(a["PM-C_DRA-1_DP-FLAT"]["electricity_cu"], b["PM-C_DRA-1_DP-FLAT"]["electricity_cu"])
        profile = lambda study: [(r["plan_id"], r["interval_index"], r["segment_id"], r["dp_kpa"], r["temperature_c"])      # noqa: E731
                                 for r in study_rows("case_profile_prediction", study)]
        self.assertEqual(profile(SUMMER), profile(TARIFF_ONLY))
        x, y = by_plan("case_screening", SUMMER), by_plan("case_screening", TARIFF_ONLY)
        for plan, row in x.items():
            for name in ("screened_status", "drop_headroom_kpa", "drop_segment_id", "temperature_headroom_c", "temperature_edge"):
                self.assertEqual(row[name], y[plan][name], name)

    def test_price_and_consumption_parts_add_up(self):
        for row in records(shared()["store"], "price_consumption_effect"):
            if row["shown"]:
                self.assertAlmostEqual(row["price_effect_cu"] + row["consumption_effect_cu"] + row["interaction_cu"], row["total_change_cu"], places=6)
            else:
                self.assertTrue(row["suppressed_reason"])
                self.assertIsNone(row["total_change_cu"])
        parts = accounting.price_and_consumption(100.0, 130.0, 150.0, 200.0)
        self.assertEqual(parts, {"total_change": 100.0, "price_effect": 30.0, "consumption_effect": 50.0, "interaction": 20.0})


class Orientation(unittest.TestCase):
    """The drop is upstream minus downstream on a directed segment, a differential, and nothing else is a pressure."""

    def test_no_absolute_or_gauge_pressure_is_stored_anywhere(self):
        for entry in contracts.TABLES.values():
            for column in entry.columns:
                self.assertNotRegex(column.name, r"suction|discharge|gauge|kpag|absolute|psi", f"{entry.name}.{column.name}")
        line = records(shared()["store"], "ref_line")[0]
        self.assertEqual(line["pressure_drop_unit"], "kPa (differential)")
        self.assertEqual(line["pressure_drop_orientation"], "upstream minus downstream on a directed segment")

    def test_every_drop_column_declares_its_orientation_and_unit(self):
        for entry in contracts.TABLES.values():
            for column in entry.columns:
                if re.search(r"(^|_)dp(_|$)|drop", column.name) and column.type == "double":
                    self.assertIn("kPa", column.unit, f"{entry.name}.{column.name}")
                    self.assertTrue(column.orientation, f"{entry.name}.{column.name} does not say which way the difference is taken")
                if column.name.endswith("_c") and column.type == "double":
                    self.assertIn("degC", column.unit, f"{entry.name}.{column.name}")

    def test_segments_are_directed_from_station_to_station(self):
        cfg = shared()["cfg"]
        segments = sorted(records(shared()["store"], "ref_segment"), key=lambda row: row["segment_ordinal"])
        self.assertEqual([row["from_station_id"] for row in segments], cfg.station_ids[:-1])
        self.assertEqual([row["to_station_id"] for row in segments], cfg.station_ids[1:])
        self.assertTrue(all(row["direction"] for row in segments))

    def test_the_signs_are_the_physical_ones(self):
        cfg = shared()["cfg"]
        cases = study_cases(SUMMER)
        profile = physics.simulate(cfg, cases, with_hidden=False)
        plans = cases.plan_ids
        low, high = plans.index("PM-C_DRA-0_DP-FLAT"), plans.index("PM-C_DRA-3_DP-FLAT")
        self.assertTrue((profile.dp_kpa[high] < profile.dp_kpa[low]).all())                        # more DRA, less drop on every segment
        self.assertTrue((profile.temperature_c[high] < profile.temperature_c[low]).all())           # and less friction heat
        cold = study_cases(WINTER)
        self.assertGreater(physics.simulate(cfg, cold, with_hidden=False).dp_kpa[low].mean(), profile.dp_kpa[low].mean())       # a colder liquid drops more
        room = screening.headroom(cfg, profile)
        np.testing.assert_allclose(room["drop_headroom_kpa"], (cfg.drop_allowance[None, None, :] - profile.dp_kpa).min(axis=(1, 2)))

    def test_a_replay_the_other_way_round_is_never_flipped(self):
        cfg = shared()["cfg"]
        shape = (cfg.n_intervals, cfg.n_segments)
        family = shared()["book"].family("FS-WINTER")
        key = evidence.case_key(cfg, family, "PM-A_DRA-2_DP-FLAT")
        good = evidence.Replay("S", "PM-A_DRA-2_DP-FLAT", "x", cfg.line_id, cfg.interval_minutes, list(cfg.segment_ids), np.ones(shape), np.ones(shape), case_key=key)
        self.assertEqual(evidence.mismatch(cfg, good, key), "")
        for change, word in (({"line_id": "L-99"}, "line"), ({"case_key": "ck-other"}, "other assumptions"),
                             ({"dp_orientation": "downstream_minus_upstream"}, "never flipped"), ({"dp_unit": "psi"}, "never converted"),
                             ({"temperature_unit": "degF"}, "never converted"), ({"interval_minutes": 30}, "not resampled"),
                             ({"segment_ids": list(reversed(cfg.segment_ids))}, "directed segments")):
            self.assertIn(word, evidence.mismatch(cfg, evidence.Replay(**{**good.__dict__, **change}), key))
        holes = evidence.Replay(**{**good.__dict__, "dp_kpa": np.full(shape, np.nan)})
        self.assertIn("missing", evidence.mismatch(cfg, holes, key))


class Screening(unittest.TestCase):
    BAND_KPA, BAND_C = 100.0, 0.5

    def crafted(self, drop_margin: float | None = None, temperature_margin: float | None = None, edge: str = "lower",
                coverage: str = screening.IN_COVERAGE, with_band: bool = True):
        """One case that is comfortable everywhere but at one point of its profile, where it stands at a chosen margin."""
        cfg = shared()["cfg"]
        cases = study_cases(SUMMER, cfg.named_plans["reference"])
        shape = (1, cfg.n_intervals, cfg.n_segments)
        drop = np.broadcast_to(cfg.drop_allowance - 1000.0, shape).copy()
        temperature = np.full(shape, 24.0)
        if drop_margin is not None:
            drop[0, 5, 2] = cfg.drop_allowance[2] - drop_margin
        if temperature_margin is not None:
            temperature[0, 7, 3] = cfg.temperature_lower[3] + temperature_margin if edge == "lower" else cfg.temperature_upper[3] - temperature_margin
        profile = physics.Profiles(physics.scheduled_flow(cfg, cases), drop, temperature)
        band = {"dp_kpa": np.full((1, cfg.n_segments), self.BAND_KPA), "temperature_c": np.full((1, cfg.n_segments), self.BAND_C)} if with_band else None
        delivered = ledger.delivery(cfg, cases, ledger.build(cfg, cases))
        return cfg, profile, screening.screen(cfg, cases, profile, band, [coverage], delivered)

    def test_the_drop_allowance_over_the_whole_profile(self):
        for margin, expected, reason in ((250.0, "eligible", None), (100.0, "flagged", "drop_touching"), (60.0, "flagged", "drop_touching"),
                                         (-60.0, "flagged", "drop_touching"), (-250.0, "rejected", "drop_beyond")):
            cfg, _, result = self.crafted(drop_margin=margin)
            self.assertEqual(result.status[0], expected, margin)
            if reason:
                self.assertEqual(result.reasons[0], [reason])
            # the one tight point of the whole profile is found, with its segment and interval, in kPa
            self.assertEqual((result.drop_segment[0], int(result.drop_interval[0])), (cfg.segment_ids[2], 5))
            self.assertAlmostEqual(result.drop_headroom_kpa[0], margin)
            self.assertAlmostEqual(result.temperature_headroom_c[0], 10.0)             # the other margin is untouched, in its own unit

    def test_the_temperature_band_has_two_edges(self):
        for edge in ("lower", "upper"):
            for margin, expected, reason in ((2.0, "eligible", None), (0.3, "flagged", "temperature_touching"), (-0.3, "flagged", "temperature_touching"),
                                             (-2.0, "rejected", "temperature_beyond")):
                cfg, _, result = self.crafted(temperature_margin=margin, edge=edge)
                self.assertEqual(result.status[0], expected, (edge, margin))
                if reason:
                    self.assertEqual(result.reasons[0], [reason])
                self.assertEqual((result.temperature_edge[0], result.temperature_segment[0], int(result.temperature_interval[0])), (edge, cfg.segment_ids[3], 7))
                self.assertAlmostEqual(result.temperature_headroom_c[0], margin)
                self.assertAlmostEqual(result.drop_headroom_kpa[0], 1000.0)

    def test_a_point_prediction_alone_never_clears_a_case(self):
        _, _, without_band = self.crafted(drop_margin=250.0, with_band=False)
        self.assertEqual(without_band.status[0], "flagged")
        self.assertIn("missing_data", without_band.reasons[0])

    def test_outside_coverage_is_flagged_whatever_the_prediction_says(self):
        for coverage, reason in ((screening.OUTSIDE, "outside_range"), (screening.UNSEEN, "unseen_combination")):
            self.assertEqual(self.crafted(drop_margin=250.0, coverage=coverage)[2].status[0], "flagged")
            beyond = self.crafted(drop_margin=-250.0, coverage=coverage)[2]
            self.assertEqual(beyond.status[0], "flagged")                              # not good enough to clear, not good enough to condemn
            self.assertEqual(beyond.reasons[0], [reason, "beyond_outside_coverage"])
            self.assertEqual(screening.kind_of(beyond.reasons[0]), "insufficient evidence")
        self.assertEqual(self.crafted(drop_margin=250.0, coverage=screening.SPARSE)[2].status[0], "eligible")

    def test_a_replay_is_compared_directly_outside_fails_touching_flags(self):
        cfg = shared()["cfg"]
        touch = cfg.raw["screening"]["replay_touch"]["dp_kpa"]
        for margin, expected in ((50.0, screening.INSIDE), (touch, screening.TOUCHING), (-touch, screening.TOUCHING), (-touch - 1.0, screening.BEYOND)):
            _, profile, _ = self.crafted(drop_margin=margin)
            self.assertEqual(screening.replay_standing(cfg, profile), [expected], margin)
        for start, outcome, end, code in (("eligible", screening.INSIDE, "eligible", None), ("eligible", screening.TOUCHING, "flagged", "replay_touching"),
                                          ("eligible", screening.BEYOND, "rejected", "replay_outside"), ("eligible", "missing", "flagged", "replay_missing"),
                                          ("eligible", "mismatched", "flagged", "replay_mismatched"), ("flagged", screening.INSIDE, "flagged", None),
                                          ("flagged", screening.BEYOND, "rejected", "replay_outside"), ("rejected", screening.INSIDE, "rejected", None)):
            _, _, found = self.crafted(drop_margin={"eligible": 250.0, "flagged": 60.0, "rejected": -250.0}[start])
            self.assertEqual(found.status[0], start)
            screening.add_replay(found, 0, outcome)
            self.assertEqual(found.status[0], end, (start, outcome))                    # a status only ever gets worse
            if code:
                self.assertIn(code, found.reasons[0])

    def test_no_status_was_upgraded_anywhere(self):
        order = {status: number for number, status in enumerate(screening.STATUSES)}
        for row in records(shared()["store"], "case_screening"):
            self.assertGreaterEqual(order[row["status"]], order[row["screened_status"]], (row["study_id"], row["plan_id"]))
            self.assertEqual(row["status"] == "eligible", row["reason_code"] == "")
            self.assertEqual(row["status_kind"] == "", row["status"] == "eligible")

    def test_out_of_range_study_has_no_shortlist_from_insufficient_evidence(self):
        summary = study_rows("study_summary", "S06-OUT-OF-RANGE")[0]
        self.assertEqual((summary["outcome"], summary["coverage"], summary["eligible"]), (ranking.NO_SHORTLIST, screening.OUTSIDE, 0))
        self.assertTrue(summary["outcome_detail"].startswith("insufficient evidence"), summary["outcome_detail"])
        self.assertTrue(all(row["rank"] is None and row["delta_vs_reference_cu"] is None for row in study_rows("study_ranking", "S06-OUT-OF-RANGE")))

    def test_impossible_delivery_target_is_a_definite_failure(self):
        summary = study_rows("study_summary", "S08-IMPOSSIBLE-TARGET")[0]
        self.assertEqual((summary["outcome"], summary["eligible"], summary["flagged"], summary["rejected"]), (ranking.NO_SHORTLIST, 0, 0, 72))
        self.assertTrue(summary["outcome_detail"].startswith("definite failures"), summary["outcome_detail"])
        rows = study_rows("case_screening", "S08-IMPOSSIBLE-TARGET")
        self.assertTrue(all(row["reason_code"] == "delivery_shortfall" and row["shortfall_m3"] > 0 for row in rows))
        self.assertTrue(all(row["cu_per_m3"] is None and not row["delivery_met"] for row in study_rows("case_cost", "S08-IMPOSSIBLE-TARGET")))
        self.assertEqual(summary["lowest_cost_plan_id"], "")
        self.assertIsNone(summary["lowest_vs_reference_cu"])

    def test_planned_unavailability_is_an_input_that_removes_plans(self):
        cfg = shared()["cfg"]
        cases = study_cases("S09-PLANNED-OUTAGE")
        rows = by_plan("case_screening", "S09-PLANNED-OUTAGE")
        unavailable = sorted(plan for plan, row in rows.items() if row["reason_code"] == "pump_unit_unavailable")
        self.assertEqual(unavailable, sorted(plan for plan, ok in zip(cases.plan_ids, cases.available) if not ok))
        self.assertTrue(0 < len(unavailable) < len(cfg.plan_ids))
        winter, outage = study_rows("replay_profile", WINTER), study_rows("replay_profile", "S09-PLANNED-OUTAGE")
        key = lambda row: (row["plan_id"], row["interval_index"], row["segment_id"])      # noqa: E731
        theirs = {key(row): row["dp_kpa"] for row in outage}
        both = [row for row in winter if key(row) in theirs]
        self.assertTrue(both)
        for row in both:                                              # same conditions, same replay: the unavailability changes what is offered
            self.assertEqual(row["dp_kpa"], theirs[key(row)])

    def test_sparse_coverage_is_named(self):
        summary = study_rows("study_summary", "S07-SPARSE-WINTER")[0]
        self.assertEqual(summary["coverage"], screening.SPARSE)
        self.assertIn("training families", summary["coverage_note"])

    def test_study_criteria_are_illustrative_and_independent_of_the_model(self):
        criteria = records(shared()["store"], "ref_study_criterion")
        self.assertEqual(len(criteria), 3 * shared()["cfg"].n_segments)
        for row in criteria:
            self.assertRegex(row["note"], r"(?i)illustrative")
            self.assertRegex(row["note"], r"(?i)not an operating limit")
        text = (ROOT / "scenario_lab" / "config.py").read_text(encoding="utf-8") + (ROOT / "scenario_lab" / "screening.py").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"percentile\(|quantile\(")           # a criterion is written down, never derived from what a model produced


class Ranking(unittest.TestCase):
    def fake(self, drop, temperature, statuses=None, reasons=None):
        n = len(drop)
        zeros = np.zeros(n)
        return screening.Screen(list(statuses or ["eligible"] * n), reasons or [[] for _ in range(n)], ["in coverage"] * n, np.array(temperature, float), ["lower"] * n,
                                ["SEG-1"] * n, zeros.astype(int), ["inside"] * n, np.array(drop, float), ["SEG-1"] * n, zeros.astype(int), ["inside"] * n,
                                zeros, zeros, zeros, zeros, zeros), [f"P{i}" for i in range(n)]

    def test_order_of_input_does_not_change_the_ranking(self):
        cfg = shared()["cfg"]
        costs, drop, temperature = [100.0, 100.4, 103.0, 99.9, 120.0, 103.5], [120, 300, 150, 110, 500, 140], [2.0, 2.0, 2.0, 2.0, 2.0, 2.0]
        screen, plans = self.fake(drop, temperature)
        first = ranking.rank(cfg, screen, np.array(costs), plans, "P4")
        order = [5, 2, 0, 4, 1, 3]
        screen2, _ = self.fake([drop[i] for i in order], [temperature[i] for i in order])
        second = ranking.rank(cfg, screen2, np.array([costs[i] for i in order]), [plans[i] for i in order], "P4")
        self.assertEqual({plans[i]: (int(first.rank[i]), int(first.tie_group[i])) for i in range(6)},
                         {plans[order[i]]: (int(second.rank[i]), int(second.tie_group[i])) for i in range(6)})
        self.assertEqual([plans[i] for i in first.order], [plans[order[i]] for i in second.order])

    def test_near_ties_share_a_rank_and_a_stable_difference_does_not(self):
        cfg = shared()["cfg"]
        costs = [100.0, 100.4, 103.0, 99.9, 120.0]
        screen, plans = self.fake([120, 300, 150, 110, 500], [2.0] * 5)
        result = ranking.rank(cfg, screen, np.array(costs), plans, "P4")
        self.assertEqual([int(v) for v in result.rank], [1, 1, 2, 1, 3])
        self.assertEqual([plans[i] for i in result.order[:3]], ["P3", "P0", "P1"])           # a fixed order: by cost, then by name
        self.assertEqual(result.lowest, 3)
        self.assertEqual(sorted(result.tied_with_lowest), [0, 1])
        self.assertEqual(result.roles[3], ranking.ROLE_TIED)
        self.assertEqual(result.higher_margin, 4)                                               # outside the tie, with clearly more margin

    def test_a_higher_margin_alternative_names_what_it_gains_and_what_it_trades(self):
        cfg = shared()["cfg"]
        screen, plans = self.fake([200.0, 250.0, 400.0, 900.0], [3.0, 3.0, 2.2, 5.0])
        result = ranking.rank(cfg, screen, np.array([100.0, 103.0, 105.0, 120.0]), plans, "P0")
        self.assertEqual(result.higher_margin, 2)                     # P1 gains 50 kPa, less than the declared gain; P2 is the first that gains enough
        self.assertEqual([(q, round(v, 6), u) for q, v, u in result.margin_gained], [("dp_kpa", 200.0, "kPa")])
        self.assertEqual([(q, round(v, 6), u) for q, v, u in result.margin_traded], [("temperature_c", -0.8, "degC")])
        self.assertEqual(ranking.margin_text(result.margin_gained, result.margin_traded),
                         "gains 200 kPa of drop headroom; gives up 0.8 degC of temperature headroom")
        screen, plans = self.fake([200.0, 150.0], [1.0, 2.0])
        other = ranking.rank(cfg, screen, np.array([100.0, 104.0]), plans, "P0")
        self.assertEqual(ranking.margin_text(other.margin_gained, other.margin_traded), "gains 1.0 degC of temperature headroom; gives up 50 kPa of drop headroom")
        screen, plans = self.fake([200.0, 250.0], [1.0, 1.2])
        self.assertEqual(ranking.rank(cfg, screen, np.array([100.0, 104.0]), plans, "P0").higher_margin, -1)       # neither gain is clear

    def test_the_two_margins_are_never_combined(self):
        for name in ("screening.py", "ranking.py", "job_screen.py", "views.py"):
            text = (ROOT / "scenario_lab" / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"drop_headroom\w*\s*[-+*/]\s*\w*temperature_headroom|temperature_headroom\w*\s*[-+*/]\s*\w*drop_headroom", name)
            self.assertNotRegex(text, r"margin_in_bands|combined_margin|overall_margin|total_margin", name)
        for study in records(shared()["store"], "study_summary"):
            for text in (study["margin_gained"], study["margin_traded"]):
                for part in filter(None, text.split("; ")):
                    self.assertRegex(part, r"^\d+ kPa of drop headroom$|^\d+\.\d degC of temperature headroom$")

    def test_no_flagged_or_rejected_case_silently_wins(self):
        cfg = shared()["cfg"]
        screen, plans = self.fake([90.0, 300.0, -30.0], [2.0, 2.0, 2.0], ["flagged", "eligible", "rejected"], [["drop_touching"], [], ["drop_beyond"]])
        result = ranking.rank(cfg, screen, np.array([90.0, 100.0, 80.0]), plans, "P1")
        self.assertEqual([int(v) for v in result.rank], [0, 1, 0])
        self.assertEqual(result.lowest, 1)
        self.assertIn(0, [index for index, _ in result.queue])       # the cheaper flagged candidate is asked for, with its reason, and is not ranked
        for summary in records(shared()["store"], "study_summary"):
            status = {row["plan_id"]: row for row in study_rows("case_screening", summary["study_id"])}
            ranked = {row["plan_id"]: row for row in study_rows("study_ranking", summary["study_id"])}
            for name in ("lowest_cost_plan_id", "higher_margin_plan_id"):
                if summary[name]:
                    self.assertEqual(status[summary[name]]["status"], "eligible", (summary["study_id"], name))
            for plan, row in ranked.items():
                self.assertEqual(row["rank"] is not None, status[plan]["status"] == "eligible")
                if status[plan]["status"] != "eligible":
                    self.assertTrue(status[plan]["reason_text"])
                    self.assertNotRegex(row["shortlist_role"], r"lowest|higher margin")

    def test_the_near_tie_study_reports_a_tie(self):
        summary = study_rows("study_summary", "S05-NEAR-TIE")[0]
        ranked = by_plan("study_ranking", "S05-NEAR-TIE")
        tied = [ranked[summary["lowest_cost_plan_id"]]] + [ranked[plan] for plan in summary["tied_plan_ids"].split(";")]
        self.assertGreaterEqual(summary["tied_for_lowest"], 1)
        self.assertEqual(summary["tied_for_lowest"], len(tied) - 1)
        self.assertTrue(all("tied for lowest cost" in row["shortlist_role"] for row in tied))
        self.assertEqual({row["rank"] for row in tied}, {1})
        self.assertEqual(len({row["tie_group"] for row in tied}), 1)
        tolerance = shared()["cfg"].raw["screening"]["tie_tolerance_fraction"]
        costs = [row["total_variable_cost_cu"] for row in tied]
        self.assertLessEqual(max(costs), min(costs) * (1 + tolerance) + 0.01)

    def test_no_difference_against_a_reference_plan_that_is_not_eligible(self):
        seen = set()
        for summary in records(shared()["store"], "study_summary"):
            rows = study_rows("study_ranking", summary["study_id"])
            seen.add(summary["reference_status"])
            if summary["reference_status"] == "eligible":
                self.assertEqual(summary["delta_suppressed_reason"], "")
                self.assertTrue(any(row["delta_vs_reference_cu"] is not None for row in rows))
            else:
                self.assertTrue(summary["delta_suppressed_reason"])
                self.assertIsNone(summary["lowest_vs_reference_cu"])
                self.assertIsNone(summary["reference_cost_cu"])
                self.assertTrue(all(row["delta_vs_reference_cu"] is None for row in rows))
        self.assertTrue({"eligible", "rejected"} <= seen)               # the casebook holds both kinds of study

    def test_the_story_holds_without_a_winner_being_written_down(self):
        summer, winter = study_rows("study_summary", SUMMER)[0], study_rows("study_summary", WINTER)[0]
        self.assertEqual(summer["reference_status"], "eligible")
        self.assertEqual(winter["reference_status"], "rejected")
        self.assertEqual(winter["outcome"], ranking.SHORTLIST)
        self.assertTrue(winter["higher_margin_plan_id"] and winter["margin_gained"])
        self.assertGreater(winter["lowest_cost_cu"], summer["lowest_cost_cu"])
        sources = "".join(path.read_text(encoding="utf-8") for path in sorted((ROOT / "scenario_lab").glob("*.py")))
        for plan in {summer["lowest_cost_plan_id"], winter["lowest_cost_plan_id"], winter["higher_margin_plan_id"]}:
            self.assertNotIn(plan, sources)                              # the code names no plan: a winner comes out of the casebook


class Evidence(unittest.TestCase):
    def test_the_demonstrations_of_a_missing_and_a_mismatched_replay(self):
        demos = shared()["cfg"].raw["casebook"]["replay_anomalies"]
        self.assertEqual(sorted(entry["anomaly"] for entry in demos), ["interval_mismatch", "missing", "orientation_mismatch"])
        words = {"missing": None, "interval_mismatch": "not resampled", "orientation_mismatch": "never flipped"}
        for entry in demos:
            plan = "_".join(entry["plan"])
            proof, verdict = by_plan("case_evidence", entry["study_id"])[plan], by_plan("case_screening", entry["study_id"])[plan]
            expected = evidence.MISSING if entry["anomaly"] == "missing" else evidence.MISMATCHED
            self.assertEqual((proof["replay_status"], proof["evidence_level"], proof["replay_standing"]), (expected, evidence.SCREENED, ""))
            self.assertEqual(verdict["status"], "flagged")
            self.assertIn("replay_missing" if expected == evidence.MISSING else "replay_mismatched", verdict["all_reason_codes"])
            if words[entry["anomaly"]]:
                self.assertIn(words[entry["anomaly"]], proof["note"])
            self.assertNotIn(plan, {row["plan_id"] for row in study_rows("replay_profile", entry["study_id"])})       # nothing was compared

    def test_nothing_is_called_solver_checked_or_engineer_reviewed(self):
        rows = records(shared()["store"], "case_evidence")
        version = shared()["summary"]["screen"]["model_version_id"]
        self.assertEqual({row["evidence_level"] for row in rows}, {evidence.SCREENED, evidence.REFERENCE_CHECKED})
        self.assertEqual({row["solver_check"] for row in rows} | {row["engineer_review"] for row in rows}, {evidence.NOT_PERFORMED})
        for row in rows:
            self.assertEqual(row["screened_by"], f"{job_screen.ESTIMATOR} {version}")           # screened names its estimator and version
            self.assertEqual(row["evidence_level"] == evidence.REFERENCE_CHECKED, row["replay_status"] == evidence.MATCHED)
            if row["replay_status"] == evidence.MATCHED:
                self.assertEqual(row["replay_source_type"], physics.SOURCE_TYPE)

    def test_what_a_replay_says_reaches_the_status(self):
        verdicts = {(r["study_id"], r["plan_id"]): r for r in records(shared()["store"], "case_screening")}
        outcomes = set()
        for row in records(shared()["store"], "case_evidence"):
            verdict = verdicts[(row["study_id"], row["plan_id"])]
            if row["replay_status"] != evidence.MATCHED:
                continue
            outcomes.add((verdict["screened_status"], row["replay_standing"]))
            if row["replay_standing"] == screening.BEYOND:
                self.assertEqual(verdict["status"], "rejected")
            elif row["replay_standing"] == screening.TOUCHING:
                self.assertNotEqual(verdict["status"], "eligible")
            else:
                self.assertEqual(verdict["status"], verdict["screened_status"])            # inside clears nothing and condemns nothing
        self.assertIn(("flagged", screening.BEYOND), outcomes)
        self.assertIn(("eligible", screening.INSIDE), outcomes)


class FileContracts(unittest.TestCase):
    FIXTURES = ROOT / "data" / "fixtures"

    def test_without_a_path_both_are_unavailable_and_nothing_blocks(self):
        rows = {row["adapter"]: row for row in records(shared()["store"], "adapter_status")}
        self.assertEqual(sorted(rows), [adapters.MODEL_PREDICTIONS, adapters.REFERENCE_EXPORT])
        self.assertEqual({row["status"] for row in rows.values()}, {adapters.UNAVAILABLE})
        self.assertEqual({row["contract"] for row in rows.values()}, {"scenario-lab-reference-export/2", "scenario-lab-model-predictions/2"})
        self.assertEqual(shared()["summary"]["screen"]["failed_checks"], [])

    def test_five_unknowns_for_each_import_and_a_file_changes_none(self):
        rows = records(shared()["store"], "import_unknown")
        self.assertEqual(len(rows), 10)
        self.assertEqual({row["status"] for row in rows}, {"unknown"})
        for adapter in (adapters.REFERENCE_EXPORT, adapters.MODEL_PREDICTIONS):
            self.assertEqual([row["unknown"] for row in rows if row["adapter"] == adapter], ["permission", "licensing", "execution", "interface", "data_handling"])
        self.assertTrue(all("grants none" in row["note"] for row in rows))
        self.assertRegex(dict(adapters.UNKNOWNS)["interface"], r"no API and no automation is assumed")
        for word in ("batch", "parallel", "cloud"):
            self.assertIn(word, dict(adapters.UNKNOWNS)["licensing"])

    def test_fixtures_are_the_ones_the_tool_writes(self):
        before = {path.name: content_hash(path) for path in self.FIXTURES.glob("*.csv")}
        self.assertEqual(sorted(before), ["invented_offline_observations.csv", "model_predictions.csv", "reference_export.csv"])
        with tempfile.TemporaryDirectory() as folder:
            copy_root = Path(folder) / "lab"
            shutil.copytree(ROOT, copy_root, ignore=shutil.ignore_patterns("out", ".git", "__pycache__", ".deploy"))
            subprocess.run([sys.executable, str(copy_root / "tools" / "make_fixtures.py")], check=True, capture_output=True)
            after = {path.name: content_hash(path) for path in (copy_root / "data" / "fixtures").glob("*.csv")}
        self.assertEqual(before, after)

    def test_reading_with_invented_fixtures(self):
        cfg = shared()["cfg"]
        known = {study["study_id"] for study in shared()["book"].studies}
        path = self.FIXTURES / "reference_export.csv"
        before = file_hash(path)
        loaded = adapters.read(cfg, adapters.REFERENCE_EXPORT, str(path), known)
        self.assertEqual(file_hash(path), before)                                  # read-only
        self.assertEqual(loaded.status, adapters.LOADED)
        self.assertEqual(sorted(plan for _, plan in loaded.replays), ["PM-A_DRA-2_DP-FLAT", "PM-A_DRA-3_DP-FLAT", "PM-B_DRA-2_DP-FLAT", "PM-B_DRA-3_DP-FLAT"])
        self.assertEqual(loaded.rows_rejected, cfg.n_intervals * cfg.n_segments)   # the study that is not in the casebook
        self.assertIn("not in the casebook", loaded.detail)
        self.assertTrue(all(replay.source_type.endswith(adapters.SUPPLIED) for replay in loaded.replays.values()))
        family = shared()["book"].family("FS-WINTER")
        why = {plan: evidence.mismatch(cfg, replay, evidence.case_key(cfg, family, plan)) for (_, plan), replay in loaded.replays.items()}
        self.assertEqual(why["PM-A_DRA-2_DP-FLAT"], "")
        self.assertIn("never converted", why["PM-A_DRA-3_DP-FLAT"])
        self.assertIn("never flipped", why["PM-B_DRA-2_DP-FLAT"])
        self.assertIn("other assumptions", why["PM-B_DRA-3_DP-FLAT"])
        # one contract is never read as the other
        self.assertEqual(adapters.read(cfg, adapters.MODEL_PREDICTIONS, str(path), known).status, adapters.REJECTED)
        self.assertEqual(adapters.read(cfg, adapters.REFERENCE_EXPORT, str(self.FIXTURES / "model_predictions.csv"), known).status, adapters.REJECTED)
        self.assertEqual(adapters.read(cfg, adapters.REFERENCE_EXPORT, str(self.FIXTURES / "README.md"), known).status, adapters.REJECTED)
        self.assertEqual(adapters.read(cfg, adapters.REFERENCE_EXPORT, str(self.FIXTURES / "nothing.csv"), known).status, adapters.REJECTED)

    def test_a_run_with_supplied_files(self):
        raw = copy.deepcopy(shared()["cfg"].raw)
        raw["adapters"] = {"reference_export_path": str(self.FIXTURES / "reference_export.csv"),
                           "model_predictions_path": str(self.FIXTURES / "model_predictions.csv")}
        hashes = {path.name: file_hash(path) for path in self.FIXTURES.glob("*.csv")}
        with tempfile.TemporaryDirectory() as folder:
            target = store.LocalStore(folder)
            summary = jobs.run_all(config.from_dict(raw), target)
            self.assertEqual(summary["screen"]["failed_checks"], [])
            proof = {row["plan_id"]: row for row in records(target, "case_evidence") if row["study_id"] == WINTER}
            verdict = {row["plan_id"]: row for row in records(target, "case_screening") if row["study_id"] == WINTER}
            supplied, wrong_unit = proof["PM-A_DRA-2_DP-FLAT"], proof["PM-A_DRA-3_DP-FLAT"]
            self.assertEqual((supplied["replay_status"], supplied["replay_source_type"]), (evidence.MATCHED, "invented_reference_fixture (supplied file)"))
            self.assertEqual((wrong_unit["replay_status"], wrong_unit["evidence_level"]), (evidence.MISMATCHED, evidence.SCREENED))
            self.assertEqual(verdict["PM-A_DRA-3_DP-FLAT"]["status"], "flagged")               # an expected replay that does not match flags the case
            self.assertEqual({row["solver_check"] for row in proof.values()}, {evidence.NOT_PERFORMED})          # a supplied file is not a solver check
            metric = {row["metric"]: row["value"] for row in records(target, "agreement_metric") if row["scope"] == job_screen.SUPPLIED_MODEL}
            self.assertEqual((metric["candidates supplied"], metric["candidates comparable"], metric["candidates not comparable"], metric["cleared by the screen"]),
                             (3, 2, 1, 0))
            self.assertEqual({row["status"] for row in records(target, "import_unknown")}, {"unknown"})         # a file contract grants none of them
        self.assertEqual(hashes, {path.name: file_hash(path) for path in self.FIXTURES.glob("*.csv")})      # the supplied files are untouched


class Contracts(unittest.TestCase):
    def test_every_table_of_the_run_follows_its_contract(self):
        target = shared()["store"]
        for name, entry in contracts.TABLES.items():
            if entry.job == contracts.THERMAL:
                continue
            columns = target.read(name)
            self.assertEqual(list(columns), entry.names, name)
            for column in entry.columns:
                for value in columns[column.name][:200]:
                    if value is None:
                        continue
                    expected = {"string": str, "int": int, "double": float, "boolean": bool}[column.type]
                    self.assertIsInstance(value, expected, f"{name}.{column.name}")

    def test_every_table_says_its_grain_and_its_evidence_class(self):
        for name, entry in contracts.TABLES.items():
            self.assertTrue(entry.grain, name)
            self.assertTrue(entry.evidence_class, name)
            self.assertTrue(entry.key, name)
        self.assertIn("invented", contracts.TABLES["thermal_observation"].evidence_class.lower())
        self.assertNotEqual(contracts.TABLES["case_profile_prediction"].evidence_class, contracts.TABLES["replay_profile"].evidence_class)

    def test_the_store_refuses_what_the_contract_does_not_allow(self):
        with tempfile.TemporaryDirectory() as folder:
            target = store.LocalStore(folder)
            good = {"price_id": ["DRA"], "item": ["x"], "value": [1.0], "unit": ["CU/L"]}
            self.assertEqual(target.write("ref_price", good), 1)
            with self.assertRaises(KeyError):
                target.write("not_a_table", good)
            with self.assertRaises(store.StoreError):
                target.write("ref_price", {**good, "extra": [1]})
            with self.assertRaises(store.StoreError):
                target.write("ref_price", {key: values * 2 for key, values in good.items()})       # the key repeats
            with self.assertRaises(store.StoreError):
                target.write("ref_price", {**good, "value": [1.0, 2.0]})
            target.write("ref_price", {**good, "value": [float("nan")]})
            self.assertIsNone(target.read("ref_price")["value"][0])                                 # never NaN in a table
            self.assertTrue(target.drop("ref_price"))
            self.assertFalse(target.has("ref_price"))
            self.assertFalse(target.drop("ref_price"))

    def test_the_four_jobs_are_named_with_their_place(self):
        rows = records(shared()["store"], "ref_study_function")
        self.assertEqual(len(rows), 4)
        place = {row["job"]: row["place"] for row in rows}
        self.assertEqual(place["Steady-state idea comparison"], "the lab")
        self.assertEqual(place["Specialist detailed transient studies"], "outside")
        self.assertIn("optional", place["Recurring thermal calibration against observations"])
        text = " ".join(row["in_this_lab"] for row in rows)
        for phrase in ("Never field validation", "No batch is scheduled", "no live operation is simulated"):
            self.assertIn(phrase, text)

    def test_metrics_are_complete_and_say_how_they_weigh(self):
        rows = records(shared()["store"], "model_metric")
        self.assertEqual({row["quantity"] for row in rows}, {"dp_kpa", "temperature_c"})
        self.assertEqual({(row["quantity"], row["unit"]) for row in rows}, {("dp_kpa", "kPa"), ("temperature_c", "degC")})
        for row in rows:
            for name in ("mae", "rmse", "p95_abs_error", "max_abs_error", "bias", "families", "cases", "profile_rows"):
                self.assertIsNotNone(row[name], name)
            self.assertLessEqual(row["mae"], row["rmse"] + 1e-12)
            self.assertLessEqual(row["rmse"], row["max_abs_error"] + 1e-12)
            self.assertLessEqual(abs(row["bias"]), row["mae"] + 1e-12)
            self.assertTrue(row["weighting"])
            self.assertIn(row["split"], ("test", "challenge"))          # the challenge partition is reported apart
        best = {(row["estimator"], row["quantity"]): row["mae"] for row in rows if row["split"] == "test" and row["slice_type"] == "overall"}
        for quantity in ("dp_kpa", "temperature_c"):
            self.assertLess(best[("surrogate", quantity)], best[("baseline", quantity)])

    def test_residual_is_prediction_minus_reference(self):
        cfg, book = shared()["cfg"], shared()["book"]
        model = job_train.load(shared()["store"])[models.SURROGATE]
        cases = book.cases(splits={"test"})
        residual = model.predict(features.build(cfg, cases)[0]) - features.targets(cfg, physics.reference(cfg, cases))
        columns = [number for number, (_, quantity) in enumerate(features.channels(cfg)) if quantity == "dp_kpa"]
        stored = next(row for row in records(shared()["store"], "model_metric") if row["estimator"] == "surrogate" and row["split"] == "test"
                      and row["slice_type"] == "overall" and row["quantity"] == "dp_kpa")
        self.assertAlmostEqual(float(residual[:, columns].mean()), stored["bias"], places=4)       # the stored profiles are rounded
        self.assertAlmostEqual(float(np.abs(residual[:, columns]).mean()), stored["mae"], places=4)
        self.assertLess(stored["bias"], 0)                                                          # and the sign is the sign of that difference


class Timing(unittest.TestCase):
    def test_the_stages_say_what_was_timed_and_what_was_not(self):
        rows = records(shared()["store"], "timing_stage")
        self.assertEqual([row["stage_order"] for row in rows], [1, 2, 3, 4, 5])
        setup, screening_stage, computed, people, signoff = rows
        for row in rows:
            self.assertTrue(row["start_event"] and row["stop_event"] and row["basis"])
            self.assertEqual(row["human_work_observed"], "no")
        for row in (setup, screening_stage, computed):
            self.assertEqual(row["status"], job_screen.MEASURED)
            self.assertIn("computation only", row["status"])
            self.assertGreater(row["seconds"], 0)
        for row in (people, signoff):
            self.assertEqual(row["status"], job_screen.NOT_MEASURED)
            self.assertIsNone(row["seconds"])                             # no time is assumed for work that nobody observed
            self.assertIsNone(row["seconds_per_unit"])
        self.assertEqual((screening_stage["batch_size"], screening_stage["batch_unit"]), (648, "candidate case"))
        self.assertAlmostEqual(screening_stage["seconds_per_unit"], screening_stage["seconds"] / 648, places=6)
        self.assertIn("signoff", signoff["stage"])
        self.assertRegex(signoff["note"], r"not a signoff")

    def test_measured_times_are_kept_out_of_what_is_reproducible(self):
        for name in ("run_timing", "timing_stage", "study_summary"):
            self.assertNotIn(name, verify.reproducible_tables())
        self.assertEqual({row["timing_label"] for row in records(shared()["store"], "run_timing")}, {job_screen.MEASURED})
        self.assertEqual({row["timing_label"] for row in records(shared()["store"], "study_summary")}, {job_screen.MEASURED})


class ThermalIllustration(unittest.TestCase):
    def test_it_is_off_by_default_and_the_lab_does_not_need_it(self):
        self.assertFalse(shared()["cfg"].raw["thermal_illustration"]["enabled"])
        for name in verify.THERMAL_TABLES:
            self.assertFalse(shared()["store"].has(name), name)
            self.assertNotIn(name, verify.measures(shared()["store"])["rows"])
            self.assertNotIn(name, verify.reproducible_tables())

    def test_it_adjusts_on_calibration_families_and_replays_on_the_others(self):
        cfg = shared()["cfg"]
        label = cfg.raw["thermal_illustration"]["label"]
        self.assertEqual(label, "invented offline observation \u2014 not field data")
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(shared()["folder"] / "tables", Path(folder) / "tables")
            target = store.LocalStore(folder)
            before = {name: file_hash(Path(folder) / "tables" / f"{name}.csv") for name in verify.reproducible_tables()}
            measures = verify.measures(target)
            fixture = thermal.default_path()
            fixture_hash = file_hash(fixture)
            summary = thermal.run(cfg, target)
            self.assertEqual(file_hash(fixture), fixture_hash)                                # read from disk, for reading only
            self.assertEqual(before, {name: file_hash(Path(folder) / "tables" / f"{name}.csv") for name in verify.reproducible_tables()})
            self.assertEqual(verify.compare(measures, verify.measures(target)), [])            # no model, status, rank or evidence moved
            self.assertEqual(summary["families"], {"calibration": 4, "replay": 4})
            self.assertAlmostEqual(summary["fitted_value"], cfg.raw["thermal_illustration"]["invention"]["heat_exchange_factor"], delta=0.1)
            self.assertLess(summary["replay_rmse_c"][1], 0.5 * summary["replay_rmse_c"][0])
            for name in verify.THERMAL_TABLES:
                self.assertEqual({row["label"] for row in records(target, name)}, {label}, name)
            families = {row["observation_family_id"]: row["role"] for row in records(target, "thermal_family")}
            self.assertEqual(sorted(set(families.values())), ["calibration", "replay"])
            self.assertEqual(records(target, "thermal_adjustment")[0]["calibration_families"], 4)
            self.assertFalse(set(families) & {row["family_id"] for row in records(target, "scenario_family")})       # none takes part in the casebook
            expected = json.loads((ROOT / "fabric" / "expected-measures.json").read_text(encoding="utf-8"))
            self.assertEqual(verify.compare(expected["thermal"], verify.thermal_measures(target)), [])

    def test_only_a_file_that_says_it_is_invented_is_read(self):
        cfg = shared()["cfg"]
        text = thermal.default_path().read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as folder:
            for name, changed in (("relabelled.csv", text.replace("not field data", "field data", 1)), ("headless.csv", text.split("\n", 1)[1]),
                                  ("short.csv", "\n".join(text.split("\n")[:50]) + "\n")):
                path = Path(folder) / name
                path.write_text(changed, encoding="utf-8", newline="\n")
                with self.assertRaises(thermal.ThermalError):
                    thermal.run(cfg, store.LocalStore(Path(folder) / "out"), path)
            self.assertFalse((Path(folder) / "out").exists())                                  # a refused file writes nothing
            with self.assertRaises(thermal.ThermalError):
                thermal.read(cfg, Path(folder) / "nothing.csv")

    def test_nothing_else_in_the_lab_reads_the_illustration(self):
        for path in sorted((ROOT / "scenario_lab").glob("*.py")):
            text = path.read_text(encoding="utf-8")
            if path.name not in ("thermal.py", "views.py", "verify.py", "contracts.py", "physics.py"):
                self.assertNotRegex(text, r"(?i)thermal", path.name)        # the casebook, the models, the screen, the ranking, the evidence: none knows of it
            if path.name != "thermal.py":
                self.assertNotRegex(text, r"import thermal|from \.thermal|heat_exchange_factor=(?!heat_exchange_factor)|ground_offset_c=(?!ground_offset_c)", path.name)
        text = (ROOT / "scenario_lab" / "thermal.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"\.open\(([^)]*)\)", text), ['"r", newline="", encoding="utf-8"'])


class Boundaries(unittest.TestCase):
    """No control path, no network, nothing written outside the output folder."""
    SOURCES = sorted((ROOT / "scenario_lab").glob("*.py")) + [ROOT / "lab.py"]
    ASSETS = sorted((ROOT / "scenario_lab" / "assets").glob("*"))

    def test_the_lab_imports_nothing_that_reaches_out(self):
        banned = re.compile(r"^\s*(import|from)\s+(socket|requests|urllib|http|ftplib|smtplib|subprocess|paramiko|pymodbus|opcua|asyncua|serial|azure|pyodbc)\b", re.M)
        for path in self.SOURCES:
            self.assertIsNone(banned.search(path.read_text(encoding="utf-8")), path.name)
        scripts = sorted((ROOT / "scenario_lab" / "assets").glob("*.js"))
        self.assertEqual([path.name for path in scripts], ["line.js", "view.js"])
        for path in scripts:
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bfetch\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon|navigator\.|import\(", path.name)

    def test_no_word_of_a_control_path(self):
        banned = re.compile(r"\b(setpoint|set_point|write_tag|send_command|actuat\w*|start_pump|stop_pump|open_valve|close_valve|dispatch_order|write[-_ ]?back)\b", re.I)
        for path in self.SOURCES + self.ASSETS:
            found = banned.findall(path.read_text(encoding="utf-8"))
            allowed = {"setpoint"} if path.name == "contracts.py" else set()        # the contract says what the tables are not
            self.assertFalse({word.lower() for word in found} - allowed, f"{path.name}: {found}")

    def test_a_pressure_is_only_ever_a_difference(self):
        """An absolute or gauge pressure is named only where a sentence says that there is none."""
        names = re.compile(r"kpag|psig|suction_|discharge_|_gauge|gauge_|absolute_pressure", re.I)
        words = re.compile(r"\bgauge\b|\babsolute\b[^.]{0,30}\bpressure", re.I)
        denial = re.compile(r"\b(no|not|never|cannot|nothing|neither|nor)\b", re.I)
        for path in self.SOURCES + self.ASSETS + [ROOT / "config" / "lab.json", ROOT / "tools" / "make_fixtures.py"]:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(names.search(text), path.name)
            for line in text.splitlines():
                if words.search(line):
                    self.assertTrue(denial.search(line), f"{path.name}: {line.strip()[:120]}")

    def test_readers_only_open_files_for_reading(self):
        text = (ROOT / "scenario_lab" / "adapters.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"\.open\(([^)]*)\)", text), ['"r", newline="", encoding="utf-8"'])
        self.assertNotIn("write", text.replace("never written", ""))

    def test_a_run_writes_only_under_its_output_folder(self):
        watched = [ROOT / "config" / "lab.json"] + sorted((ROOT / "data" / "fixtures").glob("*")) + sorted((ROOT / "scenario_lab").glob("*.py"))
        before = {path: file_hash(path) for path in watched}
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([sys.executable, str(ROOT / "lab.py"), "run", "--out", folder], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("Verified", done.stdout)
            self.assertIn("Internal working material", done.stdout)
            self.assertEqual(sorted(path.name for path in Path(folder).iterdir()), ["exports", "files", "tables", "views"])
            self.assertEqual(sorted(path.name for path in (Path(folder) / "views").iterdir()), ["engineering.html", "line.html", "planner.html"])
            self.assertFalse([path.name for path in (Path(folder) / "tables").glob("thermal_*")])           # off by default
            story = subprocess.run([sys.executable, str(ROOT / "lab.py"), "story", "--out", folder], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(story.returncode, 0, story.stderr)
            for needed in (views.FINANCE_LINE, views.ENGINEERING_LINE, "Solver-checked: not performed", "Engineer-reviewed: not performed",
                           "with the people in it: not measured", "engineering signoff: not measured", "review-packet-" + WINTER + ".md",
                           "On the line view, as it opens", "kPa, beyond", "degC, band reaches the edge"):
                self.assertIn(needed, story.stdout)
            tables = {path.name: file_hash(path) for path in (Path(folder) / "tables").glob("*.csv")}
            extra = subprocess.run([sys.executable, str(ROOT / "lab.py"), "thermal", "--out", folder], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(extra.returncode, 0, extra.stdout + extra.stderr)
            self.assertIn("not field data", extra.stdout)
            after = {path.name: file_hash(path) for path in (Path(folder) / "tables").glob("*.csv")}
            self.assertEqual(sorted(set(after) - set(tables)), sorted(f"{name}.csv" for name in verify.THERMAL_TABLES))
            self.assertEqual(tables, {name: value for name, value in after.items() if name in tables})       # and nothing else moved
            again = subprocess.run([sys.executable, str(ROOT / "lab.py"), "verify", "--out", folder], capture_output=True, text=True, encoding="utf-8")
            self.assertIn("and the optional thermal illustration", again.stdout)
        self.assertEqual(before, {path: file_hash(path) for path in watched})

    def test_the_two_speaking_lines_are_the_agreed_ones(self):
        self.assertEqual(views.FINANCE_LINE, "This is modeled energy and chemical spend, not booked savings.")
        self.assertEqual(views.ENGINEERING_LINE, "A band reaching a study edge is a reason for review, not a clearance to operate.")

    def test_the_companion_repository_holds_nothing_of_the_wind_farm_demo(self):
        """Nothing of the other demo's workload is here. The line view draws this lab's own invented line in three
        dimensions from this lab's own tables; it is not a scene carried over, so a drawing as such is not what is
        kept out."""
        words = re.compile(r"turbine|nacelle|wind[ _-]?farm|windfarm|compressor|wind[ _-]?(?:speed|forecast)|fault[ _-]?alert|simulator command", re.I)
        for path in self.SOURCES + self.ASSETS + [ROOT / "config" / "lab.json"]:
            found = set(match.lower() for match in words.findall(path.read_text(encoding="utf-8")))
            self.assertFalse(found - ({"compressor"} if path.name == "contracts.py" else set()), f"{path.name}: {found}")

    def test_nothing_promises_savings_or_a_faster_signoff(self):
        promise = re.compile(r"(?i)\b(ROI|payback|will save|guarantee[sd]?|faster signoff|booked savings|cost savings)\b")
        denial = re.compile(r"(?i)\b(no|not|never|nothing)\b")
        for path in self.SOURCES + self.ASSETS:
            for line in path.read_text(encoding="utf-8").splitlines():
                if promise.search(line):
                    self.assertTrue(denial.search(line), f"{path.name}: {line.strip()[:120]}")

    def test_clean_refuses_a_folder_outside_the_repository(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "keep.txt").write_text("x", encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "lab.py"), "clean", "--out", folder], capture_output=True, text=True)
            self.assertEqual(done.returncode, 2)
            self.assertTrue((Path(folder) / "keep.txt").exists())


class Views(unittest.TestCase):
    def built(self, folder: str, with_thermal: bool = False):
        if not with_thermal:
            return views.build(shared()["cfg"], shared()["store"], folder), shared()["store"]
        shutil.copytree(shared()["folder"] / "tables", Path(folder) / "tables")
        target = store.LocalStore(folder)
        thermal.run(shared()["cfg"], target)
        return views.build(shared()["cfg"], target, folder), target

    @staticmethod
    def data_of(path: str) -> dict:
        text = Path(path).read_text(encoding="utf-8")
        return json.loads(re.search(r'<script id="lab-data" type="application/json">(.*?)</script>', text, re.S).group(1).replace("<\\/", "</"))

    def test_pages_are_self_contained_and_say_what_they_are(self):
        with tempfile.TemporaryDirectory() as folder:
            made, _ = self.built(folder)
            self.assertEqual(list(made["pages"]), ["planner", "engineering", "line"])
            for page, path in made["pages"].items():
                text = Path(path).read_text(encoding="utf-8")
                self.assertNotRegex(text, r"(src|href)=\"https?://", page)
                self.assertNotRegex(text, r"@import|url\(", page)
                self.assertIn('id="lab-data"', text)
                for other in made["pages"]:                                                      # each page leads to the two others
                    self.assertEqual(f'href="{other}.html"' in text, other != page, f"{page} to {other}")
                data = self.data_of(path)
                self.assertIn("invented", data["meta"]["notice"].lower())
                self.assertIn("Internal working material", data["meta"]["internal"])
                self.assertRegex(data["meta"]["internal"], r"not an authorization to publish or share it, to connect it to a tenant or to operate equipment")
                self.assertEqual(data["ladder"]["replay_sources"], [physics.SOURCE_TYPE])
                self.assertEqual((data["meta"]["finance_line"], data["meta"]["engineering_line"]), (views.FINANCE_LINE, views.ENGINEERING_LINE))
                if page == "line":                                                               # the line view holds what it draws: see LineView
                    continue
                self.assertIsNone(data["thermal"])                                               # the illustration was not run: no section
                self.assertEqual(len(data["timing_stages"]), 5)
                self.assertEqual(len(data["scope"]), 4)
                self.assertEqual(len(data["unknowns"]), 10)

    def test_a_review_packet_has_its_five_parts_and_decides_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            made, _ = self.built(folder)
            studies = shared()["book"].studies
            self.assertEqual(len(made["exports"]), 3 * len(studies))
            for study in studies:
                packet = (Path(folder) / "exports" / f"review-packet-{study['study_id']}.md").read_text(encoding="utf-8")
                for heading in ("## The brief held fixed", "## Shortlist", "## Exclusions", "## Evidence", "## Open questions"):
                    self.assertIn(heading, packet, study["study_id"])
                self.assertIn("- Assumptions:", packet)
                self.assertIn("Solver-checked: not performed", packet)
                self.assertIn("Engineer-reviewed: not performed", packet)
                self.assertIn("Internal working material", packet)
                self.assertIn("not a recommendation to operate, not a human review and not a signoff", packet)
                self.assertNotRegex(packet, r"-0\.0\b|\+0 CU")
            winter = (Path(folder) / "exports" / f"review-packet-{WINTER}.md").read_text(encoding="utf-8")
            summary = study_rows("study_summary", WINTER)[0]
            self.assertIn(f"Lowest-cost eligible plan: {summary['lowest_cost_plan_id']}", winter)
            self.assertIn(f"gains {summary['margin_gained']}", winter)
            self.assertIn("No cost difference against the reference plan is shown", winter)
            self.assertEqual(winter.count("\n- **"), len({row["reason_text"] for row in study_rows("case_screening", WINTER) if row["status"] == "rejected"}))
            exclusions = (Path(folder) / "exports" / f"exclusions-{WINTER}.csv").read_text(encoding="utf-8").strip().split("\n")
            self.assertEqual(len(exclusions) - 1, summary["flagged"] + summary["rejected"])           # every excluded candidate, with its reason
            none = (Path(folder) / "exports" / "review-packet-S08-IMPOSSIBLE-TARGET.md").read_text(encoding="utf-8")
            self.assertIn("**No feasible shortlist.** Definite failures", none)
            shortlist = (Path(folder) / "exports" / f"shortlist-{WINTER}.csv").read_text(encoding="utf-8")
            self.assertIn("not performed", shortlist)
            self.assertIn("no status authorizes an operation", shortlist)

    def test_one_case_reads_the_same_in_the_tables_the_views_the_exports_and_the_expected_measures(self):
        """Signs, units, cost totals, margins, timing labels, ranks and evidence of the same cases, traced through
        every place that shows them."""
        expected = json.loads((ROOT / "fabric" / "expected-measures.json").read_text(encoding="utf-8"))["measures"]
        with tempfile.TemporaryDirectory() as folder:
            made, target = self.built(folder)
            data = self.data_of(made["pages"]["planner"])
            self.assertEqual(data["studies"], self.data_of(made["pages"]["engineering"])["studies"])            # both pages hold the same facts
            for study_id in (SUMMER, WINTER):
                summary = study_rows("study_summary", study_id)[0]
                shown = next(study for study in data["studies"] if study["study_id"] == study_id)
                measured = expected["studies"][study_id]
                packet = (Path(folder) / "exports" / f"review-packet-{study_id}.md").read_text(encoding="utf-8")
                with (Path(folder) / "exports" / f"shortlist-{study_id}.csv").open(newline="", encoding="utf-8") as handle:
                    exported = {row["plan_id"]: row for row in csv.DictReader(handle)}
                for key in ("eligible", "flagged", "rejected", "lowest_cost_plan_id", "higher_margin_plan_id", "margin_gained", "margin_traded", "reference_status"):
                    self.assertEqual(summary[key], shown[key], f"{study_id} {key}: table and view")
                    self.assertEqual(summary[key], measured[key], f"{study_id} {key}: table and expected measures")
                self.assertAlmostEqual(summary["lowest_cost_cu"], measured["lowest_cost_cu"], places=2)
                self.assertIn(f"{summary['eligible']} eligible, {summary['flagged']} flagged, {summary['rejected']} rejected", packet)
                ranking, cost = by_plan("study_ranking", study_id), by_plan("case_cost", study_id)
                screening, evidence = by_plan("case_screening", study_id), by_plan("case_evidence", study_id)
                candidates = {row["plan_id"]: row for row in data["candidates"][study_id]}
                for plan in (summary["lowest_cost_plan_id"], summary["higher_margin_plan_id"]):
                    row, out, view = ranking[plan], exported[plan], candidates[plan]
                    total = cost[plan]["electricity_cu"] + cost[plan]["dra_cu"]
                    # cost totals: the ledger's two parts, the ranking, the view, the export and the packet
                    self.assertAlmostEqual(total, row["total_variable_cost_cu"], places=2)
                    self.assertAlmostEqual(view["total_variable_cost_cu"], row["total_variable_cost_cu"], places=2)
                    self.assertAlmostEqual(float(out["total_variable_cost_cu"]), row["total_variable_cost_cu"], places=2)
                    self.assertIn(f"| {plan} | {row['status']} |", packet)
                    self.assertIn(f"| {row['total_variable_cost_cu']:,.0f} |", packet)
                    self.assertAlmostEqual(float(out["electricity_kwh"]), cost[plan]["electricity_kwh"], delta=0.5)
                    self.assertAlmostEqual(float(out["dra_litres"]), cost[plan]["dra_litres"], delta=0.5)
                    # ranks, roles and status
                    self.assertEqual((view["rank"], view["shortlist_role"], view["status"]), (row["rank"], row["shortlist_role"], row["status"]))
                    self.assertEqual((int(out["rank"]), out["shortlist_role"], out["status"]), (row["rank"], row["shortlist_role"], row["status"]))
                    self.assertEqual(row["status"], "eligible")
                    # margins: each headroom with its own unit, its own segment and its sign
                    self.assertAlmostEqual(view["drop_headroom_kpa"], screening[plan]["drop_headroom_kpa"])
                    self.assertAlmostEqual(view["temperature_headroom_c"], screening[plan]["temperature_headroom_c"])
                    self.assertEqual(out["drop_segment"], screening[plan]["drop_segment_id"])
                    self.assertEqual(out["temperature_segment"], screening[plan]["temperature_segment_id"])
                    self.assertGreater(screening[plan]["drop_headroom_kpa"], 0)
                    self.assertIn(f"| +{screening[plan]['drop_headroom_kpa']:,.0f} on {screening[plan]['drop_segment_id']} |", packet)
                    self.assertIn(f"| +{screening[plan]['temperature_headroom_c']:.1f} to the {screening[plan]['temperature_edge']} edge on "
                                  f"{screening[plan]['temperature_segment_id']} |", packet)
                    # evidence
                    self.assertEqual(view["evidence_level"], evidence[plan]["evidence_level"])
                    self.assertEqual(out["evidence_level"], evidence[plan]["evidence_level"])
                    self.assertEqual((out["solver_check"], out["engineer_review"]), ("not performed", "not performed"))
                    self.assertEqual((evidence[plan]["solver_check"], evidence[plan]["engineer_review"]), ("not performed", "not performed"))
                # the sign of a difference against the reference plan, and its absence
                lowest = summary["lowest_cost_plan_id"]
                if summary["reference_status"] == "eligible":
                    delta = ranking[lowest]["delta_vs_reference_cu"]
                    self.assertLess(delta, 0)
                    self.assertAlmostEqual(delta, ranking[lowest]["total_variable_cost_cu"] - ranking[summary["reference_plan_id"]]["total_variable_cost_cu"], places=2)
                    self.assertAlmostEqual(delta, measured["lowest_vs_reference_cu"], places=2)
                    self.assertAlmostEqual(float(exported[lowest]["delta_vs_reference_cu"]), delta, places=2)
                    self.assertIn(f"against the reference plan: {delta:,.0f} CU", packet)
                else:
                    self.assertTrue(all(row["delta_vs_reference_cu"] is None for row in ranking.values()))
                    self.assertTrue(all(row["delta_vs_reference_cu"] is None for row in candidates.values()))
                    self.assertTrue(all(row["delta_vs_reference_cu"] == "" for row in exported.values()))
                    self.assertIsNone(measured["lowest_vs_reference_cu"])
                    self.assertIn("No cost difference against the reference plan is shown", packet)
            # timing labels: the same five stages, with the same status, in the table and on the page
            stages = records(target, "timing_stage")
            self.assertEqual([(row["stage"], row["status"], row["human_work_observed"]) for row in stages],
                             [(row["stage"], row["status"], row["human_work_observed"]) for row in data["timing_stages"]])
            self.assertEqual([row["status"] for row in stages].count("not measured"), 2)
            # units: what a column declares is what the report's measure of it is called
            units = {(name, column.name): column.unit for name, entry in contracts.TABLES.items() for column in entry.columns}
            self.assertEqual((units["case_screening", "drop_headroom_kpa"], units["case_screening", "temperature_headroom_c"]), ("kPa", "degC"))
            self.assertEqual((units["case_profile_prediction", "dp_kpa"], units["case_profile_prediction", "temperature_c"]), ("kPa", "degC"))
            self.assertEqual(units["case_cost", "total_variable_cost_cu"], "CU")

    def test_the_thermal_section_appears_only_when_it_was_run_and_carries_its_label(self):
        with tempfile.TemporaryDirectory() as folder:
            made, _ = self.built(folder, with_thermal=True)
            data = self.data_of(made["pages"]["engineering"])
            self.assertEqual(data["thermal"]["label"], shared()["cfg"].raw["thermal_illustration"]["label"])
            self.assertEqual(len(data["thermal"]["families"]), 8)
            self.assertEqual({row["label"] for row in data["thermal"]["comparison"]}, {data["thermal"]["label"]})

    def test_every_chart_has_its_table_and_every_status_its_word(self):
        script = (ROOT / "scenario_lab" / "assets" / "view.js").read_text(encoding="utf-8")
        charts = len(re.findall(r"\b(hbar|lines|ranges)\(document\.getElementById", script))
        self.assertGreaterEqual(charts, 8)
        self.assertGreaterEqual(len(re.findall(r'fill\("[a-z-]+-table"', script)), charts)
        self.assertNotIn("innerHTML", script)
        self.assertIn('class: "status "', script)
        self.assertRegex(script, r'el\("span", \{ class: "mark", "aria-hidden": "true"')     # the mark is decoration; the word carries the status
        self.assertNotRegex(script, r"y2\(|rightAxis|secondAxis")                              # one axis: the two quantities never share a chart
        for page in ("planner.html", "engineering.html"):
            body = (ROOT / "scenario_lab" / "assets" / page).read_text(encoding="utf-8")
            ids = re.findall(r'<label for="([a-z-]+)">', body)
            self.assertEqual(len(ids), len(re.findall(r"<select id=", body)))                  # every control has its label and is reachable by keyboard
            self.assertIn('id="notice"', body)


class LineView(unittest.TestCase):
    """The third view draws the line. What it draws is decided in lineview.py: the screen's own verdict, point by
    point, the casebook's own rule for units, and an order of stations with no place on any map."""

    @classmethod
    def setUpClass(cls):
        cls.data = views.payload(shared()["cfg"], shared()["store"])
        cls.line = lineview.payload(shared()["cfg"], shared()["store"], cls.data)
        cls.screened = records(shared()["store"], "case_screening")

    def case(self, study_id: str, plan_id: str) -> dict:
        return lineview.case_of(self.line, study_id, plan_id)

    def codes(self, case: dict, quantity: str) -> list:
        """The classes of one candidate for one quantity, [interval][segment], read as the page reads them."""
        text, n_s = self.line["profiles"][case["profile"]]["classes"][quantity], len(self.line["segments"])
        return [[int(lineview.code_at(text, t * n_s + s)) for s in range(n_s)] for t in range(len(self.line["intervals"]))]

    def test_point_classes_are_the_comparisons_of_the_screen(self):
        margin = np.array([50.0, 10.0001, 10.0, 0.0, -10.0, -10.0001, np.nan, 5.0])
        width = np.array([10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0, np.nan])
        inside, reaches, beyond, none = lineview.INSIDE, lineview.REACHES, lineview.BEYOND, lineview.NO_VALUE
        found = lineview.point_classes(margin, width).tolist()
        self.assertEqual(found, [inside, inside, reaches, reaches, reaches, beyond, none, none])
        for m, w, code in zip(margin, width, found):                                             # one point alone: the screen says the same
            standing, _ = screening._standing(np.array([[[m]]]), np.array([[[w]]]))
            self.assertEqual(standing[0], lineview.standing_of([code]), (m, w))
        first, second = np.array([none, none, inside, reaches, beyond]), np.array([none, inside, reaches, inside, reaches])
        self.assertEqual(lineview.worse(first, second).tolist(), [none, inside, reaches, reaches, beyond])
        self.assertEqual([entry["standing"] for entry in lineview.CLASSES], [screening.INSIDE, screening.TOUCHING, screening.BEYOND, "missing"])

    def test_every_class_drawn_is_the_screens_own_standing(self):
        """For every candidate and both quantities: the classes of the profile, taken together, are what the screen
        wrote into its table for the same profile."""
        compared = 0
        for row in self.screened:
            case = self.case(row["study_id"], row["plan_id"])
            for quantity, column in (("dp_kpa", "drop_standing"), ("temperature_c", "temperature_standing")):
                self.assertEqual(lineview.standing_of(self.codes(case, quantity)), row[column], f"{row['study_case_id']} {quantity}")
                compared += 1
        self.assertEqual(compared, 2 * len(shared()["book"].studies) * len(shared()["cfg"].plan_ids))

    def test_an_eligible_candidate_has_no_point_that_reaches_or_is_beyond(self):
        about_a_prediction = {"drop_beyond", "temperature_beyond", "drop_touching", "temperature_touching", "beyond_outside_coverage"}
        eligible = 0
        for row in self.screened:
            case = self.case(row["study_id"], row["plan_id"])
            marks = {code for quantity in config.QUANTITIES for at in self.codes(case, quantity) for code in at}
            if row["status"] == "eligible":
                self.assertEqual(marks, {lineview.INSIDE}, row["study_case_id"])
                eligible += 1
            elif marks == {lineview.INSIDE}:              # every point inside and still not eligible: the reason is not the prediction
                self.assertFalse(about_a_prediction & set(case["reason_codes"]), row["study_case_id"])
            self.assertEqual(case["status"], row["status"])
            self.assertEqual(case["reason_codes"], [code for code in row["all_reason_codes"].split(";") if code])
        self.assertEqual(eligible, sum(study["eligible"] for study in self.data["studies"]))

    def test_the_story_is_on_the_line(self):
        """The summer reference plan: every point inside in summer; under the winter study the same plan is beyond
        on the segment the screen names, by the number the screen names."""
        reference = study_rows("study_summary", WINTER)[0]["reference_plan_id"]
        summer, winter = self.case(SUMMER, reference), self.case(WINTER, reference)
        self.assertEqual((summer["status"], winter["status"]), ("eligible", "rejected"))
        self.assertEqual({code for quantity in config.QUANTITIES for at in self.codes(summer, quantity) for code in at}, {lineview.INSIDE})
        table = by_plan("case_screening", WINTER)[reference]
        place, t = self.line["segments"].index(table["drop_segment_id"]), table["drop_interval"]
        self.assertEqual((winter["drop_segment_id"], winter["drop_interval"]), (table["drop_segment_id"], t))
        self.assertEqual(self.codes(winter, "dp_kpa")[t][place], lineview.BEYOND)
        profile = self.line["profiles"][winter["profile"]]
        shown = self.line["criteria"]["drop_allowance"][place] - lineview.row_at(profile["dp_kpa"], t)[place]      # what the page writes on the segment
        self.assertAlmostEqual(shown, table["drop_headroom_kpa"], delta=0.51)
        self.assertLess(shown, 0)
        self.assertEqual({code for at in self.codes(winter, "temperature_c") for code in at}, {lineview.INSIDE})   # it fails on the drop, not on the temperature
        self.assertEqual(self.line["defaults"], {"study_a": SUMMER, "study_b": WINTER, "plan_id": reference, "quantity": "dp_kpa"})

    def test_what_is_written_once_reads_back_as_the_tables_have_it(self):
        target, segments = shared()["store"], self.line["segments"]
        for plan in shared()["cfg"].plan_ids:             # a study that changes only the tariff has the hydraulics of the study it was made from
            self.assertEqual(self.case(SUMMER, plan)["profile"], self.case(TARIFF_ONLY, plan)["profile"], plan)
            self.assertNotEqual(self.case(SUMMER, plan)["profile"], self.case(WINTER, plan)["profile"], plan)
        self.assertLess(len(self.line["profiles"]), len(self.screened))
        rows = 0
        for row in records(target, "case_profile_prediction"):
            profile = self.line["profiles"][self.case(row["study_id"], row["plan_id"])["profile"]]
            s, t = segments.index(row["segment_id"]), row["interval_index"]
            self.assertAlmostEqual(lineview.row_at(profile["dp_kpa"], t)[s], row["dp_kpa"], delta=0.51)
            self.assertAlmostEqual(lineview.row_at(profile["temperature_c"], t)[s], row["temperature_c"], delta=0.051)
            self.assertAlmostEqual(profile["band"]["dp_kpa"][s], row["dp_band_kpa"], delta=0.051)
            self.assertAlmostEqual(profile["band"]["temperature_c"][s], row["temperature_band_c"], delta=0.0051)
            rows += 1
        self.assertEqual(rows, len(self.screened) * len(self.line["intervals"]) * len(segments))
        for row in records(target, "case_interval_cost"):
            case, t = self.case(row["study_id"], row["plan_id"]), row["interval_index"]
            ledger = self.line["ledgers"][case["ledger"]]
            self.assertAlmostEqual(lineview.row_at(ledger["flow_m3h"], t), row["flow_m3h"], delta=0.51)
            self.assertAlmostEqual(lineview.row_at(ledger["electricity_kwh"], t), row["electricity_kwh"], delta=0.51)
            self.assertAlmostEqual(lineview.row_at(ledger["dra_litres"], t), row["dra_litres"], delta=0.051)
            self.assertAlmostEqual(case["electricity_cu"][t], row["electricity_cu"], delta=0.51)
        prices = {study["study_id"]: study["cu_per_kwh"] for study in self.line["studies"]}
        self.assertEqual(prices[SUMMER], shared()["cfg"].tariffs["TAR-SUMMER"].tolist())
        self.assertEqual(prices[TARIFF_ONLY], prices[WINTER])
        self.assertEqual(lineview._rows_once([[1, 2], [1, 2]]), [[1, 2]])
        self.assertEqual(lineview._rows_once([[1, 2], [1, 3]]), [[1, 2], [1, 3]])
        self.assertEqual((lineview._text_once("000"), lineview._text_once("010"), lineview.code_at("0", 7), lineview.code_at("010", 1)), ("0", "010", "0", "1"))

    def test_the_two_quantities_are_never_combined(self):
        self.assertEqual([(mode["quantity"], mode["unit"]) for mode in self.line["modes"]], [("dp_kpa", "kPa"), ("temperature_c", "degC")])
        for profile in self.line["profiles"]:
            self.assertEqual(set(profile["classes"]), set(config.QUANTITIES))
            self.assertEqual(set(profile["band"]), set(config.QUANTITIES))
        names = set(self.line) | set(self.line["meta"]) | set(self.line["cases"]["columns"]) | set(self.line["profiles"][0]) | set(self.line["ledgers"][0])
        self.assertFalse(sorted(name for name in names if re.search(r"combined|overall|composite|index|score|worst|blend", name)))
        script = (ROOT / "scenario_lab" / "assets" / "line.js").read_text(encoding="utf-8")
        self.assertNotRegex(script, r"y2\(|rightAxis|secondAxis")
        self.assertEqual(len(re.findall(r"state\.quantity = ", script)), 2)                       # set from the address and by the one control, and nowhere else
        self.assertIn('type: "radio", name: "mode"', script)                                     # one quantity at a time, by construction
        self.assertNotRegex(script, r"drop_headroom_kpa\s*[-+*/<>]|temperature_headroom_c\s*[-+*/<>]")   # the two least headrooms are shown, never worked with

    def test_units_follow_the_rule_of_the_casebook(self):
        cfg = shared()["cfg"]
        outage = next(study for study in self.line["studies"] if study["outage_station_id"])
        heavy = next(mix for mix, entry in cfg.raw["plan_options"]["pump_mix"].items() if entry["units"][0] == cfg.units_installed[0])
        rows = {row["station_id"]: row for row in self.line["units"][outage["study_id"]][heavy]}
        first = rows[outage["outage_station_id"]]
        self.assertEqual((first["installed"], first["unavailable"], first["asked_for"], first["running"], first["short"]),
                         (int(cfg.units_installed[0]), outage["outage_units"], int(cfg.units_installed[0]), int(cfg.units_installed[0]) - outage["outage_units"], outage["outage_units"]))
        self.assertTrue(all(row["unavailable"] == 0 and row["short"] == 0 for name, row in rows.items() if name != outage["outage_station_id"]))
        mix_of = {plan["plan_id"]: plan["pump_mix_id"] for plan in self.line["plans"]}
        total = {plan["plan_id"]: plan["units_running_total"] for plan in self.line["plans"]}
        short_of_a_unit = 0
        for row in self.screened:                           # a plan is short of a unit exactly where the screen says so
            units = self.line["units"][row["study_id"]][mix_of[row["plan_id"]]]
            self.assertEqual([entry["station_id"] for entry in units], cfg.pump_station_ids)
            short = any(entry["short"] for entry in units)
            self.assertEqual(short, "pump_unit_unavailable" in row["all_reason_codes"].split(";"), row["study_case_id"])
            for entry in units:
                self.assertEqual(entry["running"], min(entry["asked_for"], entry["installed"] - entry["unavailable"]))
                self.assertEqual(entry["short"], entry["asked_for"] - entry["running"])
            self.assertEqual(sum(entry["asked_for"] for entry in units), total[row["plan_id"]])
            short_of_a_unit += short
        self.assertEqual(short_of_a_unit, sum(1 for row in self.screened if row["reason_code"] == "pump_unit_unavailable"))
        self.assertGreater(short_of_a_unit, 0)

    def test_what_is_drawn_without_a_class_and_why(self):
        seen = set()
        for row in self.screened:
            case = self.case(row["study_id"], row["plan_id"])
            codes = row["all_reason_codes"].split(";")
            expected = ("the plan cannot be run as written" if "pump_unit_unavailable" in codes
                        else "outside coverage" if row["coverage"] in (screening.OUTSIDE, screening.UNSEEN) else "")
            self.assertEqual(case["no_class"], expected, row["study_case_id"])
            seen.add(case["no_class"])
        self.assertEqual(seen, set(lineview.NO_CLASS) | {""})
        self.assertEqual(self.line["meta"]["no_class"], lineview.NO_CLASS)
        self.assertRegex(lineview.NO_CLASS["outside coverage"], r"does not rely on this prediction to clear a case or to condemn one")
        script = (ROOT / "scenario_lab" / "assets" / "line.js").read_text(encoding="utf-8")
        self.assertIn("lane.classed = !has(lane.c.no_class)", script)
        self.assertIn("lane.classed ? rgb(css(CLASS[lane.points[Number(i)].code].color)) : neutral", script)       # no class: no colour of a class

    def test_the_schematic_holds_an_order_and_nothing_else(self):
        cfg, scene = shared()["cfg"], self.line["scene"]
        self.assertEqual([station["station_id"] for station in scene["stations"]], cfg.station_ids)
        self.assertEqual([station["ordinal"] for station in scene["stations"]], list(range(1, len(cfg.station_ids) + 1)))
        self.assertEqual([len(station["units"]) for station in scene["stations"]], [int(n) for n in cfg.units_installed] + [0])
        self.assertEqual([(segment["segment_id"], segment["from_station_id"], segment["to_station_id"]) for segment in scene["segments"]],
                         [(row["segment_id"], row["from_station_id"], row["to_station_id"]) for row in cfg.segments])
        self.assertEqual({key for station in scene["stations"] for key in station}, {"station_id", "station_name", "station_type", "ordinal", "units"})
        self.assertEqual({key for segment in scene["segments"] for key in segment}, {"segment_id", "segment_name", "ordinal", "from_station_id", "to_station_id"})
        self.assertEqual(scene["label"], lineview.SCHEMATIC)
        self.assertRegex(lineview.SCHEMATIC, r"Not to scale, not a route and not a map")
        self.assertRegex(lineview.SCHEMATIC, r"nothing in the drawing is connected to an asset")
        place = re.compile(r"(?i)\bmap\s*tiles?\b|tile\s*layer|geojson|latitude|longitude|basemap|\bgps\b|\bwgs|\blat\b|\blng\b|\blon\b")
        for name in ("line.js", "line.html", "view.css"):
            self.assertNotRegex((ROOT / "scenario_lab" / "assets" / name).read_text(encoding="utf-8"), place, name)
        self.assertNotRegex((ROOT / "scenario_lab" / "lineview.py").read_text(encoding="utf-8"), place)
        script = (ROOT / "scenario_lab" / "assets" / "line.js").read_text(encoding="utf-8")
        self.assertIn("const at = (i) => i * STEP;", script)                                      # a station's place is its order, times one step

    def test_the_documents_say_what_the_line_view_shows(self):
        """The presenter script and the guide to the line view are prose, so the numbers they read off the drawing
        are checked against what the drawing holds."""
        cfg, segments, criteria = shared()["cfg"], self.line["segments"], self.line["criteria"]

        def drop_headroom(study_id: str, plan_id: str, t: int) -> list:
            profile = self.line["profiles"][self.case(study_id, plan_id)["profile"]]
            return [criteria["drop_allowance"][s] - lineview.row_at(profile["dp_kpa"], t)[s] for s in range(len(segments))]

        reference, night = cfg.named_plans["reference"], "PM-A_DRA-2_DP-NIGHT"
        winter = drop_headroom(WINTER, reference, 0)
        classes = self.codes(self.case(WINTER, reference), "dp_kpa")[0]
        self.assertEqual(classes, [lineview.REACHES, lineview.BEYOND, lineview.BEYOND, lineview.REACHES])
        midnight, morning = drop_headroom(WINTER, night, 0), drop_headroom(WINTER, night, 10)
        self.assertEqual(self.codes(self.case(WINTER, night), "dp_kpa")[0], [lineview.INSIDE, lineview.REACHES, lineview.REACHES, lineview.INSIDE])
        self.assertEqual(set(self.codes(self.case(WINTER, night), "dp_kpa")[10]), {lineview.INSIDE})
        self.assertGreater(min(morning[1], morning[2]), 350)
        least = self.case(WINTER, night)
        self.assertEqual((least["temperature_segment_id"], least["temperature_interval"], least["temperature_edge"]), (segments[-1], 10, "lower"))
        self.assertEqual(self.codes(least, "temperature_c")[10], [lineview.INSIDE] * 3 + [lineview.REACHES])
        profile = self.line["profiles"][least["profile"]]
        coolest = lineview.row_at(profile["temperature_c"], 10)[-1] - criteria["temperature_lower"][-1]
        units = sum(row["running"] for row in self.line["units"][WINTER][cfg.plans[cfg.plan_index[reference]][0]])
        self.assertEqual(units, 7)
        script = " ".join((ROOT / "docs" / "10-presenter-script.md").read_text(encoding="utf-8").replace(">", " ").split())
        for sentence in ("The same seven pump units run in both drawings",
                         f"In winter the second is beyond it by {-winter[1]:.0f} kPa and the third by {-winter[2]:.0f}, and on the first and the last the band reaches the edge",
                         f"on the second and third segments, with {midnight[1]:.0f} and {midnight[2]:.0f} kPa to spare; by ten in the morning both are inside by more than 350",
                         f"the band reaches the lower edge on the last segment, with {coolest:.1f} degrees to spare",
                         "line.html#plan=PM-A_DRA-2_DP-NIGHT", "line.html#a=S04-WINTER-BASE&b=S09-PLANNED-OUTAGE&plan=PM-E_DRA-2_DP-FLAT"):
            self.assertIn(sentence, script)
        guide = " ".join((ROOT / "docs" / "05-line-view.md").read_text(encoding="utf-8").split())
        for sentence in (f"SEG-2 is beyond the allowance by {-winter[1]:.0f} kPa and SEG-3 by {-winter[2]:.0f}; on SEG-1 and SEG-4 the band reaches the edge",
                         f"the band reaches the allowance on SEG-2 and SEG-3, at +{midnight[1]:.0f} and +{midnight[2]:.0f} kPa",
                         f"At 10:00 the band reaches the lower edge on SEG-4, at +{coolest:.1f}",
                         f"{len(self.line['profiles'])} profiles stand behind the {len(self.screened)} candidates",
                         "One of the 72 candidates", "Any two of the nine studies", "One of the 24 intervals"):
            self.assertIn(sentence, guide)
        self.assertEqual((len(cfg.plan_ids), len(self.line["studies"]), len(self.line["intervals"])), (72, 9, 24))
        # the same numbers in words: what `python lab.py story` prints, and what the page says under a drawing
        said = lineview.words(self.line, WINTER, reference, "dp_kpa", 0)
        self.assertEqual(said, f"Drop headroom in interval 00:00: SEG-1 {winter[0]:+.0f} kPa, band reaches the edge; SEG-2 {winter[1]:+.0f} kPa, beyond; "
                               f"SEG-3 {winter[2]:+.0f} kPa, beyond; SEG-4 {winter[3]:+.0f} kPa, band reaches the edge")
        self.assertIn(f"SEG-4 {coolest:+.1f} degC, band reaches the edge", lineview.words(self.line, WINTER, night, "temperature_c", 10))
        self.assertIn("no class: the plan cannot be run as written", lineview.words(self.line, "S09-PLANNED-OUTAGE", "PM-E_DRA-2_DP-FLAT", "dp_kpa", 0))
        for s in range(len(segments)):                     # the headroom of a point is the criterion minus the value shown, in the unit of its quantity
            margin, edge, code = lineview.headroom(self.line, least, "temperature_c", 10, s)
            self.assertEqual((edge, code), ("lower", self.codes(least, "temperature_c")[10][s]))
            self.assertAlmostEqual(margin, lineview.row_at(profile["temperature_c"], 10)[s] - criteria["temperature_lower"][s])
        self.assertEqual(self.case("S09-PLANNED-OUTAGE", "PM-E_DRA-2_DP-FLAT")["no_class"], "the plan cannot be run as written")
        self.assertEqual(self.case("S06-OUT-OF-RANGE", "PM-A_DRA-2_DP-FLAT")["no_class"], "outside coverage")
        self.assertEqual(self.case(SUMMER, reference)["profile"], self.case(TARIFF_ONLY, reference)["profile"])       # "the two drawings are the same"
        self.assertEqual({code for at in self.codes(self.case(WINTER, reference), "temperature_c") for code in at}, {lineview.INSIDE})

    def test_the_page_says_what_it_is_and_has_its_tables_and_no_motion(self):
        with tempfile.TemporaryDirectory() as folder:
            made = views.build(shared()["cfg"], shared()["store"], folder)
            text = Path(made["pages"]["line"]).read_text(encoding="utf-8")
            data = Views.data_of(made["pages"]["line"])
        self.assertEqual(data, json.loads(json.dumps(self.line)))                                 # the page holds the payload, and nothing else
        self.assertLess(len(text), 1_500_000)
        for needed in ("Can a good summer plan still work in winter?", "No absolute or gauge pressure is modeled at any station, and none is drawn.",
                       "A unit shown as unavailable is a study input", "there is no clock here and nothing is live",
                       "they are never added, ranked against one another or put on one scale", "Nothing here is connected to an asset, a source or a stream",
                       "It is not the status of the plan", "Synthetic schematic of an invented line. Not to scale, not a route, no map."):
            self.assertIn(needed, text)
        script = (ROOT / "scenario_lab" / "assets" / "line.js").read_text(encoding="utf-8")
        body = (ROOT / "scenario_lab" / "assets" / "line.html").read_text(encoding="utf-8")
        style = (ROOT / "scenario_lab" / "assets" / "view.css").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", script)
        self.assertNotRegex(script, r"setInterval|setTimeout|autoplay|\.animate\(|<animate|Date\b|performance\.now")       # nothing moves by itself; there is no clock
        self.assertNotRegex(style, r"@keyframes|animation\s*:|transition\s*:")
        for lane in "ab":
            for name in ("scene", "words", "head", "facts", "day", "day-legend", "hour", "table", "units", "daytable"):
                self.assertIn(f'id="{name}-{lane}"', body)
            self.assertIn(f'aria-describedby="words-{lane}"', body)
        for name in ("table-", "units-", "daytable-", "words-", "day-legend-"):                   # what is drawn is also written
            self.assertIn(f'fill("{name}" + lane.id', script)
        labelled = re.findall(r'<label for="([a-z-]+)">', body)
        self.assertEqual(sorted(labelled), sorted(re.findall(r'<(?:select|input)[^>]* id="([a-z-]+)"', body)))      # every control has its label
        self.assertEqual(len(re.findall(r"<button ", body)), len(re.findall(r'<button class="btn" type="button" id="[a-z-]+" (?:aria-label|title)=', body)))
        self.assertIn('svg("svg", { role: "img" })', script)
        self.assertIn('lane.root.setAttribute("aria-label"', script)
        self.assertRegex(script, r'el\("span", \{ class: "mark", "aria-hidden": "true"')            # the mark is decoration; the word carries the class
        self.assertIn('lane.host.addEventListener("keydown"', script)                             # the drawing turns from the keyboard as well


class Steps(unittest.TestCase):
    """The jobs as named steps, for a notebook that runs and shows them one at a time. The steps are the job."""

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix="scenario-lab-steps-"))
        cls.cfg, cls.target = shared()["cfg"], store.LocalStore(cls.folder)
        cls.first = job_casebook.CasebookJob(cls.cfg, cls.target)
        for step in cls.first.STEPS:
            getattr(cls.first, step)()
        cls.second = job_train.Training(cls.cfg, cls.target)
        for step in cls.second.STEPS:
            getattr(cls.second, step)()
        cls.third = job_screen.Screening(cls.cfg, cls.target)
        for step in cls.third.STEPS:
            getattr(cls.third, step)()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_a_job_run_a_step_at_a_time_writes_what_the_whole_run_writes(self):
        mine, whole = self.folder / "tables", shared()["folder"] / "tables"
        names = sorted(path.name for path in whole.glob("*.csv"))
        self.assertEqual(sorted(path.name for path in mine.glob("*.csv")), names)
        differ = [name for name in names if file_hash(mine / name) != file_hash(whole / name)]
        self.assertTrue(set(differ) <= {"run_timing.csv", "timing_stage.csv", "study_summary.csv"}, differ)      # wall time only
        self.assertEqual(self.first.summary, shared()["summary"]["casebook"])
        self.assertEqual(self.second.summary["versions"], job_train.load(shared()["store"])["versions"])
        self.assertEqual(verify.measures(self.target)["versions"], verify.measures(shared()["store"])["versions"])

    def test_the_steps_refuse_to_run_out_of_their_order(self):
        with tempfile.TemporaryDirectory() as folder:
            empty = store.LocalStore(folder)
            for job, step in ((job_casebook.CasebookJob(self.cfg, empty), "ledger"), (job_train.Training(self.cfg, empty), "fit"),
                              (job_train.Training(self.cfg, empty), "write"), (job_screen.Screening(self.cfg, empty), "screen")):
                with self.assertRaisesRegex(RuntimeError, r"Run the step \w+\(\) first"):
                    getattr(job, step)()
            self.assertFalse(list(Path(folder).rglob("*.csv")))                               # a refused step writes nothing

    def test_the_split_a_notebook_shows_is_by_whole_families_and_made_before_anything_is_computed(self):
        shown = self.first.split_view()
        self.assertEqual(sum(row["families"] for row in shown), len(shared()["book"].families))
        self.assertEqual({row["split"] for row in shown}, {"train", "tune", "calibrate", "test", casebook.CHALLENGE, "study"})
        grouped = {row["split"]: row for row in self.second.split_view()}
        self.assertEqual(list(grouped), ["train", "tune", "calibrate", "test", casebook.CHALLENGE])       # the studies are in no split
        families = [set(self.second.sets[name].family_ids) for name in grouped]
        self.assertFalse(set.intersection(*families))
        self.assertEqual(sum(len(one) for one in families), len(set.union(*families)))                     # no family is in two splits
        self.assertEqual(grouped["train"]["profile_rows"], self.second.y["train"].size)

    def test_error_is_shown_by_season_and_a_band_that_is_too_narrow_can_be_seen(self):
        shown = {(row["estimator"], row["split"], row["slice"], row["quantity"]): row for row in self.second.error_view()}
        for quantity in features.QUANTITIES:
            for season in ("summer", "winter"):
                self.assertIn((models.SURROGATE, "test", season, quantity), shown)
            self.assertIn((models.BASELINE, "test", "all", quantity), shown)
        winter = shown[(models.SURROGATE, "test", "winter", "dp_kpa")]
        self.assertLess(winter["band_coverage_observed"], winter["band_coverage_nominal"])    # the shipped casebook's own weak spot is not hidden
        self.assertEqual(winter["families"], 4)
        stored = {(row["estimator"], row["split"], row["slice"], row["quantity"]): row for row in records(self.target, "model_metric")
                  if row["slice_type"] in ("overall", "season")}
        self.assertEqual({key: round(row["mae"], 9) for key, row in shown.items()}, {key: round(row["mae"], 9) for key, row in stored.items()})
        self.assertEqual(len(self.second.band_view()), 2 * len(self.cfg.segment_ids) * 2)     # seasons x segments x quantities
        self.assertEqual(sum(1 for row in self.second.penalty_view() if row["chosen"]), 1)

    def test_the_screen_shows_each_study_as_the_tables_hold_it(self):
        shown = {row["study_id"]: row for row in self.third.study_view()}
        self.assertEqual((shown[SUMMER]["eligible"], shown[SUMMER]["flagged"], shown[SUMMER]["rejected"]), (54, 0, 18))
        self.assertEqual((shown[WINTER]["eligible"], shown[WINTER]["flagged"], shown[WINTER]["rejected"]), (15, 20, 37))
        self.assertEqual(shown[WINTER]["re_checks_asked"], 4)
        self.assertEqual(sum(row["re_checks_asked"] for row in shown.values()), 37)
        self.assertEqual(sum(row["candidates"] for row in shown.values()), 648)
        self.assertTrue(all(row["passed"] for row in self.third.check_view()))
        self.assertIn("unavailable", [row["value"] for row in self.third.model_view()])

    def test_the_warm_edge_of_the_temperature_band_is_never_reached_inside_coverage(self):
        """What the presenter says when asked about overheating: in this casebook the edge that binds is the cold one."""
        rows = records(shared()["store"], "case_screening")
        summer = [row for row in rows if row["study_id"] == SUMMER]
        self.assertTrue(all(row["temperature_edge"] == "upper" and row["temperature_standing"] == "inside" for row in summer))
        least = min(summer, key=lambda row: row["temperature_headroom_c"])
        self.assertEqual((f"{least['temperature_headroom_c']:.1f}", least["plan_id"]), ("2.3", "PM-E_DRA-0_DP-DAY"))
        self.assertEqual({row["study_id"] for row in rows if row["temperature_edge"] == "upper" and row["temperature_standing"] != "inside"}, {"S08-IMPOSSIBLE-TARGET"})
        self.assertNotEqual({row["coverage"] for row in rows if row["study_id"] == "S08-IMPOSSIBLE-TARGET"}, {"in coverage"})
        winter = [row for row in rows if row["study_id"] == WINTER]
        self.assertEqual({row["temperature_edge"] for row in winter}, {"lower"})
        self.assertEqual(sum(1 for row in winter if row["temperature_standing"] == "touching"), 12)
        script = (ROOT / "docs" / "10-presenter-script.md").read_text(encoding="utf-8")
        self.assertIn("stays 2.3 degC inside it", script)
        self.assertIn("a heavy pump mix with no DRA delivering by day", script)
        self.assertEqual(self.cfg.raw["plan_options"]["pump_mix"]["PM-E"]["label"], "Heavy")

    def test_time_between_two_steps_is_not_counted(self):
        import time
        timer = tables.Timer()
        time.sleep(0.05)
        timer.resume()
        self.assertLess(timer.step("a step that does nothing"), 0.04)

    def test_a_table_is_shown_as_text_without_a_display_library(self):
        text = notebook.text([{"name": "a", "count": 1200, "share": 0.5, "ok": True, "none": None}, {"name": "bb", "count": 7, "share": 0.000001, "ok": False, "none": None}], "title")
        rows = text.splitlines()
        self.assertEqual(rows[0], "title")
        self.assertEqual(rows[1].split(), ["name", "count", "share", "ok", "none"])
        self.assertEqual(rows[3].split(), ["a", "1,200", "0.500", "yes"])
        self.assertEqual(rows[4].split(), ["bb", "7", "1e-06", "no"])
        self.assertIn("(no rows)", notebook.text([]))
        self.assertIn("... 2 more rows", notebook.text([{"n": number} for number in range(5)], limit=3))
        self.assertEqual(notebook.rows_of({"a": [1, 2], "b": ["x", "y"]}), [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}])
        source = (ROOT / "scenario_lab" / "notebook.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"^\s*(import|from)\s+(IPython|pandas|pyspark|matplotlib)", "the helper needs nothing that a terminal lacks")


class Bundle(unittest.TestCase):
    """The files that travel with the library, and the digest that says which build of the library is running."""

    def test_the_digest_covers_every_module_and_the_three_files_they_read(self):
        members = dict(bundle.members())
        self.assertEqual({name for name in members if name.startswith("scenario_lab/")},
                         {f"scenario_lab/{path.name}" for path in (ROOT / "scenario_lab").glob("*.py")})
        self.assertEqual({name for name in members if not name.startswith("scenario_lab/")}, set(bundle.RESOURCES))
        self.assertTrue(all(path.is_file() for path in members.values()))
        self.assertEqual(bundle.root(), ROOT)                                                 # in a checkout the files are the repository's own
        self.assertEqual(bundle.path("config/lab.json"), ROOT / "config" / "lab.json")
        self.assertRegex(bundle.digest(), r"^[0-9a-f]{64}$")
        self.assertEqual(bundle.digest(), bundle.digest())

    def test_line_ends_do_not_change_the_digest_and_content_does(self):
        with tempfile.TemporaryDirectory() as folder:
            unix, windows, other = (Path(folder) / name for name in ("a", "b", "c"))
            unix.write_bytes(b"one\ntwo\n")
            windows.write_bytes(b"one\r\ntwo\r\n")
            other.write_bytes(b"one\ntwo!\n")
            self.assertEqual(bundle.content(unix), bundle.content(windows))
            self.assertNotEqual(bundle.content(unix), bundle.content(other))

    def test_the_configuration_and_the_invented_file_are_found_through_the_bundle(self):
        self.assertEqual(config.load().config_hash, config.load(ROOT / "config" / "lab.json").config_hash)
        self.assertEqual(thermal.default_path(), ROOT / thermal.DEFAULT_FILE)
        self.assertIn(thermal.DEFAULT_FILE.as_posix(), bundle.RESOURCES)


class Recorder:
    """A stand-in for the mlflow module: it keeps what it is told, and loads a model before it registers it."""

    def __init__(self, fail: str = ""):
        self.fail, self.told = fail, {"params": {}, "metrics": {}, "tags": {}, "artifacts": {}, "registered": []}
        outer = self

        class Run:
            info = type("Info", (), {"run_id": "run-0001"})()

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        class Pyfunc:
            PythonModel = type("PythonModel", (), {})

            @staticmethod
            def log_model(artifact_path=None, python_model=None, artifacts=None, registered_model_name=None, pip_requirements=None):
                if outer.fail == "model":
                    raise RuntimeError("the registry said no")
                python_model.load_context(type("Context", (), {"artifacts": artifacts})())
                outer.model = python_model
                outer.told["registered"].append({"name": registered_model_name, "requirements": pip_requirements, "artifact_path": artifact_path})
                return type("Logged", (), {"registered_model_version": "1"})()

        self.pyfunc, self._run = Pyfunc, Run

    def set_experiment(self, name):
        if self.fail == "experiment":
            raise PermissionError("no experiment for you: token=should-never-matter")
        self.told["experiment"] = name

    def start_run(self, run_name=None):
        self.told["run_name"] = run_name
        return self._run()

    def log_params(self, values):
        self.told["params"].update(values)

    def log_metrics(self, values):
        self.told["metrics"].update(values)

    def set_tags(self, values):
        self.told["tags"].update(values)

    def log_dict(self, value, name):
        self.told["artifacts"][name] = json.loads(json.dumps(value))


class Tracking(unittest.TestCase):
    """The optional mirror of a training to MLflow. It is a mirror: the lab reads nothing back, and it never stops a batch."""

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix="scenario-lab-tracking-"))
        cls.cfg = shared()["cfg"]
        cls.job = job_train.Training(cls.cfg, shared()["store"])
        cls.job.run()                                    # writes again what the shared run wrote: the same model version
        cls.record = cls.job.tracking_record()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_the_mirror_tells_what_the_tables_hold_and_registers_one_model_for_the_line(self):
        recorder = Recorder()
        status = tracking.mirror(recorder, self.record, self.cfg.line_id, str(self.folder))
        self.assertEqual((status["state"], status["run_recorded"], status["model_registered"], status["notes"]), (tracking.RECORDED, True, True, []))
        self.assertEqual(recorder.told["experiment"], tracking.EXPERIMENT)
        version = job_train.load(shared()["store"])["versions"][models.SURROGATE]
        self.assertEqual((recorder.told["run_name"], recorder.told["params"]["model_version_id"]), (version, version))
        self.assertEqual(recorder.told["params"]["seed"], self.cfg.seed)
        self.assertEqual(recorder.told["registered"][0]["name"], f"{tracking.MODEL_PREFIX}-{self.cfg.line_id}")       # one model for each line: the line is in the name
        self.assertEqual(status["registered_model"], recorder.told["registered"][0]["name"])
        stored = {(row["split"], row["slice"], row["quantity"], row["estimator"]): row for row in records(shared()["store"], "model_metric")
                  if row["slice_type"] in ("overall", "season")}
        self.assertEqual(len(recorder.told["metrics"]), 2 * len(stored))
        for (split, name, quantity, estimator), row in stored.items():
            self.assertAlmostEqual(recorder.told["metrics"][f"{split}.{name}.{quantity}.mae.{estimator}"], row["mae"], places=9)
            self.assertAlmostEqual(recorder.told["metrics"][f"{split}.{name}.{quantity}.band_coverage.{estimator}"], row["band_coverage_observed"], places=9)
        self.assertTrue(all(re.fullmatch(r"[A-Za-z0-9_\-. /]+", key) for key in recorder.told["metrics"]))            # names a tracking server takes
        self.assertEqual(recorder.told["tags"]["data"], "synthetic")
        self.assertIn("not a hydraulic solver", recorder.told["tags"]["reference"])
        self.assertIn("authorizes no operation", recorder.told["tags"]["use"])

    def test_the_registered_model_loads_from_its_own_file_and_predicts_as_the_fitted_one(self):
        recorder = Recorder()
        tracking.mirror(recorder, self.record, self.cfg.line_id, str(self.folder))
        example = np.array(self.record["example"])
        np.testing.assert_allclose(recorder.model.predict(None, example), self.job.ridge.predict(example), rtol=0, atol=1e-9)
        artifact = next(iter(recorder.told["artifacts"].values()))
        self.assertEqual(artifact["versions"], self.job.versions)
        self.assertEqual(recorder.told["registered"][0]["requirements"], ["numpy", f"scenario-lab=={tracking.__version__}"])

    def test_a_mirror_that_cannot_be_written_says_why_and_stops_nothing(self):
        refused = tracking.mirror(Recorder("experiment"), self.record, self.cfg.line_id, str(self.folder))
        self.assertEqual((refused["state"], refused["run_recorded"], refused["model_registered"]), (tracking.NOT_RECORDED, False, False))
        self.assertIn("PermissionError", refused["notes"][0])
        partly = tracking.mirror(Recorder("model"), self.record, self.cfg.line_id, str(self.folder))
        self.assertEqual((partly["state"], partly["run_recorded"], partly["model_registered"]), (tracking.PARTLY, True, False))
        self.assertIn("the registry said no", partly["notes"][0])
        self.assertEqual(tracking.switched_off(self.cfg.line_id)["state"], tracking.OFF)
        self.assertEqual(tracking.unavailable(self.cfg.line_id, "no mlflow here")["notes"], ["no mlflow here"])

    def test_the_lab_never_imports_mlflow_and_reads_nothing_back_from_it(self):
        for path in sorted((ROOT / "scenario_lab").glob("*.py")):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"^\s*(import|from)\s+mlflow", path.name)
            if path.name not in ("tracking.py", "job_train.py"):
                self.assertNotRegex(text, r"(?i)mlflow|tracking", path.name)                  # the screen, the ranking, the evidence, the check: none knows of it
        source = (ROOT / "scenario_lab" / "tracking.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"mlflow\.(get_|search_|load_|pyfunc\.load)|MlflowClient")           # it writes; it never reads back
        self.assertNotIn("mlflow", (ROOT / "requirements.txt").read_text(encoding="utf-8"))
        self.assertNotIn("mlflow", (ROOT / "lab.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
