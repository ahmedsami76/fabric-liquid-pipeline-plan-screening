"""Job 2, train and evaluate: the baseline, the surrogate, their error bands and their held-out error.

Order of work, and why it is this order:

  1. the families were split in job 1, before anything was computed from the data;
  2. the reference profiles are read back from the store: training uses what is stored, not what is in memory;
  3. scaling and both estimators are fitted on the training families only;
  4. the ridge penalty is chosen on the tuning families;
  5. the error band is the empirical quantile of absolute residuals on the calibration families;
  6. error and band coverage are measured on the test families (unseen scenarios) and on the challenge families
     (a season and load that no training family has), which nothing before this step has touched.

Every comparison here is between a prediction and the matched synthetic reference simulation of the same case,
interval and segment. Nothing is compared with an observation. A residual is the prediction minus the reference.

The error measures, in degrees C or in kPa of differential: the mean absolute error (the typical error), the root
mean squared error, the 95th percentile and the maximum of the absolute error, and the mean signed error (the bias).
R2 is given where the reference varies. Every profile row of the group counts once and equally: a row is one segment
of one interval of one case. Rows are not independent: the families are, and their number is written beside every
measure, with the number of cases and of rows.

No study is used here. The fitted parameters are written as one JSON file named after the model version.
"""
from __future__ import annotations

import json

import numpy as np

from . import CODE_VERSION, casebook, features, models, screening
from .casebook import CHALLENGE
from .config import Config, digest
from .tables import SETUP, Timer, profile_arrays, split_hash

QUANTITY_UNIT = features.UNITS
TAIL = 0.95
WEIGHTING = "every profile row of the group counts once: one segment of one interval of one case"
DESCRIPTION = {
    models.SURROGATE: "Ridge regression of every segment output on physically motivated features, in closed form. A screening model, not a solver.",
    models.BASELINE: "Lookup of training means by season, pump-mix class and DRA class. Knows nothing of flow or of the liquid.",
}
CURRENT = "models/current.json"


def version_id(cfg: Config, book: casebook.Casebook, estimator: str) -> str:
    """Names a fitted estimator by everything that decides it."""
    recipe = {"estimator": estimator, "casebook": cfg.casebook_version, "features": features.schema_hash(cfg),
              "split": split_hash(book.families), "seed": cfg.seed, "code": CODE_VERSION,
              "band": [cfg.raw["screening"]["band_quantile"], cfg.raw["screening"]["band_min_points"]],
              "penalties": cfg.raw["model"]["ridge_lambdas"] if estimator == models.SURROGATE else None}
    return "mv-" + digest(recipe)


def baseline_keys(cfg: Config, cases) -> list:
    return [(season, cfg.plans[ordinal][0], cfg.plans[ordinal][1]) for season, ordinal in zip(cases.season, cases.plan_ordinal)]


def predict(cfg: Config, estimator: str, fitted, cases, matrix: np.ndarray | None = None) -> np.ndarray:
    """Predicted outputs [cases x intervals, outputs] of either estimator."""
    if estimator == models.SURROGATE:
        return fitted.predict(features.build(cfg, cases)[0] if matrix is None else matrix)
    return np.repeat(fitted.predict(baseline_keys(cfg, cases)), cfg.n_intervals, axis=0)


def read_targets(cfg: Config, store, cases) -> np.ndarray:
    """The stored reference values of a set of cases as [cases x intervals, outputs]."""
    stored = store.read("case_profile_reference")
    arrays = profile_arrays(cfg, stored, cases.case_ids, features.QUANTITIES)
    n = len(cases) * cfg.n_intervals
    return np.stack([arrays[quantity][:, :, position].reshape(n) for position, quantity in features.channels(cfg)], axis=1)


def metric_rows(cfg: Config, version: str, estimator: str, split: str, cases, residuals: np.ndarray, reference: np.ndarray,
                band: models.Band) -> list:
    """Error of one estimator on one split: overall, by season, by load, and by both, for each quantity.
    `residuals` is prediction minus reference, and `reference` the matched reference values, both [slices, outputs]."""
    n_t = cfg.n_intervals
    channels = features.channels(cfg)
    absolute = np.abs(residuals)
    inside = absolute <= np.repeat(band.halfwidth(cases.season), n_t, axis=0)
    season, load, family = np.array(cases.season), np.array(cases.load_band), np.array(cases.family_ids)
    slices = [("overall", "all", np.ones(len(cases), dtype=bool))]
    slices += [("season", name, season == name) for name in sorted(set(cases.season))]
    slices += [("load_band", name, load == name) for name in sorted(set(cases.load_band))]
    slices += [("season_and_load", f"{a} / {b}", (season == a) & (load == b)) for a, b in sorted(set(zip(cases.season, cases.load_band)))]
    rows = []
    for slice_type, label, mask in slices:
        row_mask = np.repeat(mask, n_t)
        for quantity in features.QUANTITIES:
            columns = [number for number, (_, q) in enumerate(channels) if q == quantity]
            errors = absolute[np.ix_(row_mask, columns)].reshape(-1)
            signed = residuals[np.ix_(row_mask, columns)].reshape(-1)
            truth = reference[np.ix_(row_mask, columns)].reshape(-1)
            spread = float(((truth - truth.mean()) ** 2).sum())
            rows.append({"model_version_id": version, "estimator": estimator, "split": split, "slice_type": slice_type, "slice": label,
                         "quantity": quantity, "unit": QUANTITY_UNIT[quantity], "families": len(set(family[mask])),
                         "cases": int(mask.sum()), "profile_rows": int(errors.size), "mae": float(errors.mean()),
                         "rmse": float(np.sqrt((signed ** 2).mean())), "p95_abs_error": float(models.quantile(errors, TAIL)),
                         "max_abs_error": float(errors.max()), "bias": float(signed.mean()),
                         "r2": float(1.0 - (signed ** 2).sum() / spread) if spread > 1e-12 else None,
                         "band_coverage_observed": float(inside[np.ix_(row_mask, columns)].mean()),
                         "band_coverage_nominal": float(band.quantile), "weighting": WEIGHTING})
    return rows


def _need(done, step: str) -> None:
    if done is None:
        raise RuntimeError(f"Run the step {step}() first: the steps of a job build on each other, in their order.")


class Training:
    """Job 2 in four steps, so that a notebook can run them one at a time and show what each did. run() calls them in
    their order. The steps and their order are the job, whoever calls them: nothing is computed differently."""

    STEPS = ("read", "fit", "evaluate", "write")
    NAMES = ("train", "tune", "calibrate", "test", CHALLENGE)

    def __init__(self, cfg: Config, store):
        self.cfg, self.store, self.timer = cfg, store, Timer()
        self.book = self.sets = self.x = self.y = self.columns = None
        self.ridge = self.tried = self.baseline = self.fitted = None
        self.versions = self.bands = self.metrics = self.calibration = None
        self.artifact = self.artifact_path = self.stored_at = self.train_families = self.summary = None

    def read(self) -> "Training":
        """Step 1: the families as job 1 split them, and their stored reference profiles. Training uses what is stored."""
        self.timer.resume()
        cfg, store = self.cfg, self.store
        book = casebook.build(cfg)
        stored_version = set(store.read("scenario_family")["casebook_version"])
        if stored_version != {cfg.casebook_version}:
            raise ValueError(f"The stored casebook is {sorted(stored_version)} and the configuration gives {cfg.casebook_version}. "
                             "Run the casebook job again with this configuration before training.")
        names = self.NAMES
        sets = {name: book.cases(splits={name}) for name in names}
        everything = book.cases(splits=set(names))
        all_targets = read_targets(cfg, store, everything)
        position = {case: number for number, case in enumerate(everything.case_ids)}
        n_t = cfg.n_intervals

        def targets(cases) -> np.ndarray:
            rows = np.array([position[case] for case in cases.case_ids], dtype=int)
            return all_targets[(rows[:, None] * n_t + np.arange(n_t)[None, :]).reshape(-1)]

        y = {name: targets(sets[name]) for name in names}
        x = {name: features.build(cfg, sets[name])[0] for name in names}
        columns = features.column_names(cfg)
        self.book, self.sets, self.x, self.y, self.columns = book, sets, x, y, columns
        self.timer.step("train: read the stored reference profiles and build features", sum(len(v) for v in y.values()), SETUP)
        return self

    def fit(self) -> "Training":
        """Step 2: both estimators on the training families only; the ridge penalty is chosen on the tuning families."""
        _need(self.sets, "read")
        self.timer.resume()
        cfg, x, y, n_t = self.cfg, self.x, self.y, self.cfg.n_intervals
        ridge, tried = models.choose_penalty(x["train"], y["train"], x["tune"], y["tune"], self.columns, cfg.raw["model"]["ridge_lambdas"])
        baseline = models.fit_group_means([key for key in baseline_keys(cfg, self.sets["train"]) for _ in range(n_t)], y["train"])
        self.ridge, self.tried, self.baseline = ridge, tried, baseline
        self.fitted = {models.SURROGATE: ridge, models.BASELINE: baseline}
        self.timer.step("train: fit the baseline and the surrogate, choose the penalty", len(y["train"]), SETUP)
        return self

    def evaluate(self) -> "Training":
        """Step 3: the error band from the calibration families; error and band coverage on families nothing has touched."""
        _need(self.fitted, "fit")
        self.timer.resume()
        cfg, book, sets, x, y, fitted, n_t = self.cfg, self.book, self.sets, self.x, self.y, self.fitted, self.cfg.n_intervals
        row_seasons = [season for season in sets["calibrate"].season for _ in range(n_t)]
        versions, bands, metrics, calibration = {}, {}, [], []
        for estimator in models.ESTIMATORS:
            versions[estimator] = version_id(cfg, book, estimator)
            matrix = x if estimator == models.SURROGATE else None
            residual = predict(cfg, estimator, fitted[estimator], sets["calibrate"], matrix and matrix["calibrate"]) - y["calibrate"]
            bands[estimator] = models.calibrate_band(cfg, residual, row_seasons)
            for split in ("test", CHALLENGE):
                residual = predict(cfg, estimator, fitted[estimator], sets[split], matrix and matrix[split]) - y[split]
                metrics += metric_rows(cfg, versions[estimator], estimator, split, sets[split], residual, y[split], bands[estimator])
            for season, widths in sorted(bands[estimator].by_season.items()):
                for column, (place, quantity) in enumerate(features.channels(cfg)):
                    calibration.append({"model_version_id": versions[estimator], "estimator": estimator, "season_id": season,
                                        "segment_id": cfg.segment_ids[place], "quantity": quantity, "unit": QUANTITY_UNIT[quantity],
                                        "band_quantile": bands[estimator].quantile, "halfwidth": float(widths[column]),
                                        "calibration_slices": bands[estimator].points[season]})
        self.versions, self.bands, self.metrics, self.calibration = versions, bands, metrics, calibration
        self.timer.step("train: calibrate the error bands and measure held-out error", len(y["test"]) + len(y[CHALLENGE]), SETUP)
        return self

    def write(self) -> "Training":
        """Step 4: the model version, its metrics, bands and coverage as tables, and the fitted parameters as one JSON file."""
        _need(self.metrics, "evaluate")
        self.timer.resume()
        cfg, store, book, sets, y = self.cfg, self.store, self.book, self.sets, self.y
        ridge, tried, baseline, versions, bands, metrics, calibration = self.ridge, self.tried, self.baseline, self.versions, self.bands, self.metrics, self.calibration
        train_families = [family for family in book.families if family.split == "train"]
        covered = screening.envelope(cfg, train_families)
        units = {"ground_temp_c": "degC", "inlet_temp_c": "degC", "viscosity_cst_15c": "cSt", "density_kg_m3": "kg/m3", "target_volume_m3": "m3"}
        envelope = [{"kind": "range", "name": name, "low": low, "high": high, "unit": units[name], "training_families": covered["families"]}
                    for name, (low, high) in covered["ranges"].items()]
        envelope += [{"kind": "cell", "name": name.replace("|", " / "), "low": None, "high": None, "unit": "", "training_families": count}
                     for name, count in sorted(covered["cells"].items())]
        artifact = {"schema": "scenario-lab-model/2", "versions": versions, "casebook_version": cfg.casebook_version,
                    "feature_schema": features.schema_hash(cfg), "split_hash": split_hash(book.families), "seed": cfg.seed,
                    "code_version": CODE_VERSION, "surrogate": ridge.to_dict(), "baseline": baseline.to_dict(),
                    "bands": {name: band.to_dict() for name, band in bands.items()}, "coverage": covered,
                    "channels": features.channel_names(cfg)}
        path = f"models/{versions[models.SURROGATE]}.json"
        stored_at = store.put_text(path, json.dumps(artifact, sort_keys=True))
        store.put_text(CURRENT, json.dumps({"artifact": path, "versions": versions}))

        def as_columns(rows: list, table: str) -> dict:
            from .contracts import table as contract
            return {name: [row[name] for row in rows] for name in contract(table).names}

        store.write("model_version", {
            "model_version_id": [versions[e] for e in models.ESTIMATORS], "estimator": list(models.ESTIMATORS),
            "description": [DESCRIPTION[e] for e in models.ESTIMATORS], "casebook_version": [cfg.casebook_version] * 2,
            "feature_schema": [features.schema_hash(cfg)] * 2, "split_hash": [split_hash(book.families)] * 2, "seed": [cfg.seed] * 2,
            "code_version": [CODE_VERSION] * 2, "config_hash": [cfg.config_hash] * 2, "penalty": [ridge.penalty, None],
            "training_families": [len(train_families)] * 2, "training_cases": [len(sets["train"])] * 2,
            "training_slices": [len(y["train"])] * 2, "outputs": [y["train"].shape[1]] * 2, "artifact_path": [path] * 2})
        store.write("model_metric", as_columns(metrics, "model_metric"))
        store.write("band_calibration", as_columns(calibration, "band_calibration"))
        store.write("coverage_envelope", as_columns(envelope, "coverage_envelope"))
        store.write("penalty_search", {"model_version_id": [versions[models.SURROGATE]] * len(tried), "penalty": [row["penalty"] for row in tried],
                                       "tune_score": [row["tune_score"] for row in tried],
                                       "chosen": [row["penalty"] == ridge.penalty for row in tried]})
        self.timer.step("train: write the model version, metrics, bands and coverage", len(metrics) + len(calibration), SETUP)
        store.put_text("timings/train.json", json.dumps(self.timer.steps))
        headline = {(row["estimator"], row["split"], row["quantity"]): row for row in metrics if row["slice_type"] == "overall"}
        self.artifact, self.artifact_path, self.stored_at, self.train_families = artifact, path, stored_at, train_families
        self.summary = {"versions": versions, "penalty": ridge.penalty, "artifact": stored_at,
                        "test_mae": {f"{e}:{q}": round(headline[(e, "test", q)]["mae"], 3) for e in models.ESTIMATORS for q in features.QUANTITIES},
                        "challenge_mae": {f"{e}:{q}": round(headline[(e, CHALLENGE, q)]["mae"], 3) for e in models.ESTIMATORS for q in features.QUANTITIES},
                        "test_band_coverage": {e: round(float(np.mean([headline[(e, "test", q)]["band_coverage_observed"] for q in features.QUANTITIES])), 3)
                                               for e in models.ESTIMATORS}}
        return self

    def run(self) -> dict:
        for step in self.STEPS:
            getattr(self, step)()
        return self.summary

    # ---------------------------------------------------------------------- what a notebook shows after a step
    def split_view(self) -> list:
        """The grouped split: whole families go to one split, so that no scenario is on both sides of a comparison."""
        _need(self.sets, "read")
        use = {"train": "fits both estimators", "tune": "chooses the ridge penalty", "calibrate": "sets the width of the error band",
               "test": "measures error on unseen scenarios", CHALLENGE: "measures error on a season and load no training family has"}
        return [{"split": name, "families": len(set(self.sets[name].family_ids)), "cases": len(self.sets[name]), "profile_rows": int(self.y[name].size),
                 "seasons": ", ".join(sorted(set(self.sets[name].season))), "used_to": use[name]} for name in self.NAMES]

    def penalty_view(self) -> list:
        _need(self.tried, "fit")
        return [{"penalty": row["penalty"], "tune_score": row["tune_score"], "chosen": row["penalty"] == self.ridge.penalty} for row in self.tried]

    def error_view(self, slice_types: tuple = ("overall", "season")) -> list:
        """Held-out error of both estimators, overall and by season, with the share of rows inside the error band."""
        _need(self.metrics, "evaluate")
        return [{"estimator": row["estimator"], "split": row["split"], "slice": row["slice"], "quantity": row["quantity"], "unit": row["unit"],
                 "families": row["families"], "mae": row["mae"], "p95_abs_error": row["p95_abs_error"],
                 "band_coverage_observed": row["band_coverage_observed"], "band_coverage_nominal": row["band_coverage_nominal"]}
                for row in self.metrics if row["slice_type"] in slice_types]

    def band_view(self, estimator: str = models.SURROGATE) -> list:
        _need(self.calibration, "evaluate")
        return [{"season": row["season_id"], "segment": row["segment_id"], "quantity": row["quantity"], "unit": row["unit"],
                 "halfwidth": row["halfwidth"], "quantile": row["band_quantile"], "calibration_rows": row["calibration_slices"]}
                for row in self.calibration if row["estimator"] == estimator]

    def stored_view(self) -> list:
        _need(self.summary, "write")
        return [{"what": "surrogate version", "value": self.versions[models.SURROGATE]}, {"what": "baseline version", "value": self.versions[models.BASELINE]},
                {"what": "fitted parameters", "value": self.stored_at}, {"what": "casebook version", "value": self.cfg.casebook_version},
                {"what": "feature schema", "value": self.artifact["feature_schema"]}, {"what": "split hash", "value": self.artifact["split_hash"]},
                {"what": "seed", "value": str(self.cfg.seed)}, {"what": "code version", "value": CODE_VERSION}]

    def tracking_record(self) -> dict:
        """What a tracking server would be told of this training: plain values only, the same ones the tables hold.
        tracking.py sends it; nothing in the lab reads anything back from a tracking server."""
        _need(self.summary, "write")
        metrics = {}
        for row in self.metrics:
            if row["slice_type"] in ("overall", "season"):
                key = f"{row['split']}.{row['slice']}.{row['quantity']}"
                metrics[f"{key}.mae.{row['estimator']}"] = float(row["mae"])
                metrics[f"{key}.band_coverage.{row['estimator']}"] = float(row["band_coverage_observed"])
        return {"run_name": self.versions[models.SURROGATE],
                "params": {"model_version_id": self.versions[models.SURROGATE], "baseline_version_id": self.versions[models.BASELINE],
                           "casebook_version": self.cfg.casebook_version, "feature_schema": self.artifact["feature_schema"],
                           "split_hash": self.artifact["split_hash"], "seed": self.cfg.seed, "code_version": CODE_VERSION,
                           "config_hash": self.cfg.config_hash, "ridge_penalty": self.ridge.penalty, "line_id": self.cfg.line_id,
                           "training_families": len(self.train_families), "training_cases": len(self.sets["train"]),
                           "features": len(self.columns), "outputs": int(self.y["train"].shape[1])},
                "metrics": metrics,
                "tags": {"data": "synthetic", "line_id": self.cfg.line_id, "estimator": DESCRIPTION[models.SURROGATE],
                         "reference": "a synthetic stand-in generator, not a hydraulic solver",
                         "use": "screening for a shortlist; a prediction clears nothing and authorizes no operation"},
                "artifact": self.artifact, "artifact_name": self.artifact_path.rsplit("/", 1)[-1],
                "example": self.x["test"][:5].tolist()}


def run(cfg: Config, store) -> dict:
    return Training(cfg, store).run()


def load(store) -> dict:
    """The fitted estimators, bands and coverage of the current model, from the store."""
    pointer = json.loads(store.get_text(CURRENT))
    artifact = json.loads(store.get_text(pointer["artifact"]))
    return {"versions": artifact["versions"], "casebook_version": artifact["casebook_version"],
            "feature_schema": artifact["feature_schema"], models.SURROGATE: models.Ridge.from_dict(artifact["surrogate"]),
            models.BASELINE: models.GroupMeans.from_dict(artifact["baseline"]),
            "bands": {name: models.Band.from_dict(data) for name, data in artifact["bands"].items()}, "coverage": artifact["coverage"]}
