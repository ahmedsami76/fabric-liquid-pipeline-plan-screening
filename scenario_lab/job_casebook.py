"""Job 1, the casebook: reference tables, scenario families, cases and studies, the interval ledger of every case and
the stand-in's reference profiles of the pool cases.

Everything comes from the configuration and its seed. The same configuration gives the same tables on every run
and in every environment. Nothing is read from outside unless a file-contract path is set, and nothing outside is
written.
"""
from __future__ import annotations

import json

import numpy as np

from . import adapters, casebook, evidence, ledger, physics
from .casebook import CHALLENGE, SPLITS
from .config import ORIENTATION, Config
from .tables import LEDGER_DECIMALS, PROFILE_DECIMALS, SETUP, Timer, interval_columns, profile_columns

POOL_SPLITS = SPLITS + (CHALLENGE,)
CRITERION_NOTE = "Illustrative study criterion, set independently of what any model produced. Not an operating limit of any pipeline."


def hhmm(cfg: Config, interval: int) -> str:
    minutes = interval * cfg.interval_minutes
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def reference_tables(cfg: Config) -> dict:
    raw = cfg.raw
    units = raw["units"]
    options = raw["plan_options"]
    out = {}
    out["ref_line"] = {"line_id": [cfg.line_id], "line_name": [raw["line"]["name"]], "interval_minutes": [cfg.interval_minutes],
                       "window_hours": [cfg.window_hours], "n_intervals": [cfg.n_intervals],
                       "pressure_drop_unit": [units["pressure_drop"]], "pressure_drop_orientation": [units["pressure_drop_orientation"]],
                       "temperature_unit": [units["temperature"]],
                       "volume_unit": [units["volume"]], "energy_unit": [units["energy"]], "dra_unit": [units["dra"]],
                       "currency_unit": [units["currency"]], "notice": [raw["notice"]], "casebook_version": [cfg.casebook_version]}
    stations = cfg.stations
    out["ref_station"] = {"station_id": [s["station_id"] for s in stations], "line_id": [cfg.line_id] * len(stations),
                          "station_ordinal": [s["ordinal"] for s in stations], "station_name": [s["label"] for s in stations],
                          "station_type": [s["station_type"] for s in stations], "units_installed": [s["units_installed"] for s in stations]}
    pumps = [(s, unit) for s in stations for unit in range(1, s["units_installed"] + 1)]
    out["ref_pump_unit"] = {"pump_unit_id": [f"{s['station_id']}-P{unit}" for s, unit in pumps], "station_id": [s["station_id"] for s, _ in pumps],
                            "unit_ordinal": [unit for _, unit in pumps],
                            "unit_name": [f"Station {s['ordinal']} unit {unit}" for s, unit in pumps]}
    segments = raw["segments"]
    out["ref_segment"] = {"segment_id": [s["segment_id"] for s in segments], "line_id": [cfg.line_id] * len(segments),
                          "segment_ordinal": list(range(1, len(segments) + 1)), "segment_name": [s["label"] for s in segments],
                          "from_station_id": [s["from_station_id"] for s in segments], "to_station_id": [s["to_station_id"] for s in segments],
                          "direction": [f"{s['from_station_id']} to {s['to_station_id']}" for s in segments],
                          "resistance_class": [s["resistance_class"] for s in segments]}
    criteria = []
    for position, segment in enumerate(cfg.segment_ids):
        for quantity, edge, value, unit, short in (("temperature_c", "lower", cfg.temperature_lower[position], "degC", "TLO"),
                                                   ("temperature_c", "upper", cfg.temperature_upper[position], "degC", "THI"),
                                                   ("dp_kpa", "allowance", cfg.drop_allowance[position], "kPa", "DPA")):
            if np.isfinite(value):
                criteria.append((f"SC-{segment}-{short}", segment, quantity, edge, float(value), unit, ORIENTATION[quantity], CRITERION_NOTE))
    out["ref_study_criterion"] = dict(zip(("criterion_id", "segment_id", "quantity", "edge", "value", "unit", "orientation", "note"),
                                          map(list, zip(*criteria))))
    scope = raw["scope"]
    out["ref_study_function"] = {"function_id": [f"J{n}" for n in range(1, len(scope) + 1)], "job": [row["job"] for row in scope],
                                 "place": [row["place"] for row in scope], "in_this_lab": [row["in_this_lab"] for row in scope]}
    seasons = raw["seasons"]
    out["ref_season"] = {"season_id": list(seasons), "season_label": [seasons[s]["label"] for s in seasons],
                         "ground_temp_low_c": [seasons[s]["ground_temp_c"][0] for s in seasons],
                         "ground_temp_high_c": [seasons[s]["ground_temp_c"][1] for s in seasons],
                         "inlet_temp_low_c": [seasons[s]["inlet_temp_c"][0] for s in seasons],
                         "inlet_temp_high_c": [seasons[s]["inlet_temp_c"][1] for s in seasons]}
    tariffs = raw["tariffs"]
    out["ref_tariff"] = {"tariff_id": list(tariffs), "tariff_label": [tariffs[t]["label"] for t in tariffs],
                         "season_id": [tariffs[t].get("season", "") for t in tariffs],
                         "mean_cu_per_kwh": [float(cfg.tariffs[t].mean()) for t in tariffs],
                         "min_cu_per_kwh": [float(cfg.tariffs[t].min()) for t in tariffs],
                         "max_cu_per_kwh": [float(cfg.tariffs[t].max()) for t in tariffs]}
    n_t = cfg.n_intervals
    out["ref_tariff_interval"] = {"tariff_id": [t for t in tariffs for _ in range(n_t)], "interval_index": list(range(n_t)) * len(tariffs),
                                  "interval_label": [hhmm(cfg, i) for _ in tariffs for i in range(n_t)],
                                  "cu_per_kwh": [float(cfg.tariffs[t][i]) for t in tariffs for i in range(n_t)]}
    out["ref_interval"] = {"interval_index": list(range(n_t)), "interval_label": [hhmm(cfg, i) for i in range(n_t)],
                           "interval_hours": [cfg.dt_hours] * n_t}
    out["ref_price"] = {"price_id": ["DRA"], "item": ["Drag-reducing agent"], "value": [cfg.dra_price], "unit": ["CU/L"]}
    mixes = options["pump_mix"]
    out["ref_pump_mix"] = {"pump_mix_id": list(mixes), "pump_mix_label": [mixes[m]["label"] for m in mixes],
                           "units_running_total": [int(sum(mixes[m]["units"])) for m in mixes],
                           "rated_flow_m3h": [float(mixes[m]["rated_flow_m3h"]) for m in mixes]}
    out["ref_pump_mix_station"] = {"pump_mix_id": [m for m in mixes for _ in cfg.pump_station_ids],
                                   "station_id": [s for _ in mixes for s in cfg.pump_station_ids],
                                   "units_running": [int(u) for m in mixes for u in mixes[m]["units"]]}
    dra = options["dra"]
    out["ref_dra_class"] = {"dra_id": list(dra), "dra_label": [dra[d]["label"] for d in dra], "dra_ppm": [float(dra[d]["ppm"]) for d in dra]}
    profiles = options["delivery_profile"]
    out["ref_delivery_profile"] = {"profile_id": list(profiles), "profile_label": [profiles[p]["label"] for p in profiles],
                                   "largest_share": [float(cfg.profile_weights[p].max()) for p in profiles],
                                   "smallest_share": [float(cfg.profile_weights[p].min()) for p in profiles]}
    out["ref_delivery_profile_interval"] = {"profile_id": [p for p in profiles for _ in range(n_t)],
                                            "interval_index": list(range(n_t)) * len(profiles),
                                            "volume_share": [float(cfg.profile_weights[p][i]) for p in profiles for i in range(n_t)]}
    plan = raw["cost_plan"]
    periods = plan["season_of_period"]
    out["ref_month"] = {"month_id": [f"P{n:02d}" for n in range(1, len(periods) + 1)], "month_number": list(range(1, len(periods) + 1)),
                        "month_label": [f"Period {n:02d}" for n in range(1, len(periods) + 1)], "season_id": list(periods),
                        "study_days": [int(plan["study_days_per_period"])] * len(periods)}
    labels = []
    for (mix, d, p), name in zip(cfg.plans, cfg.plan_ids):
        first_lower = lambda text: text[:1].lower() + text[1:]      # noqa: E731  "Low DRA" stays "low DRA"
        labels.append(f"{mixes[mix]['label']} pumps, {first_lower(dra[d]['label'])}, {first_lower(profiles[p]['label'])}")
    out["plan_candidate"] = {"plan_id": list(cfg.plan_ids), "pump_mix_id": [m for m, _, _ in cfg.plans], "dra_id": [d for _, d, _ in cfg.plans],
                             "profile_id": [p for _, _, p in cfg.plans], "plan_role": [cfg.role_of_plan.get(name, "") for name in cfg.plan_ids],
                             "plan_label": labels, "units_running_total": [int(row.sum()) for row in cfg.plan_units],
                             "dra_ppm": cfg.plan_ppm.tolist(), "rated_flow_m3h": cfg.plan_rated.tolist()}
    return out


def casebook_tables(cfg: Config, book: casebook.Casebook) -> dict:
    out = {}
    families = book.families
    out["scenario_family"] = {
        "family_id": [f.family_id for f in families], "season_id": [f.season for f in families], "load_band": [f.load_band for f in families],
        "target_volume_m3": [f.target_volume_m3 for f in families], "ground_temp_c": [f.ground_temp_c for f in families],
        "inlet_temp_c": [f.inlet_temp_c for f in families], "viscosity_cst_15c": [f.viscosity_cst_15c for f in families],
        "density_kg_m3": [f.density_kg_m3 for f in families], "split": [f.split for f in families], "purpose": [f.purpose for f in families],
        "replicates": [f.replicates for f in families], "outage_station_id": [f.outage_station_id for f in families],
        "outage_units": [f.outage_units for f in families], "casebook_version": [cfg.casebook_version] * len(families)}
    cases = book.cases()
    out["scenario_case"] = {"case_id": list(cases.case_ids), "family_id": list(cases.family_ids), "replicate": cases.replicate.tolist(),
                            "plan_id": cases.plan_ids, "split": list(cases.split), "plan_available": cases.available.tolist()}
    cells: dict = {}
    for family in families:
        cell = cells.setdefault((family.split, family.season, family.load_band), [0, 0])
        cell[0] += 1
        cell[1] += family.replicates * len(family.plan_ordinals)
    keys = sorted(cells)
    # Families are what is independent. Cases follow their family; slices and profile rows follow their case.
    out["split_manifest"] = {"split": [k[0] for k in keys], "season_id": [k[1] for k in keys], "load_band": [k[2] for k in keys],
                             "families": [cells[k][0] for k in keys], "cases": [cells[k][1] for k in keys],
                             "slices": [cells[k][1] * cfg.n_intervals for k in keys],
                             "profile_rows": [cells[k][1] * cfg.n_intervals * cfg.n_segments for k in keys]}
    studies = book.studies
    family_of = {s["study_id"]: book.family(s["family_id"]) for s in studies}
    out["study"] = {"study_id": [s["study_id"] for s in studies], "study_title": [s["title"] for s in studies],
                    "purpose": [s["purpose"] for s in studies], "story_step": [s.get("story_step", "") for s in studies],
                    "family_id": [s["family_id"] for s in studies], "tariff_id": [s["tariff_id"] for s in studies],
                    "reference_plan_id": [s["reference_plan_id"] for s in studies],
                    "season_id": [family_of[s["study_id"]].season for s in studies],
                    "load_band": [family_of[s["study_id"]].load_band for s in studies],
                    "target_volume_m3": [family_of[s["study_id"]].target_volume_m3 for s in studies]}
    pairs = [(s["study_id"], plan, casebook.case_id(s["family_id"], 0, ordinal)) for s in studies for ordinal, plan in enumerate(cfg.plan_ids)]
    out["study_case"] = {"study_case_id": [f"{a}|{b}" for a, b, _ in pairs], "study_id": [a for a, _, _ in pairs],
                         "plan_id": [b for _, b, _ in pairs], "case_id": [c for _, _, c in pairs],
                         "case_key": [evidence.case_key(cfg, family_of[a], b) for a, b, _ in pairs]}
    return out


def ledger_columns(cfg: Config, cases, book: ledger.Ledger) -> dict:
    """The ledger of a set of cases as table columns, rounded as it is stored: one row for each case and interval."""
    rounded = {name: np.round(getattr(book, name), LEDGER_DECIMALS) for name in ("requested_m3", "delivered_m3", "flow_m3h",
                                                                              "electricity_kwh", "dra_litres", "assumed_lift_kpa")}
    columns = interval_columns(cfg, {"case_id": cases.case_ids}, {"interval_hours": np.tile(book.hours, (len(cases), 1)), **rounded})
    columns["source"] = [ledger.SOURCE] * len(columns["interval_index"])
    return columns


def _need(done, step: str) -> None:
    if done is None:
        raise RuntimeError(f"Run the step {step}() first: the steps of a job build on each other, in their order.")


class CasebookJob:
    """Job 1 in four steps, so that a notebook can run them one at a time and show what each did. run() calls them in
    their order. The steps and their order are the job, whoever calls them: nothing is computed differently."""

    STEPS = ("reference", "ledger", "profiles", "contracts")

    def __init__(self, cfg: Config, store):
        self.cfg, self.store, self.timer = cfg, store, Timer()
        self.book = self.pool = self.loaded = self.summary = None
        self.written = self.count = self.rows = 0

    def reference(self) -> "CasebookJob":
        """Step 1: the reference tables, the scenario families with their split, the cases and the studies."""
        self.timer.resume()
        self.book = casebook.build(self.cfg)
        self.written = 0
        for name, columns in {**reference_tables(self.cfg), **casebook_tables(self.cfg, self.book)}.items():
            self.written += self.store.write(name, columns)
        self.timer.step("casebook: reference tables, families, cases and studies", self.written, SETUP)
        return self

    def ledger(self) -> "CasebookJob":
        """Step 2: the interval ledger of every case, from the study assumptions and the plan choices alone."""
        _need(self.book, "reference")
        self.timer.resume()
        everything = self.book.cases()
        self.count = self.store.write("case_interval_ledger", ledger_columns(self.cfg, everything, ledger.build(self.cfg, everything)))
        self.timer.step("casebook: the interval ledger of every case, from assumptions and plan choices", self.count, SETUP)
        return self

    def profiles(self) -> "CasebookJob":
        """Step 3: the reference profiles of the pool cases, from the stand-in generator. It is not a solver."""
        _need(self.book, "reference")
        self.timer.resume()
        cfg = self.cfg
        self.pool = self.book.cases(splits=set(POOL_SPLITS))
        profiles = physics.reference(cfg, self.pool)
        stored = {name: np.round(profiles.of(name), PROFILE_DECIMALS) for name in ("dp_kpa", "temperature_c")}
        columns = profile_columns(cfg, {"case_id": self.pool.case_ids}, stored)
        columns["source_type"] = [physics.SOURCE_TYPE] * len(columns["interval_index"])
        self.rows = self.store.write("case_profile_reference", columns)
        self.timer.step("casebook: reference profiles of the pool cases from the stand-in", self.rows, SETUP)
        return self

    def contracts(self) -> "CasebookJob":
        """Step 4: the two read-only file contracts for imports, and what is unknown about each possible import."""
        _need(self.pool, "profiles")
        self.timer.resume()
        cfg = self.cfg
        known = {study["study_id"] for study in self.book.studies}
        self.loaded = [adapters.read(cfg, name, cfg.raw["adapters"].get(adapters.CONFIG_KEY[name]), known)
                       for name in (adapters.REFERENCE_EXPORT, adapters.MODEL_PREDICTIONS)]
        self.store.write("adapter_status", adapters.status_rows(self.loaded))
        self.store.write("import_unknown", adapters.unknown_rows())
        self.timer.step("casebook: file contracts for imports", sum(item.rows_read for item in self.loaded), SETUP)
        self.store.put_text("timings/casebook.json", json.dumps(self.timer.steps))
        self.summary = {"casebook_version": self.cfg.casebook_version, "families": len(self.book.families), "pool_cases": len(self.pool),
                        "studies": len(self.book.studies), "candidates": len(self.cfg.plan_ids), "rows_written": self.written + self.count + self.rows,
                        "adapters": {item.adapter: item.status for item in self.loaded}}
        return self

    def run(self) -> dict:
        for step in self.STEPS:
            getattr(self, step)()
        return self.summary

    # ---------------------------------------------------------------------- what a notebook shows after a step
    def split_view(self) -> list:
        """Families and cases by split and season. The split is by family and is fixed here, before anything is computed."""
        _need(self.book, "reference")
        seen: dict = {}
        for family in self.book.families:
            seen.setdefault((family.split, family.season), []).append(family)
        cases: dict = {}
        everything = self.book.cases()
        for split, season in zip(everything.split, everything.season):
            cases[(split, season)] = cases.get((split, season), 0) + 1
        return [{"split": split, "season": season, "families": len(families), "cases": cases.get((split, season), 0),
                 "purpose": ", ".join(sorted({family.purpose for family in families}))} for (split, season), families in sorted(seen.items())]

    def study_view(self) -> list:
        _need(self.book, "reference")
        return [{"study_id": study["study_id"], "family_id": study["family_id"], "reference_plan_id": study["reference_plan_id"],
                 "candidates": len(self.cfg.plan_ids), "title": study["title"]} for study in self.book.studies]

    def contract_view(self) -> list:
        _need(self.loaded, "contracts")
        return [{"adapter": item.adapter, "status": item.status, "rows_read": item.rows_read} for item in self.loaded]


def run(cfg: Config, store) -> dict:
    """Writes every table of the casebook job and returns a short summary."""
    return CasebookJob(cfg, store).run()
