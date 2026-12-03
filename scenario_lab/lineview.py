"""The line view: the invented line drawn as a schematic, with one plan under two studies, one above the other.

The third local view. It puts the question of the workshop into a picture: the same plan under the summer study
and under the winter study, every directed segment marked by how its prediction stands against a study criterion,
interval by interval, and every pump unit marked as running, idle or taken away by a study input.

What it is. A schematic of one invented line. Stations are placed by their order along the line and by nothing
else. It is not to scale, it is not a route, there is no map under it, and nothing in it is connected to anything:
every mark is read from the tables of a finished run. It is a picture of a study, not of an asset.

What is drawn is decided here, where it is tested. The page only draws it.

  class of a point   how the prediction of one segment in one interval stands against one study criterion, by the
                     comparisons of the screen (screening.py): with its error band wholly beyond the criterion,
                     the band reaching it, or inside with room for the band. It is kept separately for the two
                     quantities. The signed drop is judged against the segment-drop allowance, in kPa; the outlet
                     temperature against the two edges of the temperature band, in degrees C. The two are never
                     added, never ranked against one another and never put on one scale.
  units              for a study and a pump-mix class: how many units a station has, how many a planned
                     unavailability takes away (a study input, not a prediction of anything), how many the plan
                     asks for, and how many of those can run.
  no class           two kinds of prediction are drawn without a class. One comes from inputs outside coverage:
                     the screen does not rely on it to clear a case or to condemn one. The other belongs to a plan
                     that asks for a pump unit the study takes away: it describes a plan the study does not have.

A class is not a status. The status of a candidate is the screen's: it also depends on delivery, on availability,
on coverage and on replays, and the page shows it beside the drawing with its reason. No class and no status
authorizes an operation, and nothing here is a review by an engineer.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np

from . import screening
from .config import QUANTITIES, UNITS, Config

SCHEMATIC = ("Synthetic schematic of an invented line. Not to scale, not a route and not a map: stations are placed by their order along "
             "the line and by nothing else, and nothing in the drawing is connected to an asset.")
INSIDE, REACHES, BEYOND, NO_VALUE = 0, 1, 2, 3
# code, name on the page, the screen's word for the same standing, what it means
CLASSES = (
    {"code": INSIDE, "name": "inside", "standing": screening.INSIDE, "text": "inside the study criterion, with room for the error band"},
    {"code": REACHES, "name": "band reaches the edge", "standing": screening.TOUCHING,
     "text": "the error band reaches the study criterion: a reason for review"},
    {"code": BEYOND, "name": "beyond", "standing": screening.BEYOND, "text": "with its error band, wholly beyond the study criterion"},
    {"code": NO_VALUE, "name": "no value", "standing": "missing", "text": "no prediction or no error band for this point"},
)
# The two ways to mark the segments. One is shown at a time; there is no third that mixes them.
MODES = (
    {"quantity": "dp_kpa", "name": "Drop headroom", "unit": UNITS["dp_kpa"], "digits": 0,
     "what": "the segment-drop study allowance minus the signed drop on the directed segment (upstream minus downstream), a differential in kPa"},
    {"quantity": "temperature_c", "name": "Temperature headroom", "unit": UNITS["temperature_c"], "digits": 1,
     "what": "the distance from the temperature at the segment outlet to the nearer edge of the temperature study band, in degrees C"},
)
# Why the segments of a candidate carry no class, when they do not. The first that applies is the one given.
NO_CLASS = {
    "the plan cannot be run as written": ("The plan asks for a pump unit that this study takes away, so it cannot be run as it is written. Its "
                                          "prediction describes a plan the study does not have, and the segments are drawn without a class."),
    "outside coverage": ("Outside coverage: the screen does not rely on this prediction to clear a case or to condemn one, so the segments "
                         "are drawn without a class."),
}


def no_class(reason_codes: list, coverage: str) -> str:
    """Why a candidate's segments carry no class: one of the keys of NO_CLASS, or nothing when they do carry one."""
    if "pump_unit_unavailable" in reason_codes:
        return "the plan cannot be run as written"
    return "outside coverage" if coverage in (screening.OUTSIDE, screening.UNSEEN) else ""


def _columns(store, name: str, *names: str):
    """Rows of a table as tuples of the named columns, without building a dictionary for each row."""
    columns = store.read(name)
    return zip(*(columns[column] for column in names))


def _records(store, name: str) -> list:
    columns = store.read(name)
    names = list(columns)
    return [dict(zip(names, values)) for values in zip(*(columns[column] for column in names))]


def _number(value, digits: int):
    """A value as the page shows it: None where there is none, a whole number when no decimals are asked for."""
    if value is None or value != value:
        return None
    return int(round(float(value))) if digits == 0 else round(float(value), digits)


def _signed(value: float, digits: int) -> str:
    """A signed number, with no sign on a value that rounds to zero."""
    value = round(value, digits)
    return f"{0:.{digits}f}" if value == 0 else f"{value:+,.{digits}f}"


def _rows_once(rows: list) -> list:
    """What is the same in every interval is written once: one row then stands for all of them."""
    return [rows[0]] if rows and all(row == rows[0] for row in rows) else rows


def _text_once(text: str) -> str:
    return text[0] if text and text == text[0] * len(text) else text


def row_at(rows: list, t: int):
    """Reads what `_rows_once` wrote: the row of interval `t`."""
    return rows[0] if len(rows) == 1 else rows[t]


def code_at(text: str, position: int) -> str:
    """Reads what `_text_once` wrote: the mark of one point, at interval times segments plus segment."""
    return text if len(text) == 1 else text[position]


def case_of(line: dict, study_id: str, plan_id: str) -> dict:
    """One candidate of the line view's payload as a dictionary. The payload keeps the column names once."""
    return dict(zip(line["cases"]["columns"], line["cases"]["rows"][study_id][plan_id]))


def headroom(line: dict, case: dict, quantity: str, t: int, s: int) -> tuple:
    """What the page writes on one segment in one interval: (headroom, nearer edge, class). The headroom is the
    criterion minus the value shown, so that the numbers of a row add up on the page; None where there is no value.
    The edge is "lower" or "upper" for a temperature and empty for a drop."""
    profile = line["profiles"][case["profile"]]
    value, position = row_at(profile[quantity], t)[s], t * len(line["segments"]) + s
    code = int(code_at(profile["classes"][quantity], position))
    if value is None:
        return None, "", code
    if quantity == "dp_kpa":
        return line["criteria"]["drop_allowance"][s] - value, "", code
    edge = "lower" if code_at(profile["edge"], position) == "l" else "upper"
    limit = line["criteria"]["temperature_" + edge][s]
    return (value - limit if edge == "lower" else limit - value), edge, code


def words(line: dict, study_id: str, plan_id: str, quantity: str, t: int) -> str:
    """One drawing in words, as the page says it for a reader who cannot see it: every directed segment with its
    headroom and its class, for one quantity and one interval."""
    case = case_of(line, study_id, plan_id)
    mode = next(mode for mode in line["modes"] if mode["quantity"] == quantity)
    parts = []
    for s, segment in enumerate(line["segments"]):
        margin, _, code = headroom(line, case, quantity, t, s)
        shown = "no value" if margin is None else f"{_signed(margin, mode['digits'])} {mode['unit']}"
        parts.append(f"{segment} {shown}, " + (f"no class: {case['no_class']}" if case["no_class"] else line["classes"][code]["name"]))
    return f"{mode['name']} in interval {line['intervals'][t]}: " + "; ".join(parts)


def point_classes(margin: np.ndarray, width: np.ndarray) -> np.ndarray:
    """The class of every point against one criterion. `margin` is positive on the inside; `width` is the half-width
    of the error band. The comparisons are those of screening._standing, made for each point instead of once for
    the whole profile: beyond when the margin is below minus the width, reaching when it is no more than the width."""
    known = ~(np.isnan(margin) | np.isnan(width))
    out = np.full(margin.shape, NO_VALUE, dtype=np.int8)
    out[known] = INSIDE
    out[known & (margin <= width)] = REACHES
    out[known & (margin < -width)] = BEYOND
    return out


def worse(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """The worse of two classes at every point, in the screen's order: no value, inside, reaching, beyond."""
    rank = lambda codes: np.where(codes == NO_VALUE, -1, codes)      # noqa: E731
    pick = np.maximum(rank(first), rank(second))
    return np.where(pick < 0, NO_VALUE, pick).astype(np.int8)


def standing_of(codes) -> str:
    """The screen's word for a whole profile of classes: what screening._standing says for the same points."""
    codes = np.asarray(codes)
    if (codes == BEYOND).any():
        return screening.BEYOND
    if (codes == REACHES).any():
        return screening.TOUCHING
    return "missing" if (codes == NO_VALUE).any() else screening.INSIDE


def scene(store) -> dict:
    """What there is to draw: the stations in their order with their pump units, and the directed segments between
    them. An order and a count, and nothing else: no position, no length, no height."""
    units: dict = {}
    for row in sorted(_records(store, "ref_pump_unit"), key=lambda row: (row["station_id"], row["unit_ordinal"])):
        units.setdefault(row["station_id"], []).append({"pump_unit_id": row["pump_unit_id"], "unit_name": row["unit_name"]})
    stations = [{"station_id": row["station_id"], "station_name": row["station_name"], "station_type": row["station_type"],
                 "ordinal": row["station_ordinal"], "units": units.get(row["station_id"], [])}
                for row in sorted(_records(store, "ref_station"), key=lambda row: row["station_ordinal"])]
    segments = [{"segment_id": row["segment_id"], "segment_name": row["segment_name"], "ordinal": row["segment_ordinal"],
                 "from_station_id": row["from_station_id"], "to_station_id": row["to_station_id"]}
                for row in sorted(_records(store, "ref_segment"), key=lambda row: row["segment_ordinal"])]
    return {"label": SCHEMATIC, "stations": stations, "segments": segments}


def units_by_study(store, studies: list) -> dict:
    """{study: {pump mix: [for each pump station: installed, unavailable, asked_for, running, short]}}.

    The rule is the casebook's: a planned unavailability takes units away from one station, and a plan that asks
    for more units than are left there cannot be run as planned. `short` is how many it asks for and cannot have.
    Which of a station's units is the one taken away is not a study input; the page draws the last one."""
    installed = {row["station_id"]: row["units_installed"] for row in _records(store, "ref_station") if row["station_type"] == "pump_station"}
    order = [row["station_id"] for row in sorted(_records(store, "ref_station"), key=lambda row: row["station_ordinal"]) if row["station_id"] in installed]
    asked: dict = {}
    for mix, station, count in _columns(store, "ref_pump_mix_station", "pump_mix_id", "station_id", "units_running"):
        asked.setdefault(mix, {})[station] = count
    out: dict = {}
    for study in studies:
        gone = {study["outage_station_id"]: study["outage_units"]} if study["outage_station_id"] else {}
        out[study["study_id"]] = {}
        for mix, by_station in asked.items():
            rows = []
            for station in order:
                left = max(installed[station] - gone.get(station, 0), 0)
                want = by_station.get(station, 0)
                rows.append({"station_id": station, "installed": installed[station], "unavailable": installed[station] - left,
                             "asked_for": want, "running": min(want, left), "short": max(want - left, 0)})
            out[study["study_id"]][mix] = rows
    return out


def payload(cfg: Config, store, data: dict) -> dict:
    """Everything the line view draws, read from the store. `data` is what views.payload gave for the same store:
    its studies, criteria, segments and intervals are used as they are, so that the three pages hold the same facts.

    Predictions that are the same for two studies are written once: a study that changes only the tariff has the
    hydraulics of the study it was made from, and the page can say so because both point at the same profile."""
    segments, n_t = data["segments"], cfg.n_intervals
    place = {name: number for number, name in enumerate(segments)}
    n_s = len(segments)
    screened = _records(store, "case_screening")
    index = {(row["study_id"], row["plan_id"]): number for number, row in enumerate(screened)}
    n = len(screened)
    value = {quantity: np.full((n, n_t, n_s), np.nan) for quantity in QUANTITIES}
    width = {quantity: np.full((n, n_s), np.nan) for quantity in QUANTITIES}
    for study_id, plan_id, t, segment, dp, temperature, dp_band, temperature_band in _columns(
            store, "case_profile_prediction", "study_id", "plan_id", "interval_index", "segment_id", "dp_kpa", "temperature_c", "dp_band_kpa", "temperature_band_c"):
        i, s = index[(study_id, plan_id)], place[segment]
        for quantity, number, half in (("dp_kpa", dp, dp_band), ("temperature_c", temperature, temperature_band)):
            if number is not None:
                value[quantity][i, t, s] = number
            if half is not None:
                width[quantity][i, s] = half
    # The margins are the screen's own: positive on the inside, each in the unit of its quantity.
    margin = screening.margins(cfg, SimpleNamespace(dp_kpa=value["dp_kpa"], temperature_c=value["temperature_c"]))
    classes = {criterion: point_classes(margin[criterion], np.broadcast_to(width[quantity][:, None, :], margin[criterion].shape))
               for criterion, quantity, _, _ in screening.CRITERIA}
    by_quantity = {"dp_kpa": classes["drop_allowance"], "temperature_c": worse(classes["temperature_lower"], classes["temperature_upper"])}
    nearer_lower = np.nan_to_num(margin["temperature_lower"], nan=np.inf) <= np.nan_to_num(margin["temperature_upper"], nan=np.inf)
    digits = {mode["quantity"]: mode["digits"] for mode in MODES}

    profiles, profile_of = [], {}
    ledgers, ledger_of = [], {}

    def once(entry: dict, held: list, seen: dict) -> int:
        key = json.dumps(entry, sort_keys=True, separators=(",", ":"))
        if key not in seen:
            seen[key] = len(held)
            held.append(entry)
        return seen[key]

    hours: dict = {}
    for study_id, plan_id, t, flow, kwh, e_cu, litres, d_cu in _columns(
            store, "case_interval_cost", "study_id", "plan_id", "interval_index", "flow_m3h", "electricity_kwh", "electricity_cu", "dra_litres", "dra_cu"):
        entry = hours.setdefault((study_id, plan_id), {name: [None] * n_t for name in ("flow_m3h", "electricity_kwh", "electricity_cu", "dra_litres", "dra_cu")})
        entry["flow_m3h"][t], entry["electricity_kwh"][t], entry["electricity_cu"][t] = _number(flow, 0), _number(kwh, 0), _number(e_cu, 0)
        entry["dra_litres"][t], entry["dra_cu"][t] = _number(litres, 1), _number(d_cu, 0)
    cost = {(row["study_id"], row["plan_id"]): row for row in _records(store, "case_cost")}
    proof = {(row["study_id"], row["plan_id"]): row for row in _records(store, "case_evidence")}
    columns = ["profile", "ledger", "electricity_cu", "status", "screened_status", "reason_code", "reason_codes", "coverage", "no_class",
               "drop_headroom_kpa", "drop_segment_id", "drop_interval", "drop_standing", "temperature_headroom_c", "temperature_edge",
               "temperature_segment_id", "temperature_interval", "temperature_standing", "delivered_m3", "target_m3", "delivery_met",
               "total_variable_cost_cu", "evidence_level", "replay_status", "replay_standing", "replay_agrees", "replay_source_type"]
    rows: dict = {}
    for i, row in enumerate(screened):
        key = (row["study_id"], row["plan_id"])
        profile = once({
            **{quantity: _rows_once([[_number(v, digits[quantity]) for v in at] for at in value[quantity][i]]) for quantity in QUANTITIES},
            "band": {quantity: [_number(v, digits[quantity] + 1) for v in width[quantity][i]] for quantity in QUANTITIES},
            "classes": {quantity: _text_once("".join(str(code) for code in by_quantity[quantity][i].ravel())) for quantity in QUANTITIES},
            "edge": _text_once("".join("l" if low else "u" for low in nearer_lower[i].ravel()))}, profiles, profile_of)
        hour = hours[key]
        codes = [code for code in row["all_reason_codes"].split(";") if code]
        ledger = once({name: _rows_once(hour[name]) for name in ("flow_m3h", "electricity_kwh", "dra_litres", "dra_cu")}, ledgers, ledger_of)
        entry = {
            "profile": profile, "ledger": ledger, "electricity_cu": hour["electricity_cu"],
            "status": row["status"], "screened_status": row["screened_status"], "reason_code": row["reason_code"],
            "reason_codes": codes, "coverage": row["coverage"], "no_class": no_class(codes, row["coverage"]),
            "drop_headroom_kpa": _number(row["drop_headroom_kpa"], 2), "drop_segment_id": row["drop_segment_id"], "drop_interval": row["drop_interval"],
            "drop_standing": row["drop_standing"], "temperature_headroom_c": _number(row["temperature_headroom_c"], 3),
            "temperature_edge": row["temperature_edge"], "temperature_segment_id": row["temperature_segment_id"],
            "temperature_interval": row["temperature_interval"], "temperature_standing": row["temperature_standing"],
            "delivered_m3": _number(row["delivered_m3"], 0), "target_m3": _number(row["target_m3"], 0), "delivery_met": cost[key]["delivery_met"],
            "total_variable_cost_cu": _number(cost[key]["total_variable_cost_cu"], 2),
            **{name: proof[key][name] for name in ("evidence_level", "replay_status", "replay_standing", "replay_agrees", "replay_source_type")}}
        rows.setdefault(row["study_id"], {})[row["plan_id"]] = [entry[name] for name in columns]
    prices: dict = {}
    for tariff, t, price in _columns(store, "ref_tariff_interval", "tariff_id", "interval_index", "cu_per_kwh"):
        prices.setdefault(tariff, [None] * n_t)[t] = price
    studies = [{**study, "cu_per_kwh": prices[study["tariff_id"]]} for study in data["studies"]]
    mixes = {row["pump_mix_id"]: row["pump_mix_label"] for row in _records(store, "ref_pump_mix")}
    plans = [{**row, "pump_mix_label": mixes[row["pump_mix_id"]]} for row in _records(store, "plan_candidate")]
    base = next(study for study in studies if study["study_id"] == data["meta"]["base_study"])
    return {
        "meta": {**data["meta"], "schematic": SCHEMATIC, "no_class": dict(NO_CLASS)},
        "scene": scene(store), "modes": list(MODES), "classes": list(CLASSES), "reasons": dict(screening.REASON_TEXT),
        "segments": segments, "segment_names": data["segment_names"], "segment_ends": data["segment_ends"], "intervals": data["intervals"],
        "criteria": data["criteria"], "ladder": data["ladder"], "studies": studies, "plans": plans, "units": units_by_study(store, studies),
        "profiles": profiles, "ledgers": ledgers, "cases": {"columns": columns, "rows": rows},
        "defaults": {"study_a": data["meta"]["base_study"], "study_b": data["meta"]["winter_study"], "plan_id": base["reference_plan_id"],
                     "quantity": MODES[0]["quantity"]},
    }
