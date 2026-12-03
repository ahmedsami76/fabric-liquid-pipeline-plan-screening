"""The lab's configuration: one JSON file of invented assumptions, read, checked and turned into arrays.

Nothing here is a setting for a pipeline. Pump-mix, DRA and delivery-profile classes are study labels.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import CODE_VERSION, bundle

SCHEMA = "scenario-lab-config/2"
QUANTITIES = ("dp_kpa", "temperature_c")          # signed drop on a directed segment; temperature at its outlet
UNITS = {"dp_kpa": "kPa", "temperature_c": "degC"}
ORIENTATION = {"dp_kpa": "upstream minus downstream on the directed segment", "temperature_c": "at the outlet of the directed segment"}
ROLES = ("reference", "energy_intensive", "dra_intensive")


class ConfigError(ValueError):
    """The configuration cannot be used, and why."""


def canonical(value) -> str:
    """One way to write a JSON value, so that a hash of it is the same everywhere."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value, length: int = 12) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()[:length]


@dataclass
class Config:
    raw: dict
    path: str = ""
    station_ids: list = field(default_factory=list)
    pump_station_ids: list = field(default_factory=list)
    segment_ids: list = field(default_factory=list)
    plan_ids: list = field(default_factory=list)

    # ------------------------------------------------------------------ construction
    def __post_init__(self):
        raw = self.raw
        if raw.get("schema") != SCHEMA:
            raise ConfigError(f"The configuration says schema {raw.get('schema')!r}; this code reads {SCHEMA!r}.")
        stations = sorted(raw["stations"], key=lambda row: row["ordinal"])
        self.stations = stations
        self.station_ids = [row["station_id"] for row in stations]
        self.pump_station_ids = [row["station_id"] for row in stations if row["station_type"] == "pump_station"]
        if self.station_ids[:len(self.pump_station_ids)] != self.pump_station_ids or len(self.station_ids) != len(self.pump_station_ids) + 1:
            raise ConfigError("The line is pump stations in order, followed by one delivery point.")
        self.n_stations, self.n_pump = len(self.station_ids), len(self.pump_station_ids)
        segments = raw["segments"]
        if [row["from_station_id"] for row in segments] != self.pump_station_ids or \
                [row["to_station_id"] for row in segments] != self.station_ids[1:]:
            raise ConfigError("Segments must join the stations in order, one from each pump station to the next location.")
        self.segments = segments
        self.segment_ids = [row["segment_id"] for row in segments]
        self.n_segments = len(segments)
        self.seg_k = np.array([row["resistance_kpa_at_ref"] for row in segments], dtype=float)
        self.seg_static = np.array([row["static_kpa"] for row in segments], dtype=float)
        self.seg_heat = np.array([row["heat_exchange"] for row in segments], dtype=float)
        line = raw["line"]
        self.line_id = line["line_id"]
        self.interval_minutes = int(line["interval_minutes"])
        self.window_hours = float(line["window_hours"])
        self.dt_hours = self.interval_minutes / 60.0
        self.n_intervals = int(round(self.window_hours / self.dt_hours))
        if abs(self.n_intervals * self.dt_hours - self.window_hours) > 1e-9:
            raise ConfigError("The delivery window is not a whole number of intervals.")
        self.q_ref = float(line["q_ref_m3h"])
        self.seed = int(raw["seed"])
        self.standin = raw["standin"]
        self._plans()
        self._bounds()
        self._tariffs()
        self.units_installed = np.array([row["units_installed"] for row in stations if row["station_type"] == "pump_station"], dtype=int)

    def _plans(self) -> None:
        options = self.raw["plan_options"]
        self.pump_mix_ids, self.dra_ids, self.profile_ids = list(options["pump_mix"]), list(options["dra"]), list(options["delivery_profile"])
        plans = []
        for mix in self.pump_mix_ids:
            units = options["pump_mix"][mix]["units"]
            if len(units) != self.n_pump or any(int(u) != u or u < 0 for u in units):
                raise ConfigError(f"Pump mix {mix} needs one whole number of units for each pump station.")
            for dra in self.dra_ids:
                for profile in self.profile_ids:
                    plans.append((mix, dra, profile))
        self.plans = plans
        self.plan_ids = [plan_id(*plan) for plan in plans]
        self.plan_index = {name: number for number, name in enumerate(self.plan_ids)}
        self.plan_units = np.array([options["pump_mix"][mix]["units"] for mix, _, _ in plans], dtype=float)
        self.plan_rated = np.array([options["pump_mix"][mix]["rated_flow_m3h"] for mix, _, _ in plans], dtype=float)
        self.plan_ppm = np.array([options["dra"][dra]["ppm"] for _, dra, _ in plans], dtype=float)
        weights = []
        for name in self.profile_ids:
            row = np.array(options["delivery_profile"][name]["weights"], dtype=float)
            if len(row) != self.n_intervals or (row <= 0).any():
                raise ConfigError(f"Delivery profile {name} needs {self.n_intervals} positive weights, one for each interval.")
            weights.append(row / row.sum())
        self.profile_weights = {name: row for name, row in zip(self.profile_ids, weights)}
        self.plan_weights = np.array([self.profile_weights[profile] for _, _, profile in plans])
        self.named_plans = {}
        for role in ROLES:
            name = plan_id(*options["named_plans"][role])
            if name not in self.plan_index:
                raise ConfigError(f"The {role} plan {name} is not one of the candidates.")
            self.named_plans[role] = name
        self.role_of_plan = {name: role for role, name in self.named_plans.items()}

    def _bounds(self) -> None:
        """The study criteria: a temperature band with two edges and a drop allowance, for each directed segment.
        They are written in the configuration and never derived from what a model produced."""
        criteria = self.raw["study_criteria"]
        nan = float("nan")
        band = criteria["temperature_band_c"]
        self.temperature_lower = np.array([band.get(s, [nan, nan])[0] for s in self.segment_ids], dtype=float)
        self.temperature_upper = np.array([band.get(s, [nan, nan])[1] for s in self.segment_ids], dtype=float)
        self.drop_allowance = np.array([criteria["segment_drop_allowance_kpa"].get(s, nan) for s in self.segment_ids], dtype=float)
        if (self.temperature_lower >= self.temperature_upper).any():
            raise ConfigError("A temperature study band needs a lower edge below its upper edge.")

    def _tariffs(self) -> None:
        self.tariffs = {}
        for name, entry in self.raw["tariffs"].items():
            prices = np.array(entry["cu_per_kwh"], dtype=float)
            if len(prices) != self.n_intervals or (prices < 0).any():
                raise ConfigError(f"Tariff {name} needs {self.n_intervals} prices that are not negative.")
            self.tariffs[name] = prices
        self.dra_price = float(self.raw["prices"]["dra_cu_per_litre"])
        if self.dra_price < 0:
            raise ConfigError("The DRA price cannot be negative.")

    # ------------------------------------------------------------------ versions
    @property
    def casebook_version(self) -> str:
        """Names the casebook: the assumptions that decide its content, and the code that generates it."""
        parts = {key: self.raw[key] for key in ("seed", "line", "stations", "segments", "standin", "ledger", "seasons", "liquid",
                                                "load_bands", "plan_options", "casebook")}
        return "cb-" + digest({"config": parts, "code": CODE_VERSION})

    @property
    def assumptions_version(self) -> str:
        """Names everything a screening run assumes beyond the casebook: criteria, tariffs, prices, tolerances."""
        parts = {key: self.raw[key] for key in ("study_criteria", "tariffs", "prices", "screening", "units")}
        return "as-" + digest(parts)

    @property
    def config_hash(self) -> str:
        return digest(self.raw, 16)

    def season_of_tariff(self, tariff_id: str) -> str:
        return self.raw["tariffs"][tariff_id].get("season", "")

    def load_band(self, target_volume_m3: float) -> str:
        """The load band a target volume falls in, by the band edges; outside all of them, the nearest one's name with a mark."""
        bands = self.raw["load_bands"]
        for name, (low, high) in bands.items():
            if low <= target_volume_m3 < high:
                return name
        names = list(bands)
        return "below-" + names[0] if target_volume_m3 < bands[names[0]][0] else "above-" + names[-1]


def plan_id(pump_mix: str, dra: str, profile: str) -> str:
    return f"{pump_mix}_{dra}_{profile}"


def load(path: str | Path | None = None) -> Config:
    """Reads the configuration. Without a path: the config/lab.json that travels with this package (bundle.py)."""
    path = Path(path) if path else bundle.path("config/lab.json")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"No configuration at {path}.") from None
    except ValueError as error:
        raise ConfigError(f"{path} is not valid JSON: {error}") from None
    return Config(raw, str(path))


def from_dict(raw: dict) -> Config:
    """The same from a dictionary: what a notebook holds, and what a test changes."""
    return Config(json.loads(json.dumps(raw)))
