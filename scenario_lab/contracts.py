"""The data contracts: every table the lab writes, its grain, its columns, their types and their units.

One definition serves the local CSV files, the Lakehouse Delta tables, the semantic model, the ontology bindings and
the data dictionary (docs/11-data-dictionary.md is generated from this file by tools/build_docs.py). A table that is
not listed here cannot be written: the stores refuse it.

Types are string, int, double and boolean. A missing value is an empty cell in CSV and a null in Delta; a double is
never written as NaN. Units are written out for every measured column. Every pressure is a drop on a directed
segment, upstream minus downstream, in kPa of differential: no table holds an absolute or gauge pressure. Every
table has an evidence class (what kind of thing its values are) and every signed column an orientation.

Three kinds of table must never be confused. A ledger table has one row for each case and interval and is what
volumes, energy and cost are summed from. A profile table has one row for each case, interval and segment and is
never summed. A result table has one row for each study and plan.

Every value in every table is synthetic. Nothing here is a tag, a setpoint or a limit of a real pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass

TYPES = ("string", "int", "double", "boolean")
REPRODUCIBLE, MEASURED = "reproducible from the seed", "measured at run time, different on every run"


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    unit: str
    description: str
    orientation: str = ""        # for a signed or directed quantity: which way it is taken


@dataclass(frozen=True)
class Table:
    name: str
    job: str                 # the job (and notebook) that writes it
    description: str
    key: tuple
    columns: tuple
    nature: str = REPRODUCIBLE

    @property
    def grain(self) -> str:
        return "one row for each " + ", ".join(self.key)

    @property
    def evidence_class(self) -> str:
        return EVIDENCE_CLASS[self.name]

    @property
    def names(self) -> list:
        return [column.name for column in self.columns]

    def column(self, name: str) -> Column:
        return next(column for column in self.columns if column.name == name)


TABLES: dict = {}
# Which way a signed or directed column is taken, by the column's name. It is the same wherever the name appears.
ORIENTATION = {
    "dp_kpa": "upstream minus downstream on the directed segment",
    "temperature_c": "at the outlet of the directed segment",
    "observed_temperature_c": "at the outlet of the directed segment",
    "modeled_before_c": "at the outlet of the directed segment",
    "modeled_after_c": "at the outlet of the directed segment",
    "dp_band_kpa": "half-width, to both sides of the prediction",
    "temperature_band_c": "half-width, to both sides of the prediction",
    "halfwidth": "half-width, to both sides of the prediction",
    "drop_headroom_kpa": "allowance minus signed drop: positive inside the allowance",
    "replay_drop_headroom_kpa": "allowance minus signed drop: positive inside the allowance",
    "temperature_headroom_c": "distance to the nearer edge of the band: positive inside the band",
    "replay_temperature_headroom_c": "distance to the nearer edge of the band: positive inside the band",
    "bias": "prediction minus reference",
    "bias_before_c": "modeled minus invented observation",
    "bias_after_c": "modeled minus invented observation",
    "max_abs_dp_diff_kpa": "absolute value of replay minus prediction",
    "max_abs_temperature_diff_c": "absolute value of replay minus prediction",
    "delta_vs_reference_cu": "this plan minus the reference plan",
    "lowest_vs_reference_cu": "the lowest-cost choice minus the reference plan",
    "shortfall_m3": "target minus delivered, never negative",
    "price_effect_cu": "second tariff minus first tariff",
    "consumption_effect_cu": "second conditions minus first conditions",
    "total_change_cu": "the later study minus the base study",
}
ASSUMPTION, LEDGER_CLASS, REFERENCE_CLASS = "invented assumption", "ledger estimate from assumptions", "synthetic reference simulation (stand-in generator)"
PREDICTION, RESULT, RECORD = "prediction of a screening estimator", "screen result", "record of the run"
OBSERVATION = "invented offline observation, not field data"


def _table(name: str, job: str, description: str, key: str, columns: str, nature: str = REPRODUCIBLE) -> None:
    parsed = []
    for line in columns.strip().splitlines():
        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 4 or parts[1] not in TYPES:
            raise ValueError(f"Table {name}: cannot read the column line {line!r}.")
        parsed.append(Column(*parts, ORIENTATION.get(parts[0], "")))
    keys = tuple(part.strip() for part in key.split(","))
    known = {column.name for column in parsed}
    if not set(keys) <= known or len(known) != len(parsed):
        raise ValueError(f"Table {name}: a key column is not a column, or a column is listed twice.")
    TABLES[name] = Table(name, job, description, keys, tuple(parsed), nature)


CASEBOOK, TRAIN, SCREEN, THERMAL = "casebook", "train", "screen", "thermal"

# ------------------------------------------------------------------------------------------- the fictional line
_table("ref_line", CASEBOOK, "The one fictional study line, and the units every other table uses.", "line_id", """
line_id | string | | Identifier of the fictional line
line_name | string | | Its name, which says that it is fictional
interval_minutes | int | min | Length of one study interval: one steady-state slice
window_hours | double | h | Length of the delivery window that a study covers
n_intervals | int | | Intervals in the window
pressure_drop_unit | string | | Unit of every pressure drop: kPa, a differential. No table holds an absolute or gauge pressure
pressure_drop_orientation | string | | How every pressure drop is signed: upstream minus downstream on a directed segment
temperature_unit | string | | Unit of every temperature
volume_unit | string | | Unit of every volume
energy_unit | string | | Unit of every energy
dra_unit | string | | Unit of every DRA quantity
currency_unit | string | | The fictional currency unit
notice | string | | What this casebook is, and is not
casebook_version | string | | Names the casebook: its assumptions and the code that generates it
""")
_table("ref_station", CASEBOOK, "The locations of the line in order: pump stations by ordinal, then one delivery point.", "station_id", """
station_id | string | | Ordinal identifier of the location
line_id | string | | The line it is on
station_ordinal | int | | Position along the line, 1 first
station_name | string | | Ordinal name, such as Station 1
station_type | string | | pump_station or delivery_point
units_installed | int | | Pump units installed (0 at the delivery point)
""")
_table("ref_pump_unit", CASEBOOK, "The pump units of each pump station, by ordinal. Liquid pumps; nothing here is a compressor.", "pump_unit_id", """
pump_unit_id | string | | Ordinal identifier of the unit
station_id | string | | The pump station it is in
unit_ordinal | int | | Position in the station, 1 first
unit_name | string | | Ordinal name, such as Station 1 unit 2
""")
_table("ref_segment", CASEBOOK, "The directed segments of the line: from one location to the next, with an abstract resistance class instead of dimensions.", "segment_id", """
segment_id | string | | Ordinal identifier of the directed segment
line_id | string | | The line it is on
segment_ordinal | int | | Position along the line, 1 first
segment_name | string | | Ordinal name, such as Segment 1: Station 1 to Station 2
from_station_id | string | | The upstream location: where the segment starts
to_station_id | string | | The downstream location: where the segment ends, and where its outlet temperature is taken
direction | string | | The direction in words, upstream location first
resistance_class | string | | Abstract class of hydraulic resistance. Not a length, a diameter or a roughness
""")
_table("ref_study_criterion", CASEBOOK, "The illustrative study criteria a profile is screened against: a temperature band with two edges and a drop allowance for each segment. They are not operating limits.", "criterion_id", """
criterion_id | string | | Identifier of the criterion
segment_id | string | | The directed segment it applies to
quantity | string | | temperature_c or dp_kpa
edge | string | | lower or upper for the temperature band; allowance for the segment drop
value | double | see unit | The edge, in the unit of its quantity
unit | string | | degC, or kPa of differential
orientation | string | | How the quantity is taken: at the segment outlet, or upstream minus downstream
note | string | | That the criterion is illustrative and was set independently of any model
""")
_table("ref_study_function", CASEBOOK, "The four jobs a hydraulics team does, and where this lab stands on each.", "function_id", """
function_id | string | | Identifier of the job
job | string | | The job
place | string | | Its place here: the lab, an optional illustration, a distinct planning job, or outside
in_this_lab | string | | What the lab does about it, and what it does not
""")
_table("ref_season", CASEBOOK, "The two seasons of the casebook and the ranges their scenario families are drawn from.", "season_id", """
season_id | string | | summer or winter
season_label | string | | Display name
ground_temp_low_c | double | degC | Lowest ground temperature drawn for the season
ground_temp_high_c | double | degC | Highest ground temperature drawn for the season
inlet_temp_low_c | double | degC | Lowest liquid temperature entering the line
inlet_temp_high_c | double | degC | Highest liquid temperature entering the line
""")
_table("ref_tariff", CASEBOOK, "The synthetic electricity tariffs.", "tariff_id", """
tariff_id | string | | Identifier of the tariff
tariff_label | string | | Display name, which says that it is synthetic
season_id | string | | The season it is declared for; empty for the flat tariff
mean_cu_per_kwh | double | CU/kWh | Mean price over the window
min_cu_per_kwh | double | CU/kWh | Lowest interval price
max_cu_per_kwh | double | CU/kWh | Highest interval price
""")
_table("ref_tariff_interval", CASEBOOK, "The price of electricity in each interval of each tariff.", "tariff_id, interval_index", """
tariff_id | string | | The tariff
interval_index | int | | Interval of the window, 0 first
interval_label | string | | Start of the interval as hh:mm into the window
cu_per_kwh | double | CU/kWh | Price of electricity in the interval
""")
_table("ref_interval", CASEBOOK, "The intervals of the delivery window.", "interval_index", """
interval_index | int | | Interval of the window, 0 first
interval_label | string | | Start of the interval as hh:mm into the window
interval_hours | double | h | Length of the interval
""")
_table("ref_price", CASEBOOK, "Prices that do not vary by interval.", "price_id", """
price_id | string | | Identifier of the price
item | string | | What is priced
value | double | CU/L | The price
unit | string | | Its unit
""")
_table("ref_pump_mix", CASEBOOK, "Pump-mix classes: abstract study labels for how many units run. Not a setting for any station.", "pump_mix_id", """
pump_mix_id | string | | Identifier of the class
pump_mix_label | string | | Display name
units_running_total | int | | Units running along the whole line
rated_flow_m3h | double | m3/h | The largest flow the class is taken to deliver
""")
_table("ref_pump_mix_station", CASEBOOK, "Units running at each pump station under each pump-mix class.", "pump_mix_id, station_id", """
pump_mix_id | string | | The class
station_id | string | | The pump station
units_running | int | | Units running there under the class
""")
_table("ref_dra_class", CASEBOOK, "Drag-reducing agent (DRA) classes: abstract study labels for a concentration.", "dra_id", """
dra_id | string | | Identifier of the class
dra_label | string | | Display name
dra_ppm | double | ppm | Concentration by volume at each injection point
""")
_table("ref_delivery_profile", CASEBOOK, "Delivery-profile classes: how the same total volume is spread over the window.", "profile_id", """
profile_id | string | | Identifier of the class
profile_label | string | | Display name
largest_share | double | | Largest share of the volume in one interval
smallest_share | double | | Smallest share of the volume in one interval
""")
_table("ref_delivery_profile_interval", CASEBOOK, "Share of the target volume in each interval of each delivery profile.", "profile_id, interval_index", """
profile_id | string | | The class
interval_index | int | | Interval of the window, 0 first
volume_share | double | | Share of the target volume delivered in the interval; shares add up to 1
""")
_table("ref_month", CASEBOOK, "Twelve fictional planning periods of thirty study days, for the cost plan. Not calendar months.", "month_id", """
month_id | string | | Identifier of the period, P01 to P12
month_number | int | | 1 to 12
month_label | string | | Display name, such as Period 01
season_id | string | | The season assumed for the period
study_days | int | d | Study days in the period
""")
_table("plan_candidate", CASEBOOK, "Every candidate plan: one pump-mix class, one DRA class, one delivery profile.", "plan_id", """
plan_id | string | | Identifier of the plan
pump_mix_id | string | | Its pump-mix class
dra_id | string | | Its DRA class
profile_id | string | | Its delivery-profile class
plan_role | string | | reference, energy_intensive or dra_intensive for the three named plans; otherwise empty
plan_label | string | | Display name
units_running_total | int | | Units running along the line
dra_ppm | double | ppm | DRA concentration
rated_flow_m3h | double | m3/h | The largest flow its pump-mix class is taken to deliver
""")

# ------------------------------------------------------------------------------------------------- the casebook
_table("scenario_family", CASEBOOK, "One independent scenario: liquid, ground and load conditions. A family stays whole in one split.", "family_id", """
family_id | string | | Identifier of the family
season_id | string | | Its season
load_band | string | | low, medium or high; marked below- or above- when outside all three
target_volume_m3 | double | m3 | Volume to deliver in the window
ground_temp_c | double | degC | Ground temperature
inlet_temp_c | double | degC | Liquid temperature entering the line
viscosity_cst_15c | double | cSt | Kinematic viscosity of the liquid at 15 degC
density_kg_m3 | double | kg/m3 | Density of the liquid
split | string | | train, tune, calibrate, test, challenge or study
purpose | string | | pool (drawn from the seed) or study (written out in the configuration)
replicates | int | | How many times each of its cases is generated with fresh noise
outage_station_id | string | | Station with a planned pump outage as a scenario input; empty when there is none
outage_units | int | | Units out at that station
casebook_version | string | | The casebook it belongs to
""")
_table("scenario_case", CASEBOOK, "One family, one replicate, one plan: the unit that has a profile.", "case_id", """
case_id | string | | Identifier of the case
family_id | string | | Its family
replicate | int | | Replicate number, 0 first
plan_id | string | | Its plan
split | string | | The split of its family
plan_available | boolean | | False when the plan needs a pump unit that the planned outage takes away
""")
_table("split_manifest", CASEBOOK, "How the families are divided, by season and load. Splitting happens before any preprocessing. Families are independent; cases, slices and profile rows are not.", "split, season_id, load_band", """
split | string | | train, tune, calibrate, test, challenge or study
season_id | string | | Season of the cell
load_band | string | | Load band of the cell
families | int | | Independent scenario families in the cell
cases | int | | Cases of those families: every replicate and plan
slices | int | | Steady-state slices: cases times intervals
profile_rows | int | | Rows of one quantity: slices times directed segments. The support of an error measure, not a count of cases
""")
_table("study", CASEBOOK, "One comparison: a scenario family, a tariff and the declared same-season reference plan.", "study_id", """
study_id | string | | Identifier of the study
study_title | string | | What the study asks
purpose | string | | story or edge case
story_step | string | | Where it appears in the ten-minute story; empty when it does not
family_id | string | | The scenario family
tariff_id | string | | The tariff
reference_plan_id | string | | The declared reference plan
season_id | string | | Season of the family
load_band | string | | Load band of the family
target_volume_m3 | double | m3 | The delivery promise that is held fixed
""")
_table("study_case", CASEBOOK, "The candidates of each study: every plan, with the case that carries its ledger and its profile.", "study_id, plan_id", """
study_case_id | string | | study_id and plan_id joined by a bar
study_id | string | | The study
plan_id | string | | The candidate plan
case_id | string | | The case of the study's family that carries this plan
case_key | string | | Names the assumptions of the case. A replay has to carry the same key to be compared
""")
_table("case_profile_reference", CASEBOOK, "Reference profiles of the pool cases from the seeded stand-in generator: segment drop and outlet temperature. Not solver output, and not an observation.", "case_id, interval_index, segment_id", """
case_id | string | | The case
interval_index | int | | Interval of the window, 0 first: one steady-state slice
segment_id | string | | The directed segment
dp_kpa | double | kPa | Signed pressure drop on the segment, a differential
temperature_c | double | degC | Temperature of the liquid at the segment outlet
source_type | string | | Where the values come from: synthetic_stand_in
""")
_table("case_interval_ledger", CASEBOOK, "The interval ledger of every case: delivery, electricity and DRA estimated from assumptions and plan choices before anything is simulated. One row for each case and interval; never sum a profile table instead.", "case_id, interval_index", """
case_id | string | | The case
interval_index | int | | Interval of the window, 0 first
interval_hours | double | h | Duration of the interval
requested_m3 | double | m3 | Volume the delivery profile asks for in the interval
delivered_m3 | double | m3 | Volume delivered: the request, capped at the rated flow of the pump-mix class
flow_m3h | double | m3/h | Flow of the interval
electricity_kwh | double | kWh | Electricity of the pump stations in the interval, by the ledger's assumptions
dra_litres | double | L | DRA injected in the interval
assumed_lift_kpa | double | kPa | The lift the ledger assumed, summed over the pump stations. An accounting assumption, not a predicted drop
source | string | | Where the values come from: ledger estimate from assumptions
""")
_table("adapter_status", CASEBOOK, "The two read-only file contracts and whether an authorized file was supplied to each.", "adapter", """
adapter | string | | reference_export or model_predictions
contract | string | | The name and version of the file layout
what_it_would_hold | string | | What a file in this contract holds
status | string | | unavailable, loaded or rejected
supplied_path | string | | The configured path, empty when none
rows_read | int | | Rows accepted
rows_rejected | int | | Rows refused
detail | string | | Why, in words
""")
_table("import_unknown", CASEBOOK, "What is not known about each possible import, one thing in each row. A file contract grants none of these, and nothing in the lab can change a status here.", "unknown_id", """
unknown_id | string | | The import and the unknown, as one name
adapter | string | | The possible import
unknown | string | | permission, licensing, execution, interface or data_handling
question | string | | What has to be established, and by somebody who can answer it
status | string | | Always unknown in this lab
note | string | | That the lab does not establish it
""")

# -------------------------------------------------------------------------------------------- models and metrics
_table("model_version", TRAIN, "One row for each fitted estimator, with everything that decides it.", "model_version_id", """
model_version_id | string | | Names the fitted estimator: a hash of everything in this row
estimator | string | | surrogate or baseline
description | string | | What kind of model it is
casebook_version | string | | The casebook it was fitted on
feature_schema | string | | The feature columns, the outputs and the constants of the transforms
split_hash | string | | Which family is in which split
seed | int | | The seed of the casebook
code_version | string | | The version of the calculation code
config_hash | string | | The whole configuration
penalty | double | | The ridge penalty chosen on the tuning families; empty for the baseline
training_families | int | | Independent families it was fitted on
training_cases | int | | Cases of those families
training_slices | int | | Steady-state slices of those cases: the rows of the fit
outputs | int | | Outputs predicted: directed segments times quantities
artifact_path | string | | The file that holds the fitted parameters
""")
_table("model_metric", TRAIN, "Held-out error of each estimator against matched synthetic reference simulation: overall and by season and load, for each quantity. Never against an observation.", "model_version_id, split, slice_type, slice, quantity", """
model_version_id | string | | The fitted estimator
estimator | string | | surrogate or baseline
split | string | | test or challenge
slice_type | string | | overall, season, load_band or season_and_load
slice | string | | The slice
quantity | string | | dp_kpa or temperature_c
unit | string | | kPa of differential, or degC
families | int | | Independent held-out families behind the row
cases | int | | Held-out cases of those families. Not independent of one another
profile_rows | int | | Matched rows: cases times intervals times segments. The support of the measures, not a count of cases
mae | double | see unit | Mean absolute error: the typical error
rmse | double | see unit | Root mean squared error
p95_abs_error | double | see unit | 95th percentile of the absolute error
max_abs_error | double | see unit | Largest absolute error
bias | double | see unit | Mean signed error
r2 | double | | Coefficient of determination; empty where the reference does not vary
band_coverage_observed | double | share | Share of held-out values inside the error band
band_coverage_nominal | double | share | The share the band was calibrated for
weighting | string | | How rows are weighted in every measure of the row
""")
_table("band_calibration", TRAIN, "Half-width of the empirical error band, from validation residuals of the calibration families.", "model_version_id, season_id, segment_id, quantity", """
model_version_id | string | | The fitted estimator
estimator | string | | surrogate or baseline
season_id | string | | Season the band is for
segment_id | string | | The directed segment
quantity | string | | dp_kpa or temperature_c
unit | string | | kPa of differential, or degC
band_quantile | double | share | The quantile of absolute residuals that is the half-width
halfwidth | double | see unit | Half-width of the band
calibration_slices | int | | Slices of the calibration families behind it
""")
_table("coverage_envelope", TRAIN, "What the training families cover: the range of each input, and the families in each season and load.", "kind, name", """
kind | string | | range (an input) or cell (a season and load)
name | string | | The input, or a season and a load band joined by a slash
low | double | | Lowest training value of the input
high | double | | Highest training value of the input
unit | string | | Unit of the input
training_families | int | | Families behind the entry
""")
_table("penalty_search", TRAIN, "Every ridge penalty tried and its error on the tuning families.", "model_version_id, penalty", """
model_version_id | string | | The surrogate's version
penalty | double | | Penalty tried
tune_score | double | | Mean over outputs of the mean absolute error divided by the output's spread in training
chosen | boolean | | True for the penalty that was kept
""")

# -------------------------------------------------------------------------------------- screening and shortlist
_table("scoring_run", SCREEN, "One row for the screening run: the model version it pinned and everything else it used.", "run_id", """
run_id | string | | Names the run: a hash of the versions below
estimator | string | | The estimator that screened
model_version_id | string | | Its pinned version
baseline_version_id | string | | The baseline it was compared with
casebook_version | string | | The casebook
assumptions_version | string | | Criteria, tariffs, prices and tolerances
feature_schema | string | | The feature schema of the model
code_version | string | | The version of the calculation code
seed | int | | The seed of the casebook
studies | int | | Studies screened
candidates | int | | Candidates screened
replays_requested | int | | Replays the shortlists asked for
""")
_table("case_profile_prediction", SCREEN, "The surrogate's predicted profile of every study candidate, with its error band. A profile table: never sum it to get a volume, an energy or a cost.", "study_id, plan_id, interval_index, segment_id", """
study_id | string | | The study
plan_id | string | | The candidate plan
interval_index | int | | Interval of the window, 0 first
segment_id | string | | The directed segment
dp_kpa | double | kPa | Predicted signed pressure drop on the segment, a differential
temperature_c | double | degC | Predicted temperature at the segment outlet
dp_band_kpa | double | kPa | Half-width of the error band of the drop
temperature_band_c | double | degC | Half-width of the error band of the temperature
""")
_table("replay_profile", SCREEN, "Replay profiles of the candidates a shortlist asked to check. From the stand-in unless a file was supplied.", "study_id, plan_id, interval_index, segment_id", """
study_id | string | | The study
plan_id | string | | The candidate plan
interval_index | int | | Interval of the window, 0 first
segment_id | string | | The directed segment
dp_kpa | double | kPa | Replayed signed pressure drop on the segment, a differential
temperature_c | double | degC | Replayed temperature at the segment outlet
source_type | string | | The source class of the replay
""")
_table("case_interval_cost", SCREEN, "The ledger of every study candidate priced by interval under the study's tariff.", "study_id, plan_id, interval_index", """
study_id | string | | The study
plan_id | string | | The candidate plan
interval_index | int | | Interval of the window, 0 first
interval_hours | double | h | Duration of the interval
flow_m3h | double | m3/h | Flow of the interval, from the ledger
delivered_m3 | double | m3 | Volume delivered in the interval, from the ledger
electricity_kwh | double | kWh | Electricity of the interval, from the ledger
cu_per_kwh | double | CU/kWh | Price of electricity in the interval
electricity_cu | double | CU | Electricity times price
dra_litres | double | L | DRA of the interval, from the ledger
dra_cu | double | CU | DRA times its price
""")
_table("case_cost", SCREEN, "Window totals of every study candidate, priced once from the ledger. One row for each study and plan, whatever screened it.", "study_id, plan_id", """
study_case_id | string | | study_id and plan_id joined by a bar
study_id | string | | The study
plan_id | string | | The candidate plan
tariff_id | string | | The tariff of the study
cost_source | string | | Where the quantities come from: ledger estimate from assumptions
electricity_kwh | double | kWh | Electricity over the window
electricity_cu | double | CU | Its modeled cost
dra_litres | double | L | DRA over the window
dra_cu | double | CU | Its modeled cost
total_variable_cost_cu | double | CU | Electricity and DRA added once. Modeled spend, not a booked saving
delivered_m3 | double | m3 | Volume delivered over the window
target_m3 | double | m3 | The promised volume
delivery_met | boolean | | Whether the delivery is within the declared tolerance of the target
cu_per_m3 | double | CU/m3 | Total divided by delivered volume; empty when the promise is not met
window_hours | double | h | The promised window
hours_to_target | double | h | Time at which the cumulative delivery reaches the target less the tolerance; empty when it never does
throughput_m3h | double | m3/h | Delivered volume divided by the window
""")
_table("case_screening", SCREEN, "The status of every study candidate, its reason, and its two headrooms with where each is least. The headrooms are in different units and are never combined.", "study_id, plan_id", """
study_case_id | string | | study_id and plan_id joined by a bar
study_id | string | | The study
plan_id | string | | The candidate plan
case_id | string | | The case that carries the plan
status | string | | eligible, flagged or rejected, after the replays. No status authorizes an operation
status_kind | string | | For a case that is not eligible: whether it fails a check, the evidence is insufficient, or it is too close to tell
screened_status | string | | What the screen said before any replay was looked at
reason_code | string | | The deciding reason; empty for an eligible case
reason_text | string | | The same in words
all_reason_codes | string | | Every reason, the deciding one first, separated by semicolons
coverage | string | | Where the study's inputs stand against the training coverage
temperature_headroom_c | double | degC | Least distance of the predicted temperature to the nearer edge of the band, over the whole profile
temperature_edge | string | | The edge that headroom is to: lower or upper
temperature_segment_id | string | | The segment outlet where it is least
temperature_interval | int | | The interval where it is least
temperature_standing | string | | The prediction with its error band against the band: inside, touching, outside or missing
drop_headroom_kpa | double | kPa | Smallest allowance minus predicted signed drop, over the whole profile
drop_segment_id | string | | The segment where it is smallest
drop_interval | int | | The interval where it is smallest
drop_standing | string | | The prediction with its error band against the allowance: inside, touching, outside or missing
delivered_m3 | double | m3 | Volume delivered, from the ledger
target_m3 | double | m3 | The promised volume
shortfall_m3 | double | m3 | What is missing from the target
estimator | string | | The estimator that screened
model_version_id | string | | Its version
""")
_table("study_ranking", SCREEN, "Eligible candidates ranked by total variable cost, with ties, and the check queue of each study.", "study_id, plan_id", """
study_case_id | string | | study_id and plan_id joined by a bar
study_id | string | | The study
plan_id | string | | The candidate plan
status | string | | eligible, flagged or rejected
rank | int | | Rank by cost among the eligible candidates; empty for the others
tie_group | int | | Number of the tie the candidate is in; empty when its rank is its own
list_order | int | | Place in the listing of the eligible candidates
shortlist_role | string | | Lowest cost eligible, tied for lowest cost, higher margin alternative, reference plan, or empty
total_variable_cost_cu | double | CU | Modeled cost from the ledger
cu_per_m3 | double | CU/m3 | Cost for each delivered m3; empty when the promise is not met
delta_vs_reference_cu | double | CU | Modeled cost difference; empty when the reference plan is not eligible or the candidate is rejected
margin_gained | string | | For the higher margin alternative: the headroom it gains on the lowest-cost choice, in its own unit
margin_traded | string | | For the higher margin alternative: the headroom it gives up, in its own unit
in_shortlist | boolean | | Among the first eligible candidates of the listing, or the reference plan
check_order | int | | Place in the queue of cases whose replay was asked for; empty when it was not
check_reason | string | | Why it was asked for
""")
_table("study_summary", SCREEN, "The outcome of each study in one row.", "study_id", """
study_id | string | | The study
outcome | string | | shortlist, or no feasible shortlist
outcome_detail | string | | Without a shortlist: whether the candidates fail a check or the evidence is insufficient
coverage | string | | Where the study's inputs stand against the training coverage
coverage_note | string | | Which inputs are outside, when any is
candidates | int | | Candidates screened
eligible | int | | Eligible after the replays
flagged | int | | Flagged: uncertain, a review is needed
rejected | int | | Rejected
lowest_cost_plan_id | string | | The first-listed candidate of rank 1; empty without a shortlist
lowest_cost_cu | double | CU | Its modeled cost
tied_for_lowest | int | | Other candidates within the tie tolerance of it
tied_plan_ids | string | | Their plans, separated by semicolons
higher_margin_plan_id | string | | The higher margin alternative, when there is one
higher_margin_cost_cu | double | CU | Its modeled cost
margin_gained | string | | The headroom it gains on the lowest-cost choice, in its own unit
margin_traded | string | | The headroom it gives up, in its own unit
reference_plan_id | string | | The declared same-season reference plan
reference_status | string | | Its status in this study
reference_reason | string | | Why it is not eligible, when it is not
reference_cost_cu | double | CU | Its modeled cost; empty when it is not eligible
lowest_vs_reference_cu | double | CU | Modeled cost difference of the lowest-cost choice; empty when the reference plan is not eligible
delta_suppressed_reason | string | | Why no difference against the reference plan is shown, when none is
queued_for_check | int | | Replays asked for
estimator | string | | The estimator that screened
model_version_id | string | | Its version
screening_seconds | double | s | Computation: predicting, screening and ranking the candidates of the study
seconds_to_shortlist | double | s | Computation: from reading the study's brief to its shortlist with evidence
timing_label | string | | What kind of time this is: measured locally, computation only
""", MEASURED)
_table("case_evidence", SCREEN, "The evidence behind every study candidate: how far up the ladder it has been taken. Evidence is separate from eligibility.", "study_id, plan_id", """
study_case_id | string | | study_id and plan_id joined by a bar
study_id | string | | The study
plan_id | string | | The candidate plan
evidence_level | string | | screened or reference-checked
screened_by | string | | The estimator and version that screened
replay_status | string | | not requested, matched, missing or mismatched
replay_source_type | string | | The source class of the replay
replay_standing | string | | A matched replay against the criteria, compared directly: inside, touching or outside
replay_agrees | string | | What the replay says of the screen's status
max_abs_dp_diff_kpa | double | kPa | Largest discrepancy of the drop between replay and prediction
max_abs_temperature_diff_c | double | degC | Largest discrepancy of the temperature between replay and prediction
replay_share_within_band | double | share | Share of replayed values inside the prediction's error band
replay_drop_headroom_kpa | double | kPa | The replay's own smallest allowance minus signed drop
replay_temperature_headroom_c | double | degC | The replay's own least distance to the nearer edge of the temperature band
solver_check | string | | Always not performed in this lab
engineer_review | string | | Always not performed in this lab
note | string | | What is to be said about the replay
""")
_table("agreement_metric", SCREEN, "How the screen's verdicts stand against reference data, for held-out families and for replays.", "scope, metric", """
scope | string | | test, challenge or study replays
metric | string | | What is counted
value | double | | The count or share
detail | string | | How to read it
""")
_table("price_consumption_effect", SCREEN, "A change of cost between two studies split into what the tariff did and what consumption did.", "comparison_id", """
comparison_id | string | | Identifier of the comparison
basis | string | | same plan, or lowest cost eligible in each study
plan_id | string | | The plan, for a same-plan comparison
base_study_id | string | | First conditions at the first tariff
price_study_id | string | | First conditions at the second tariff
consumption_study_id | string | | Second conditions at the first tariff
both_study_id | string | | Second conditions at the second tariff
shown | boolean | | False when a plan is not eligible in one of the studies: no difference is shown then
suppressed_reason | string | | Why it is not shown
base_cu | double | CU | Cost at the first conditions and tariff
price_effect_cu | double | CU | Change from the tariff alone
consumption_effect_cu | double | CU | Change from conditions alone, at the first tariff
interaction_cu | double | CU | What belongs to neither alone
total_change_cu | double | CU | The whole change; the three parts add up to it
""")
_table("cost_plan_month", SCREEN, "Modeled variable cost by fictional planning period, for the cost plan. Not a forecast and not a budget.", "month_id, plan_basis, cost_line", """
month_id | string | | Planning period
season_id | string | | Season assumed for the period
study_id | string | | The study whose daily cost is carried into the period
plan_basis | string | | lowest cost eligible, higher margin alternative or reference plan
plan_id | string | | The plan that the basis picks in that study; empty when there is none
cost_line | string | | Electricity or DRA
quantity | double | kWh or L | Consumption in the period
quantity_unit | string | | kWh or L
modeled_cost_cu | double | CU | Modeled variable cost in the period; empty when the basis has no eligible plan
delivered_m3 | double | m3 | Volume delivered in the period
study_days | int | d | Study days in the period
""")
_table("quality_check", SCREEN, "Checks the run makes on its own outputs. A failed check is written down, not hidden.", "check_id", """
check_id | string | | Identifier of the check
area | string | | splits, units, accounting, ranking, evidence or contracts
passed | boolean | | Whether it passed
observed | string | | What was found
expected | string | | What was required
""")
_table("run_timing", SCREEN, "Wall time of each step of the run that wrote the tables. Computation only.", "step", """
step | string | | The step
stage | string | | setup, screening, evidence assembly, shortlist triage or checks of the run
seconds | double | s | Wall time
rows | int | | Rows the step handled
environment | string | | Where the run happened: local or fabric
timing_label | string | | What kind of time this is: measured locally, computation only
""", MEASURED)
_table("timing_stage", SCREEN, "What was timed and what was not: setup, screening for each case, time to a decision-ready shortlist, and signoff. Human stages are not measured and nothing is added up into an end-to-end time.", "stage_order", """
stage_order | int | | Order of the stage
stage | string | | The stage
start_event | string | | What starts the clock
stop_event | string | | What stops it
seconds | double | s | Wall time; empty when not measured
batch_size | int | | How many units the time covers; empty when it does not apply
batch_unit | string | | candidate case or study
seconds_per_unit | double | s | The time divided by the batch size
basis | string | | What clock, on what machine
human_work_observed | string | | Always no: nobody's work was observed
status | string | | measured locally: computation only, or not measured
note | string | | What the time does and does not say
""", MEASURED)

# ------------------------------------------------------------------------------- optional thermal illustration
_table("thermal_family", THERMAL, "Optional illustration: the invented conditions behind each family of invented offline observations. These families take no part in training, evaluation, ranking or evidence.", "observation_family_id", """
observation_family_id | string | | Identifier of the invented observation family
role | string | | calibration (the adjustment is fitted on it) or replay (the adjustment is tried on it)
season_id | string | | Season of the invented conditions
target_volume_m3 | double | m3 | Volume of the invented window
ground_temp_c | double | degC | Invented ground temperature
inlet_temp_c | double | degC | Invented inlet temperature
viscosity_cst_15c | double | cSt | Invented viscosity at 15 degC
density_kg_m3 | double | kg/m3 | Invented density
plan_id | string | | The plan the temperatures are modeled for
label | string | | Says that these are invented offline observations and not field data
""")
_table("thermal_observation", THERMAL, "Optional illustration: invented, noisy offline observations of segment outlet temperature, beside the modeled temperature before and after the adjustment. Not field data.", "observation_family_id, interval_index, segment_id", """
observation_family_id | string | | The invented observation family
role | string | | calibration or replay
interval_index | int | | Interval of the window, 0 first
segment_id | string | | The directed segment
observed_temperature_c | double | degC | The invented observation at the segment outlet
modeled_before_c | double | degC | The stand-in's temperature before the adjustment
modeled_after_c | double | degC | The stand-in's temperature with the adjustment
label | string | | Says that the observation is invented and offline, not field data
""")
_table("thermal_adjustment", THERMAL, "Optional illustration: the one thermal parameter fitted on the calibration-only families.", "parameter", """
parameter | string | | The parameter that is adjusted
search_low | double | | Lower end of the search
search_high | double | | Upper end of the search
steps | int | | Values tried
fitted_value | double | | The value with the lowest error on the calibration families
calibration_families | int | | Invented observation families it was fitted on
calibration_rows | int | | Their observations
rmse_before_c | double | degC | Error on those families before the adjustment
rmse_after_c | double | degC | Error on those families with it
label | string | | Says that the observations are invented and offline, not field data
note | string | | That nothing was calibrated, monitored or deployed
""")
_table("thermal_comparison", THERMAL, "Optional illustration: modeled temperature against invented offline observations, before and after the adjustment, for each observation family.", "observation_family_id", """
observation_family_id | string | | The invented observation family
role | string | | calibration or replay
season_id | string | | Season of the invented conditions
observations | int | | Observations of the family
bias_before_c | double | degC | Mean of modeled minus observed, before the adjustment
rmse_before_c | double | degC | Root mean squared difference, before
bias_after_c | double | degC | Mean of modeled minus observed, with the adjustment
rmse_after_c | double | degC | Root mean squared difference, with it
label | string | | Says that the observations are invented and offline, not field data
""")


# What kind of thing the values of each table are. A table of one class is never presented as another.
EVIDENCE_CLASS = {name: ASSUMPTION for name in (
    "ref_line", "ref_station", "ref_pump_unit", "ref_segment", "ref_study_criterion", "ref_study_function", "ref_season", "ref_tariff",
    "ref_tariff_interval", "ref_interval", "ref_price", "ref_pump_mix", "ref_pump_mix_station", "ref_dra_class", "ref_delivery_profile",
    "ref_delivery_profile_interval", "ref_month", "plan_candidate", "scenario_family", "scenario_case", "split_manifest", "study", "study_case")}
EVIDENCE_CLASS.update({
    "case_interval_ledger": LEDGER_CLASS, "case_interval_cost": LEDGER_CLASS + ", priced", "case_cost": LEDGER_CLASS + ", priced",
    "price_consumption_effect": "arithmetic on ledger costs", "cost_plan_month": "arithmetic on ledger costs",
    "case_profile_reference": REFERENCE_CLASS, "replay_profile": REFERENCE_CLASS + ", unless the source says a file was supplied",
    "adapter_status": "status of a file contract", "import_unknown": "status of a file contract",
    "model_version": RECORD, "penalty_search": RECORD, "band_calibration": RECORD, "coverage_envelope": RECORD, "scoring_run": RECORD,
    "quality_check": RECORD, "run_timing": "timing of computation", "timing_stage": "timing of computation",
    "model_metric": "measured against " + REFERENCE_CLASS, "agreement_metric": "measured against " + REFERENCE_CLASS,
    "case_profile_prediction": PREDICTION, "case_screening": RESULT, "study_ranking": RESULT, "study_summary": RESULT,
    "case_evidence": "evidence record",
    "thermal_family": OBSERVATION, "thermal_observation": OBSERVATION, "thermal_adjustment": "illustration on " + OBSERVATION,
    "thermal_comparison": "illustration on " + OBSERVATION})
missing = set(TABLES) ^ set(EVIDENCE_CLASS)
if missing:
    raise ValueError(f"Tables and evidence classes do not match: {sorted(missing)}")


def table(name: str) -> Table:
    try:
        return TABLES[name]
    except KeyError:
        raise KeyError(f"No table named {name} in the data contracts.") from None


def of_job(job: str) -> list:
    return [entry for entry in TABLES.values() if entry.job == job]
