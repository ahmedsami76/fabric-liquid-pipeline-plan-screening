"""The two estimators the lab compares, and the empirical error band of each.

  baseline   a lookup of training-set means: for a season, a pump-mix class and a DRA class, the mean of every
             output over the training rows of that group. Where a group was never seen, the season's mean, then
             the overall mean. It knows nothing of flow or of the liquid.
  surrogate  a ridge regression of every output on the features of features.py, solved in closed form. One
             strength of the penalty for all outputs, chosen on the tuning families.

Both are fitted on the training families only. Scaling is fitted on the training rows only. The error band is the
90th percentile (by default) of the absolute residuals on the calibration families, for each output and season. No
test family, no challenge family and no study is used for any of it.

Everything is plain numpy, in closed form, so that the same code gives the same model on a laptop and in a Fabric
notebook, to within the last digits of floating-point arithmetic.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import Config

SURROGATE, BASELINE = "surrogate", "baseline"
ESTIMATORS = (SURROGATE, BASELINE)


# ------------------------------------------------------------------------------------------------ surrogate
@dataclass
class Ridge:
    names: list
    mean: np.ndarray
    scale: np.ndarray
    weights: np.ndarray            # [features, channels], for scaled features; row 0 is the intercept
    penalty: float

    def predict(self, matrix: np.ndarray) -> np.ndarray:
        return _scaled(matrix, self.mean, self.scale) @ self.weights

    def to_dict(self) -> dict:
        return {"kind": "ridge", "names": self.names, "mean": self.mean.tolist(), "scale": self.scale.tolist(),
                "weights": self.weights.tolist(), "penalty": self.penalty}

    @staticmethod
    def from_dict(data: dict) -> "Ridge":
        return Ridge(list(data["names"]), np.array(data["mean"]), np.array(data["scale"]), np.array(data["weights"]), float(data["penalty"]))


def _scaled(matrix: np.ndarray, mean: np.ndarray, scale: np.ndarray) -> np.ndarray:
    out = (matrix - mean) / scale
    out[:, 0] = 1.0                 # the bias column is left as it is
    return out


def fit_ridge(matrix: np.ndarray, values: np.ndarray, names: list, penalty: float) -> Ridge:
    """Ridge regression in closed form. The intercept is not penalised. `penalty` is for each training row."""
    mean, scale = matrix.mean(axis=0), matrix.std(axis=0)
    mean[0], scale[0] = 0.0, 1.0
    scale = np.where(scale < 1e-12, 1.0, scale)
    x = _scaled(matrix, mean, scale)
    gram = x.T @ x
    ridge = penalty * len(x) * np.eye(x.shape[1])
    ridge[0, 0] = 0.0
    weights = np.linalg.solve(gram + ridge, x.T @ values)
    return Ridge(list(names), mean, scale, weights, float(penalty))


def choose_penalty(train_x, train_y, tune_x, tune_y, names, penalties) -> tuple[Ridge, list]:
    """The penalty with the lowest error on the tuning families: the mean over the outputs of each output's mean
    absolute error divided by that output's spread in training. Ties go to the stronger penalty."""
    spread = np.maximum(train_y.std(axis=0), 1e-9)
    tried = []
    for penalty in sorted(penalties):
        model = fit_ridge(train_x, train_y, names, penalty)
        score = float(np.mean(np.abs(model.predict(tune_x) - tune_y).mean(axis=0) / spread))
        tried.append({"penalty": float(penalty), "tune_score": score})
    best = min(tried, key=lambda row: (round(row["tune_score"], 9), -row["penalty"]))
    return fit_ridge(train_x, train_y, names, best["penalty"]), tried


# ------------------------------------------------------------------------------------------------- baseline
@dataclass
class GroupMeans:
    groups: dict                    # "season|pump_mix|dra" -> [channels]
    seasons: dict                   # season -> [channels]
    overall: np.ndarray

    def predict(self, keys: list) -> np.ndarray:
        """One row of outputs for each key (season, pump_mix, dra), the same for every interval of a case."""
        out = np.empty((len(keys), len(self.overall)))
        for row, (season, mix, dra) in enumerate(keys):
            found = self.groups.get(f"{season}|{mix}|{dra}")
            out[row] = found if found is not None else self.seasons.get(season, self.overall)
        return out

    def to_dict(self) -> dict:
        return {"kind": "group_means", "groups": {key: np.asarray(value).tolist() for key, value in self.groups.items()},
                "seasons": {key: np.asarray(value).tolist() for key, value in self.seasons.items()}, "overall": self.overall.tolist()}

    @staticmethod
    def from_dict(data: dict) -> "GroupMeans":
        return GroupMeans({key: np.array(value) for key, value in data["groups"].items()},
                          {key: np.array(value) for key, value in data["seasons"].items()}, np.array(data["overall"]))


def fit_group_means(keys: list, values: np.ndarray) -> GroupMeans:
    """keys: one (season, pump_mix, dra) for each row of values."""
    sums: dict = {}
    for row, key in enumerate(keys):
        for name in (f"{key[0]}|{key[1]}|{key[2]}", f"season:{key[0]}"):
            total, count = sums.get(name, (0.0, 0))
            sums[name] = (total + values[row], count + 1)
    groups = {name: total / count for name, (total, count) in sums.items() if not name.startswith("season:")}
    seasons = {name[7:]: total / count for name, (total, count) in sums.items() if name.startswith("season:")}
    return GroupMeans(groups, seasons, values.mean(axis=0))


# ----------------------------------------------------------------------------------------------- error band
@dataclass
class Band:
    """The half-width of the empirical error band of one estimator: for a season and an output."""
    quantile: float
    by_season: dict                 # season -> [channels]
    pooled: np.ndarray              # [channels]: every calibration row, for a season the calibration never saw
    points: dict = field(default_factory=dict)        # season -> number of calibration rows behind it

    def halfwidth(self, seasons: list) -> np.ndarray:
        """[cases, channels] for the seasons of the cases."""
        return np.array([self.by_season.get(season, self.pooled) for season in seasons])

    def to_dict(self) -> dict:
        return {"quantile": self.quantile, "by_season": {key: np.asarray(value).tolist() for key, value in self.by_season.items()},
                "pooled": self.pooled.tolist(), "points": dict(self.points)}

    @staticmethod
    def from_dict(data: dict) -> "Band":
        return Band(float(data["quantile"]), {key: np.array(value) for key, value in data["by_season"].items()},
                    np.array(data["pooled"]), dict(data.get("points", {})))


def quantile(values: np.ndarray, level: float, axis: int = 0) -> np.ndarray:
    """A quantile by sorting and linear interpolation, written out so that it is the same under every numpy."""
    ordered = np.sort(values, axis=axis)
    count = ordered.shape[axis]
    place = level * (count - 1)
    low, high = int(np.floor(place)), int(np.ceil(place))
    take = lambda index: np.take(ordered, index, axis=axis)      # noqa: E731
    return take(low) + (take(high) - take(low)) * (place - low)


def calibrate_band(cfg: Config, residuals: np.ndarray, row_seasons: list) -> Band:
    """The band from the residuals of the calibration families: one row for each (case, interval)."""
    screening = cfg.raw["screening"]
    level, minimum = screening["band_quantile"], screening["band_min_points"]
    absolute = np.abs(residuals)
    pooled = quantile(absolute, level)
    seasons = np.array(row_seasons)
    by_season, points = {}, {}
    for season in sorted(set(row_seasons)):
        rows = absolute[seasons == season]
        points[season] = int(len(rows))
        # A season with too few calibration rows gets the wider of its own band and the pooled one.
        by_season[season] = quantile(rows, level) if len(rows) >= minimum else np.maximum(quantile(rows, level), pooled)
    return Band(float(level), by_season, pooled, points)
