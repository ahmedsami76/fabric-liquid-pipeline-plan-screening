# Data dictionary

Generated from `scenario_lab/contracts.py` by `python tools/build_docs.py`. Change the contracts, not this file.

Every table exists twice with the same columns: as a CSV file under `out/tables/` after a local run, and as a Delta table in the
Lakehouse `ScenarioLabLH` after the pipeline has run. **Every value is synthetic.** Internal working material.

- Types: `string`, `int`, `double`, `boolean`. A missing value is an empty cell in CSV and a null in Delta; a double is never NaN.
- A pressure is only ever a **drop on a directed segment, upstream minus downstream, in kPa of differential**. No table holds an absolute or
  gauge pressure, and none can be worked out from what the tables hold.
- Temperatures are **degrees C at a segment outlet**. Volumes are **m3**, flows **m3/h**, energy **kWh**, DRA **litres**.
- Currency is **CU**, a fictional unit. Costs are modeled energy and chemical spend, not booked savings.
- Study criteria are illustrative. They are not operating limits.
- Every table says its **grain** (what one row is), and its **evidence class** (what kind of thing its values are). A column that is signed or
  directed says its **orientation**: which way the difference is taken.
- Three kinds of table are never to be confused. A **ledger** table has one row for each case and interval: volumes, energy and cost are summed
  from it. A **profile** table has one row for each case, interval and segment, and is never summed. A **result** table has one row for each
  study and plan.
- "Reproducible" tables are byte-for-byte the same on every run of one configuration on one machine. "Measured" tables hold timings.
- The four `thermal_*` tables exist only after the optional thermal illustration was run. Every row of them carries the label
  "invented offline observation — not field data", and nothing else in the lab reads them.

## Job 1, the casebook (notebook 01)

| Table | Grain | Evidence class | What it holds |
|---|---|---|---|
| [`ref_line`](#ref_line) | one row for each line_id | invented assumption | The one fictional study line, and the units every other table uses. |
| [`ref_station`](#ref_station) | one row for each station_id | invented assumption | The locations of the line in order: pump stations by ordinal, then one delivery point. |
| [`ref_pump_unit`](#ref_pump_unit) | one row for each pump_unit_id | invented assumption | The pump units of each pump station, by ordinal. Liquid pumps; nothing here is a compressor. |
| [`ref_segment`](#ref_segment) | one row for each segment_id | invented assumption | The directed segments of the line: from one location to the next, with an abstract resistance class instead of dimensions. |
| [`ref_study_criterion`](#ref_study_criterion) | one row for each criterion_id | invented assumption | The illustrative study criteria a profile is screened against: a temperature band with two edges and a drop allowance for each segment. They are not operating limits. |
| [`ref_study_function`](#ref_study_function) | one row for each function_id | invented assumption | The four jobs a hydraulics team does, and where this lab stands on each. |
| [`ref_season`](#ref_season) | one row for each season_id | invented assumption | The two seasons of the casebook and the ranges their scenario families are drawn from. |
| [`ref_tariff`](#ref_tariff) | one row for each tariff_id | invented assumption | The synthetic electricity tariffs. |
| [`ref_tariff_interval`](#ref_tariff_interval) | one row for each tariff_id, interval_index | invented assumption | The price of electricity in each interval of each tariff. |
| [`ref_interval`](#ref_interval) | one row for each interval_index | invented assumption | The intervals of the delivery window. |
| [`ref_price`](#ref_price) | one row for each price_id | invented assumption | Prices that do not vary by interval. |
| [`ref_pump_mix`](#ref_pump_mix) | one row for each pump_mix_id | invented assumption | Pump-mix classes: abstract study labels for how many units run. Not a setting for any station. |
| [`ref_pump_mix_station`](#ref_pump_mix_station) | one row for each pump_mix_id, station_id | invented assumption | Units running at each pump station under each pump-mix class. |
| [`ref_dra_class`](#ref_dra_class) | one row for each dra_id | invented assumption | Drag-reducing agent (DRA) classes: abstract study labels for a concentration. |
| [`ref_delivery_profile`](#ref_delivery_profile) | one row for each profile_id | invented assumption | Delivery-profile classes: how the same total volume is spread over the window. |
| [`ref_delivery_profile_interval`](#ref_delivery_profile_interval) | one row for each profile_id, interval_index | invented assumption | Share of the target volume in each interval of each delivery profile. |
| [`ref_month`](#ref_month) | one row for each month_id | invented assumption | Twelve fictional planning periods of thirty study days, for the cost plan. Not calendar months. |
| [`plan_candidate`](#plan_candidate) | one row for each plan_id | invented assumption | Every candidate plan: one pump-mix class, one DRA class, one delivery profile. |
| [`scenario_family`](#scenario_family) | one row for each family_id | invented assumption | One independent scenario: liquid, ground and load conditions. A family stays whole in one split. |
| [`scenario_case`](#scenario_case) | one row for each case_id | invented assumption | One family, one replicate, one plan: the unit that has a profile. |
| [`split_manifest`](#split_manifest) | one row for each split, season_id, load_band | invented assumption | How the families are divided, by season and load. Splitting happens before any preprocessing. Families are independent; cases, slices and profile rows are not. |
| [`study`](#study) | one row for each study_id | invented assumption | One comparison: a scenario family, a tariff and the declared same-season reference plan. |
| [`study_case`](#study_case) | one row for each study_id, plan_id | invented assumption | The candidates of each study: every plan, with the case that carries its ledger and its profile. |
| [`case_profile_reference`](#case_profile_reference) | one row for each case_id, interval_index, segment_id | synthetic reference simulation (stand-in generator) | Reference profiles of the pool cases from the seeded stand-in generator: segment drop and outlet temperature. Not solver output, and not an observation. |
| [`case_interval_ledger`](#case_interval_ledger) | one row for each case_id, interval_index | ledger estimate from assumptions | The interval ledger of every case: delivery, electricity and DRA estimated from assumptions and plan choices before anything is simulated. One row for each case and interval; never sum a profile table instead. |
| [`adapter_status`](#adapter_status) | one row for each adapter | status of a file contract | The two read-only file contracts and whether an authorized file was supplied to each. |
| [`import_unknown`](#import_unknown) | one row for each unknown_id | status of a file contract | What is not known about each possible import, one thing in each row. A file contract grants none of these, and nothing in the lab can change a status here. |

## Job 2, train and evaluate (notebook 02)

| Table | Grain | Evidence class | What it holds |
|---|---|---|---|
| [`model_version`](#model_version) | one row for each model_version_id | record of the run | One row for each fitted estimator, with everything that decides it. |
| [`model_metric`](#model_metric) | one row for each model_version_id, split, slice_type, slice, quantity | measured against synthetic reference simulation (stand-in generator) | Held-out error of each estimator against matched synthetic reference simulation: overall and by season and load, for each quantity. Never against an observation. |
| [`band_calibration`](#band_calibration) | one row for each model_version_id, season_id, segment_id, quantity | record of the run | Half-width of the empirical error band, from validation residuals of the calibration families. |
| [`coverage_envelope`](#coverage_envelope) | one row for each kind, name | record of the run | What the training families cover: the range of each input, and the families in each season and load. |
| [`penalty_search`](#penalty_search) | one row for each model_version_id, penalty | record of the run | Every ridge penalty tried and its error on the tuning families. |

## Job 3, screen and shortlist (notebook 03)

| Table | Grain | Evidence class | What it holds |
|---|---|---|---|
| [`scoring_run`](#scoring_run) | one row for each run_id | record of the run | One row for the screening run: the model version it pinned and everything else it used. |
| [`case_profile_prediction`](#case_profile_prediction) | one row for each study_id, plan_id, interval_index, segment_id | prediction of a screening estimator | The surrogate's predicted profile of every study candidate, with its error band. A profile table: never sum it to get a volume, an energy or a cost. |
| [`replay_profile`](#replay_profile) | one row for each study_id, plan_id, interval_index, segment_id | synthetic reference simulation (stand-in generator), unless the source says a file was supplied | Replay profiles of the candidates a shortlist asked to check. From the stand-in unless a file was supplied. |
| [`case_interval_cost`](#case_interval_cost) | one row for each study_id, plan_id, interval_index | ledger estimate from assumptions, priced | The ledger of every study candidate priced by interval under the study's tariff. |
| [`case_cost`](#case_cost) | one row for each study_id, plan_id | ledger estimate from assumptions, priced | Window totals of every study candidate, priced once from the ledger. One row for each study and plan, whatever screened it. |
| [`case_screening`](#case_screening) | one row for each study_id, plan_id | screen result | The status of every study candidate, its reason, and its two headrooms with where each is least. The headrooms are in different units and are never combined. |
| [`study_ranking`](#study_ranking) | one row for each study_id, plan_id | screen result | Eligible candidates ranked by total variable cost, with ties, and the check queue of each study. |
| [`study_summary`](#study_summary) | one row for each study_id | screen result | The outcome of each study in one row. |
| [`case_evidence`](#case_evidence) | one row for each study_id, plan_id | evidence record | The evidence behind every study candidate: how far up the ladder it has been taken. Evidence is separate from eligibility. |
| [`agreement_metric`](#agreement_metric) | one row for each scope, metric | measured against synthetic reference simulation (stand-in generator) | How the screen's verdicts stand against reference data, for held-out families and for replays. |
| [`price_consumption_effect`](#price_consumption_effect) | one row for each comparison_id | arithmetic on ledger costs | A change of cost between two studies split into what the tariff did and what consumption did. |
| [`cost_plan_month`](#cost_plan_month) | one row for each month_id, plan_basis, cost_line | arithmetic on ledger costs | Modeled variable cost by fictional planning period, for the cost plan. Not a forecast and not a budget. |
| [`quality_check`](#quality_check) | one row for each check_id | record of the run | Checks the run makes on its own outputs. A failed check is written down, not hidden. |
| [`run_timing`](#run_timing) | one row for each step | timing of computation | Wall time of each step of the run that wrote the tables. Computation only. |
| [`timing_stage`](#timing_stage) | one row for each stage_order | timing of computation | What was timed and what was not: setup, screening for each case, time to a decision-ready shortlist, and signoff. Human stages are not measured and nothing is added up into an end-to-end time. |

## Optional: the thermal illustration (notebook 10). Not part of a run

| Table | Grain | Evidence class | What it holds |
|---|---|---|---|
| [`thermal_family`](#thermal_family) | one row for each observation_family_id | invented offline observation, not field data | Optional illustration: the invented conditions behind each family of invented offline observations. These families take no part in training, evaluation, ranking or evidence. |
| [`thermal_observation`](#thermal_observation) | one row for each observation_family_id, interval_index, segment_id | invented offline observation, not field data | Optional illustration: invented, noisy offline observations of segment outlet temperature, beside the modeled temperature before and after the adjustment. Not field data. |
| [`thermal_adjustment`](#thermal_adjustment) | one row for each parameter | illustration on invented offline observation, not field data | Optional illustration: the one thermal parameter fitted on the calibration-only families. |
| [`thermal_comparison`](#thermal_comparison) | one row for each observation_family_id | illustration on invented offline observation, not field data | Optional illustration: modeled temperature against invented offline observations, before and after the adjustment, for each observation family. |

### ref_line

The one fictional study line, and the units every other table uses.

Grain: one row for each line_id. Key: `line_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `line_id` | string |  |  | Identifier of the fictional line |
| `line_name` | string |  |  | Its name, which says that it is fictional |
| `interval_minutes` | int | min |  | Length of one study interval: one steady-state slice |
| `window_hours` | double | h |  | Length of the delivery window that a study covers |
| `n_intervals` | int |  |  | Intervals in the window |
| `pressure_drop_unit` | string |  |  | Unit of every pressure drop: kPa, a differential. No table holds an absolute or gauge pressure |
| `pressure_drop_orientation` | string |  |  | How every pressure drop is signed: upstream minus downstream on a directed segment |
| `temperature_unit` | string |  |  | Unit of every temperature |
| `volume_unit` | string |  |  | Unit of every volume |
| `energy_unit` | string |  |  | Unit of every energy |
| `dra_unit` | string |  |  | Unit of every DRA quantity |
| `currency_unit` | string |  |  | The fictional currency unit |
| `notice` | string |  |  | What this casebook is, and is not |
| `casebook_version` | string |  |  | Names the casebook: its assumptions and the code that generates it |

### ref_station

The locations of the line in order: pump stations by ordinal, then one delivery point.

Grain: one row for each station_id. Key: `station_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `station_id` | string |  |  | Ordinal identifier of the location |
| `line_id` | string |  |  | The line it is on |
| `station_ordinal` | int |  |  | Position along the line, 1 first |
| `station_name` | string |  |  | Ordinal name, such as Station 1 |
| `station_type` | string |  |  | pump_station or delivery_point |
| `units_installed` | int |  |  | Pump units installed (0 at the delivery point) |

### ref_pump_unit

The pump units of each pump station, by ordinal. Liquid pumps; nothing here is a compressor.

Grain: one row for each pump_unit_id. Key: `pump_unit_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `pump_unit_id` | string |  |  | Ordinal identifier of the unit |
| `station_id` | string |  |  | The pump station it is in |
| `unit_ordinal` | int |  |  | Position in the station, 1 first |
| `unit_name` | string |  |  | Ordinal name, such as Station 1 unit 2 |

### ref_segment

The directed segments of the line: from one location to the next, with an abstract resistance class instead of dimensions.

Grain: one row for each segment_id. Key: `segment_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `segment_id` | string |  |  | Ordinal identifier of the directed segment |
| `line_id` | string |  |  | The line it is on |
| `segment_ordinal` | int |  |  | Position along the line, 1 first |
| `segment_name` | string |  |  | Ordinal name, such as Segment 1: Station 1 to Station 2 |
| `from_station_id` | string |  |  | The upstream location: where the segment starts |
| `to_station_id` | string |  |  | The downstream location: where the segment ends, and where its outlet temperature is taken |
| `direction` | string |  |  | The direction in words, upstream location first |
| `resistance_class` | string |  |  | Abstract class of hydraulic resistance. Not a length, a diameter or a roughness |

### ref_study_criterion

The illustrative study criteria a profile is screened against: a temperature band with two edges and a drop allowance for each segment. They are not operating limits.

Grain: one row for each criterion_id. Key: `criterion_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `criterion_id` | string |  |  | Identifier of the criterion |
| `segment_id` | string |  |  | The directed segment it applies to |
| `quantity` | string |  |  | temperature_c or dp_kpa |
| `edge` | string |  |  | lower or upper for the temperature band; allowance for the segment drop |
| `value` | double | see unit |  | The edge, in the unit of its quantity |
| `unit` | string |  |  | degC, or kPa of differential |
| `orientation` | string |  |  | How the quantity is taken: at the segment outlet, or upstream minus downstream |
| `note` | string |  |  | That the criterion is illustrative and was set independently of any model |

### ref_study_function

The four jobs a hydraulics team does, and where this lab stands on each.

Grain: one row for each function_id. Key: `function_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `function_id` | string |  |  | Identifier of the job |
| `job` | string |  |  | The job |
| `place` | string |  |  | Its place here: the lab, an optional illustration, a distinct planning job, or outside |
| `in_this_lab` | string |  |  | What the lab does about it, and what it does not |

### ref_season

The two seasons of the casebook and the ranges their scenario families are drawn from.

Grain: one row for each season_id. Key: `season_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `season_id` | string |  |  | summer or winter |
| `season_label` | string |  |  | Display name |
| `ground_temp_low_c` | double | degC |  | Lowest ground temperature drawn for the season |
| `ground_temp_high_c` | double | degC |  | Highest ground temperature drawn for the season |
| `inlet_temp_low_c` | double | degC |  | Lowest liquid temperature entering the line |
| `inlet_temp_high_c` | double | degC |  | Highest liquid temperature entering the line |

### ref_tariff

The synthetic electricity tariffs.

Grain: one row for each tariff_id. Key: `tariff_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `tariff_id` | string |  |  | Identifier of the tariff |
| `tariff_label` | string |  |  | Display name, which says that it is synthetic |
| `season_id` | string |  |  | The season it is declared for; empty for the flat tariff |
| `mean_cu_per_kwh` | double | CU/kWh |  | Mean price over the window |
| `min_cu_per_kwh` | double | CU/kWh |  | Lowest interval price |
| `max_cu_per_kwh` | double | CU/kWh |  | Highest interval price |

### ref_tariff_interval

The price of electricity in each interval of each tariff.

Grain: one row for each tariff_id, interval_index. Key: `tariff_id, interval_index`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `tariff_id` | string |  |  | The tariff |
| `interval_index` | int |  |  | Interval of the window, 0 first |
| `interval_label` | string |  |  | Start of the interval as hh:mm into the window |
| `cu_per_kwh` | double | CU/kWh |  | Price of electricity in the interval |

### ref_interval

The intervals of the delivery window.

Grain: one row for each interval_index. Key: `interval_index`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `interval_index` | int |  |  | Interval of the window, 0 first |
| `interval_label` | string |  |  | Start of the interval as hh:mm into the window |
| `interval_hours` | double | h |  | Length of the interval |

### ref_price

Prices that do not vary by interval.

Grain: one row for each price_id. Key: `price_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `price_id` | string |  |  | Identifier of the price |
| `item` | string |  |  | What is priced |
| `value` | double | CU/L |  | The price |
| `unit` | string |  |  | Its unit |

### ref_pump_mix

Pump-mix classes: abstract study labels for how many units run. Not a setting for any station.

Grain: one row for each pump_mix_id. Key: `pump_mix_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `pump_mix_id` | string |  |  | Identifier of the class |
| `pump_mix_label` | string |  |  | Display name |
| `units_running_total` | int |  |  | Units running along the whole line |
| `rated_flow_m3h` | double | m3/h |  | The largest flow the class is taken to deliver |

### ref_pump_mix_station

Units running at each pump station under each pump-mix class.

Grain: one row for each pump_mix_id, station_id. Key: `pump_mix_id, station_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `pump_mix_id` | string |  |  | The class |
| `station_id` | string |  |  | The pump station |
| `units_running` | int |  |  | Units running there under the class |

### ref_dra_class

Drag-reducing agent (DRA) classes: abstract study labels for a concentration.

Grain: one row for each dra_id. Key: `dra_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `dra_id` | string |  |  | Identifier of the class |
| `dra_label` | string |  |  | Display name |
| `dra_ppm` | double | ppm |  | Concentration by volume at each injection point |

### ref_delivery_profile

Delivery-profile classes: how the same total volume is spread over the window.

Grain: one row for each profile_id. Key: `profile_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `profile_id` | string |  |  | Identifier of the class |
| `profile_label` | string |  |  | Display name |
| `largest_share` | double |  |  | Largest share of the volume in one interval |
| `smallest_share` | double |  |  | Smallest share of the volume in one interval |

### ref_delivery_profile_interval

Share of the target volume in each interval of each delivery profile.

Grain: one row for each profile_id, interval_index. Key: `profile_id, interval_index`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `profile_id` | string |  |  | The class |
| `interval_index` | int |  |  | Interval of the window, 0 first |
| `volume_share` | double |  |  | Share of the target volume delivered in the interval; shares add up to 1 |

### ref_month

Twelve fictional planning periods of thirty study days, for the cost plan. Not calendar months.

Grain: one row for each month_id. Key: `month_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `month_id` | string |  |  | Identifier of the period, P01 to P12 |
| `month_number` | int |  |  | 1 to 12 |
| `month_label` | string |  |  | Display name, such as Period 01 |
| `season_id` | string |  |  | The season assumed for the period |
| `study_days` | int | d |  | Study days in the period |

### plan_candidate

Every candidate plan: one pump-mix class, one DRA class, one delivery profile.

Grain: one row for each plan_id. Key: `plan_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `plan_id` | string |  |  | Identifier of the plan |
| `pump_mix_id` | string |  |  | Its pump-mix class |
| `dra_id` | string |  |  | Its DRA class |
| `profile_id` | string |  |  | Its delivery-profile class |
| `plan_role` | string |  |  | reference, energy_intensive or dra_intensive for the three named plans; otherwise empty |
| `plan_label` | string |  |  | Display name |
| `units_running_total` | int |  |  | Units running along the line |
| `dra_ppm` | double | ppm |  | DRA concentration |
| `rated_flow_m3h` | double | m3/h |  | The largest flow its pump-mix class is taken to deliver |

### scenario_family

One independent scenario: liquid, ground and load conditions. A family stays whole in one split.

Grain: one row for each family_id. Key: `family_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `family_id` | string |  |  | Identifier of the family |
| `season_id` | string |  |  | Its season |
| `load_band` | string |  |  | low, medium or high; marked below- or above- when outside all three |
| `target_volume_m3` | double | m3 |  | Volume to deliver in the window |
| `ground_temp_c` | double | degC |  | Ground temperature |
| `inlet_temp_c` | double | degC |  | Liquid temperature entering the line |
| `viscosity_cst_15c` | double | cSt |  | Kinematic viscosity of the liquid at 15 degC |
| `density_kg_m3` | double | kg/m3 |  | Density of the liquid |
| `split` | string |  |  | train, tune, calibrate, test, challenge or study |
| `purpose` | string |  |  | pool (drawn from the seed) or study (written out in the configuration) |
| `replicates` | int |  |  | How many times each of its cases is generated with fresh noise |
| `outage_station_id` | string |  |  | Station with a planned pump outage as a scenario input; empty when there is none |
| `outage_units` | int |  |  | Units out at that station |
| `casebook_version` | string |  |  | The casebook it belongs to |

### scenario_case

One family, one replicate, one plan: the unit that has a profile.

Grain: one row for each case_id. Key: `case_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `case_id` | string |  |  | Identifier of the case |
| `family_id` | string |  |  | Its family |
| `replicate` | int |  |  | Replicate number, 0 first |
| `plan_id` | string |  |  | Its plan |
| `split` | string |  |  | The split of its family |
| `plan_available` | boolean |  |  | False when the plan needs a pump unit that the planned outage takes away |

### split_manifest

How the families are divided, by season and load. Splitting happens before any preprocessing. Families are independent; cases, slices and profile rows are not.

Grain: one row for each split, season_id, load_band. Key: `split, season_id, load_band`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `split` | string |  |  | train, tune, calibrate, test, challenge or study |
| `season_id` | string |  |  | Season of the cell |
| `load_band` | string |  |  | Load band of the cell |
| `families` | int |  |  | Independent scenario families in the cell |
| `cases` | int |  |  | Cases of those families: every replicate and plan |
| `slices` | int |  |  | Steady-state slices: cases times intervals |
| `profile_rows` | int |  |  | Rows of one quantity: slices times directed segments. The support of an error measure, not a count of cases |

### study

One comparison: a scenario family, a tariff and the declared same-season reference plan.

Grain: one row for each study_id. Key: `study_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `study_id` | string |  |  | Identifier of the study |
| `study_title` | string |  |  | What the study asks |
| `purpose` | string |  |  | story or edge case |
| `story_step` | string |  |  | Where it appears in the ten-minute story; empty when it does not |
| `family_id` | string |  |  | The scenario family |
| `tariff_id` | string |  |  | The tariff |
| `reference_plan_id` | string |  |  | The declared reference plan |
| `season_id` | string |  |  | Season of the family |
| `load_band` | string |  |  | Load band of the family |
| `target_volume_m3` | double | m3 |  | The delivery promise that is held fixed |

### study_case

The candidates of each study: every plan, with the case that carries its ledger and its profile.

Grain: one row for each study_id, plan_id. Key: `study_id, plan_id`. Evidence class: invented assumption. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `study_case_id` | string |  |  | study_id and plan_id joined by a bar |
| `study_id` | string |  |  | The study |
| `plan_id` | string |  |  | The candidate plan |
| `case_id` | string |  |  | The case of the study's family that carries this plan |
| `case_key` | string |  |  | Names the assumptions of the case. A replay has to carry the same key to be compared |

### case_profile_reference

Reference profiles of the pool cases from the seeded stand-in generator: segment drop and outlet temperature. Not solver output, and not an observation.

Grain: one row for each case_id, interval_index, segment_id. Key: `case_id, interval_index, segment_id`. Evidence class: synthetic reference simulation (stand-in generator). Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `case_id` | string |  |  | The case |
| `interval_index` | int |  |  | Interval of the window, 0 first: one steady-state slice |
| `segment_id` | string |  |  | The directed segment |
| `dp_kpa` | double | kPa | upstream minus downstream on the directed segment | Signed pressure drop on the segment, a differential |
| `temperature_c` | double | degC | at the outlet of the directed segment | Temperature of the liquid at the segment outlet |
| `source_type` | string |  |  | Where the values come from: synthetic_stand_in |

### case_interval_ledger

The interval ledger of every case: delivery, electricity and DRA estimated from assumptions and plan choices before anything is simulated. One row for each case and interval; never sum a profile table instead.

Grain: one row for each case_id, interval_index. Key: `case_id, interval_index`. Evidence class: ledger estimate from assumptions. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `case_id` | string |  |  | The case |
| `interval_index` | int |  |  | Interval of the window, 0 first |
| `interval_hours` | double | h |  | Duration of the interval |
| `requested_m3` | double | m3 |  | Volume the delivery profile asks for in the interval |
| `delivered_m3` | double | m3 |  | Volume delivered: the request, capped at the rated flow of the pump-mix class |
| `flow_m3h` | double | m3/h |  | Flow of the interval |
| `electricity_kwh` | double | kWh |  | Electricity of the pump stations in the interval, by the ledger's assumptions |
| `dra_litres` | double | L |  | DRA injected in the interval |
| `assumed_lift_kpa` | double | kPa |  | The lift the ledger assumed, summed over the pump stations. An accounting assumption, not a predicted drop |
| `source` | string |  |  | Where the values come from: ledger estimate from assumptions |

### adapter_status

The two read-only file contracts and whether an authorized file was supplied to each.

Grain: one row for each adapter. Key: `adapter`. Evidence class: status of a file contract. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `adapter` | string |  |  | reference_export or model_predictions |
| `contract` | string |  |  | The name and version of the file layout |
| `what_it_would_hold` | string |  |  | What a file in this contract holds |
| `status` | string |  |  | unavailable, loaded or rejected |
| `supplied_path` | string |  |  | The configured path, empty when none |
| `rows_read` | int |  |  | Rows accepted |
| `rows_rejected` | int |  |  | Rows refused |
| `detail` | string |  |  | Why, in words |

### import_unknown

What is not known about each possible import, one thing in each row. A file contract grants none of these, and nothing in the lab can change a status here.

Grain: one row for each unknown_id. Key: `unknown_id`. Evidence class: status of a file contract. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `unknown_id` | string |  |  | The import and the unknown, as one name |
| `adapter` | string |  |  | The possible import |
| `unknown` | string |  |  | permission, licensing, execution, interface or data_handling |
| `question` | string |  |  | What has to be established, and by somebody who can answer it |
| `status` | string |  |  | Always unknown in this lab |
| `note` | string |  |  | That the lab does not establish it |

### model_version

One row for each fitted estimator, with everything that decides it.

Grain: one row for each model_version_id. Key: `model_version_id`. Evidence class: record of the run. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `model_version_id` | string |  |  | Names the fitted estimator: a hash of everything in this row |
| `estimator` | string |  |  | surrogate or baseline |
| `description` | string |  |  | What kind of model it is |
| `casebook_version` | string |  |  | The casebook it was fitted on |
| `feature_schema` | string |  |  | The feature columns, the outputs and the constants of the transforms |
| `split_hash` | string |  |  | Which family is in which split |
| `seed` | int |  |  | The seed of the casebook |
| `code_version` | string |  |  | The version of the calculation code |
| `config_hash` | string |  |  | The whole configuration |
| `penalty` | double |  |  | The ridge penalty chosen on the tuning families; empty for the baseline |
| `training_families` | int |  |  | Independent families it was fitted on |
| `training_cases` | int |  |  | Cases of those families |
| `training_slices` | int |  |  | Steady-state slices of those cases: the rows of the fit |
| `outputs` | int |  |  | Outputs predicted: directed segments times quantities |
| `artifact_path` | string |  |  | The file that holds the fitted parameters |

### model_metric

Held-out error of each estimator against matched synthetic reference simulation: overall and by season and load, for each quantity. Never against an observation.

Grain: one row for each model_version_id, split, slice_type, slice, quantity. Key: `model_version_id, split, slice_type, slice, quantity`. Evidence class: measured against synthetic reference simulation (stand-in generator). Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `model_version_id` | string |  |  | The fitted estimator |
| `estimator` | string |  |  | surrogate or baseline |
| `split` | string |  |  | test or challenge |
| `slice_type` | string |  |  | overall, season, load_band or season_and_load |
| `slice` | string |  |  | The slice |
| `quantity` | string |  |  | dp_kpa or temperature_c |
| `unit` | string |  |  | kPa of differential, or degC |
| `families` | int |  |  | Independent held-out families behind the row |
| `cases` | int |  |  | Held-out cases of those families. Not independent of one another |
| `profile_rows` | int |  |  | Matched rows: cases times intervals times segments. The support of the measures, not a count of cases |
| `mae` | double | see unit |  | Mean absolute error: the typical error |
| `rmse` | double | see unit |  | Root mean squared error |
| `p95_abs_error` | double | see unit |  | 95th percentile of the absolute error |
| `max_abs_error` | double | see unit |  | Largest absolute error |
| `bias` | double | see unit | prediction minus reference | Mean signed error |
| `r2` | double |  |  | Coefficient of determination; empty where the reference does not vary |
| `band_coverage_observed` | double | share |  | Share of held-out values inside the error band |
| `band_coverage_nominal` | double | share |  | The share the band was calibrated for |
| `weighting` | string |  |  | How rows are weighted in every measure of the row |

### band_calibration

Half-width of the empirical error band, from validation residuals of the calibration families.

Grain: one row for each model_version_id, season_id, segment_id, quantity. Key: `model_version_id, season_id, segment_id, quantity`. Evidence class: record of the run. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `model_version_id` | string |  |  | The fitted estimator |
| `estimator` | string |  |  | surrogate or baseline |
| `season_id` | string |  |  | Season the band is for |
| `segment_id` | string |  |  | The directed segment |
| `quantity` | string |  |  | dp_kpa or temperature_c |
| `unit` | string |  |  | kPa of differential, or degC |
| `band_quantile` | double | share |  | The quantile of absolute residuals that is the half-width |
| `halfwidth` | double | see unit | half-width, to both sides of the prediction | Half-width of the band |
| `calibration_slices` | int |  |  | Slices of the calibration families behind it |

### coverage_envelope

What the training families cover: the range of each input, and the families in each season and load.

Grain: one row for each kind, name. Key: `kind, name`. Evidence class: record of the run. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `kind` | string |  |  | range (an input) or cell (a season and load) |
| `name` | string |  |  | The input, or a season and a load band joined by a slash |
| `low` | double |  |  | Lowest training value of the input |
| `high` | double |  |  | Highest training value of the input |
| `unit` | string |  |  | Unit of the input |
| `training_families` | int |  |  | Families behind the entry |

### penalty_search

Every ridge penalty tried and its error on the tuning families.

Grain: one row for each model_version_id, penalty. Key: `model_version_id, penalty`. Evidence class: record of the run. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `model_version_id` | string |  |  | The surrogate's version |
| `penalty` | double |  |  | Penalty tried |
| `tune_score` | double |  |  | Mean over outputs of the mean absolute error divided by the output's spread in training |
| `chosen` | boolean |  |  | True for the penalty that was kept |

### scoring_run

One row for the screening run: the model version it pinned and everything else it used.

Grain: one row for each run_id. Key: `run_id`. Evidence class: record of the run. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `run_id` | string |  |  | Names the run: a hash of the versions below |
| `estimator` | string |  |  | The estimator that screened |
| `model_version_id` | string |  |  | Its pinned version |
| `baseline_version_id` | string |  |  | The baseline it was compared with |
| `casebook_version` | string |  |  | The casebook |
| `assumptions_version` | string |  |  | Criteria, tariffs, prices and tolerances |
| `feature_schema` | string |  |  | The feature schema of the model |
| `code_version` | string |  |  | The version of the calculation code |
| `seed` | int |  |  | The seed of the casebook |
| `studies` | int |  |  | Studies screened |
| `candidates` | int |  |  | Candidates screened |
| `replays_requested` | int |  |  | Replays the shortlists asked for |

### case_profile_prediction

The surrogate's predicted profile of every study candidate, with its error band. A profile table: never sum it to get a volume, an energy or a cost.

Grain: one row for each study_id, plan_id, interval_index, segment_id. Key: `study_id, plan_id, interval_index, segment_id`. Evidence class: prediction of a screening estimator. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `study_id` | string |  |  | The study |
| `plan_id` | string |  |  | The candidate plan |
| `interval_index` | int |  |  | Interval of the window, 0 first |
| `segment_id` | string |  |  | The directed segment |
| `dp_kpa` | double | kPa | upstream minus downstream on the directed segment | Predicted signed pressure drop on the segment, a differential |
| `temperature_c` | double | degC | at the outlet of the directed segment | Predicted temperature at the segment outlet |
| `dp_band_kpa` | double | kPa | half-width, to both sides of the prediction | Half-width of the error band of the drop |
| `temperature_band_c` | double | degC | half-width, to both sides of the prediction | Half-width of the error band of the temperature |

### replay_profile

Replay profiles of the candidates a shortlist asked to check. From the stand-in unless a file was supplied.

Grain: one row for each study_id, plan_id, interval_index, segment_id. Key: `study_id, plan_id, interval_index, segment_id`. Evidence class: synthetic reference simulation (stand-in generator), unless the source says a file was supplied. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `study_id` | string |  |  | The study |
| `plan_id` | string |  |  | The candidate plan |
| `interval_index` | int |  |  | Interval of the window, 0 first |
| `segment_id` | string |  |  | The directed segment |
| `dp_kpa` | double | kPa | upstream minus downstream on the directed segment | Replayed signed pressure drop on the segment, a differential |
| `temperature_c` | double | degC | at the outlet of the directed segment | Replayed temperature at the segment outlet |
| `source_type` | string |  |  | The source class of the replay |

### case_interval_cost

The ledger of every study candidate priced by interval under the study's tariff.

Grain: one row for each study_id, plan_id, interval_index. Key: `study_id, plan_id, interval_index`. Evidence class: ledger estimate from assumptions, priced. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `study_id` | string |  |  | The study |
| `plan_id` | string |  |  | The candidate plan |
| `interval_index` | int |  |  | Interval of the window, 0 first |
| `interval_hours` | double | h |  | Duration of the interval |
| `flow_m3h` | double | m3/h |  | Flow of the interval, from the ledger |
| `delivered_m3` | double | m3 |  | Volume delivered in the interval, from the ledger |
| `electricity_kwh` | double | kWh |  | Electricity of the interval, from the ledger |
| `cu_per_kwh` | double | CU/kWh |  | Price of electricity in the interval |
| `electricity_cu` | double | CU |  | Electricity times price |
| `dra_litres` | double | L |  | DRA of the interval, from the ledger |
| `dra_cu` | double | CU |  | DRA times its price |

### case_cost

Window totals of every study candidate, priced once from the ledger. One row for each study and plan, whatever screened it.

Grain: one row for each study_id, plan_id. Key: `study_id, plan_id`. Evidence class: ledger estimate from assumptions, priced. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `study_case_id` | string |  |  | study_id and plan_id joined by a bar |
| `study_id` | string |  |  | The study |
| `plan_id` | string |  |  | The candidate plan |
| `tariff_id` | string |  |  | The tariff of the study |
| `cost_source` | string |  |  | Where the quantities come from: ledger estimate from assumptions |
| `electricity_kwh` | double | kWh |  | Electricity over the window |
| `electricity_cu` | double | CU |  | Its modeled cost |
| `dra_litres` | double | L |  | DRA over the window |
| `dra_cu` | double | CU |  | Its modeled cost |
| `total_variable_cost_cu` | double | CU |  | Electricity and DRA added once. Modeled spend, not a booked saving |
| `delivered_m3` | double | m3 |  | Volume delivered over the window |
| `target_m3` | double | m3 |  | The promised volume |
| `delivery_met` | boolean |  |  | Whether the delivery is within the declared tolerance of the target |
| `cu_per_m3` | double | CU/m3 |  | Total divided by delivered volume; empty when the promise is not met |
| `window_hours` | double | h |  | The promised window |
| `hours_to_target` | double | h |  | Time at which the cumulative delivery reaches the target less the tolerance; empty when it never does |
| `throughput_m3h` | double | m3/h |  | Delivered volume divided by the window |

### case_screening

The status of every study candidate, its reason, and its two headrooms with where each is least. The headrooms are in different units and are never combined.

Grain: one row for each study_id, plan_id. Key: `study_id, plan_id`. Evidence class: screen result. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `study_case_id` | string |  |  | study_id and plan_id joined by a bar |
| `study_id` | string |  |  | The study |
| `plan_id` | string |  |  | The candidate plan |
| `case_id` | string |  |  | The case that carries the plan |
| `status` | string |  |  | eligible, flagged or rejected, after the replays. No status authorizes an operation |
| `status_kind` | string |  |  | For a case that is not eligible: whether it fails a check, the evidence is insufficient, or it is too close to tell |
| `screened_status` | string |  |  | What the screen said before any replay was looked at |
| `reason_code` | string |  |  | The deciding reason; empty for an eligible case |
| `reason_text` | string |  |  | The same in words |
| `all_reason_codes` | string |  |  | Every reason, the deciding one first, separated by semicolons |
| `coverage` | string |  |  | Where the study's inputs stand against the training coverage |
| `temperature_headroom_c` | double | degC | distance to the nearer edge of the band: positive inside the band | Least distance of the predicted temperature to the nearer edge of the band, over the whole profile |
| `temperature_edge` | string |  |  | The edge that headroom is to: lower or upper |
| `temperature_segment_id` | string |  |  | The segment outlet where it is least |
| `temperature_interval` | int |  |  | The interval where it is least |
| `temperature_standing` | string |  |  | The prediction with its error band against the band: inside, touching, outside or missing |
| `drop_headroom_kpa` | double | kPa | allowance minus signed drop: positive inside the allowance | Smallest allowance minus predicted signed drop, over the whole profile |
| `drop_segment_id` | string |  |  | The segment where it is smallest |
| `drop_interval` | int |  |  | The interval where it is smallest |
| `drop_standing` | string |  |  | The prediction with its error band against the allowance: inside, touching, outside or missing |
| `delivered_m3` | double | m3 |  | Volume delivered, from the ledger |
| `target_m3` | double | m3 |  | The promised volume |
| `shortfall_m3` | double | m3 | target minus delivered, never negative | What is missing from the target |
| `estimator` | string |  |  | The estimator that screened |
| `model_version_id` | string |  |  | Its version |

### study_ranking

Eligible candidates ranked by total variable cost, with ties, and the check queue of each study.

Grain: one row for each study_id, plan_id. Key: `study_id, plan_id`. Evidence class: screen result. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `study_case_id` | string |  |  | study_id and plan_id joined by a bar |
| `study_id` | string |  |  | The study |
| `plan_id` | string |  |  | The candidate plan |
| `status` | string |  |  | eligible, flagged or rejected |
| `rank` | int |  |  | Rank by cost among the eligible candidates; empty for the others |
| `tie_group` | int |  |  | Number of the tie the candidate is in; empty when its rank is its own |
| `list_order` | int |  |  | Place in the listing of the eligible candidates |
| `shortlist_role` | string |  |  | Lowest cost eligible, tied for lowest cost, higher margin alternative, reference plan, or empty |
| `total_variable_cost_cu` | double | CU |  | Modeled cost from the ledger |
| `cu_per_m3` | double | CU/m3 |  | Cost for each delivered m3; empty when the promise is not met |
| `delta_vs_reference_cu` | double | CU | this plan minus the reference plan | Modeled cost difference; empty when the reference plan is not eligible or the candidate is rejected |
| `margin_gained` | string |  |  | For the higher margin alternative: the headroom it gains on the lowest-cost choice, in its own unit |
| `margin_traded` | string |  |  | For the higher margin alternative: the headroom it gives up, in its own unit |
| `in_shortlist` | boolean |  |  | Among the first eligible candidates of the listing, or the reference plan |
| `check_order` | int |  |  | Place in the queue of cases whose replay was asked for; empty when it was not |
| `check_reason` | string |  |  | Why it was asked for |

### study_summary

The outcome of each study in one row.

Grain: one row for each study_id. Key: `study_id`. Evidence class: screen result. Measured at run time, different on every run.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `study_id` | string |  |  | The study |
| `outcome` | string |  |  | shortlist, or no feasible shortlist |
| `outcome_detail` | string |  |  | Without a shortlist: whether the candidates fail a check or the evidence is insufficient |
| `coverage` | string |  |  | Where the study's inputs stand against the training coverage |
| `coverage_note` | string |  |  | Which inputs are outside, when any is |
| `candidates` | int |  |  | Candidates screened |
| `eligible` | int |  |  | Eligible after the replays |
| `flagged` | int |  |  | Flagged: uncertain, a review is needed |
| `rejected` | int |  |  | Rejected |
| `lowest_cost_plan_id` | string |  |  | The first-listed candidate of rank 1; empty without a shortlist |
| `lowest_cost_cu` | double | CU |  | Its modeled cost |
| `tied_for_lowest` | int |  |  | Other candidates within the tie tolerance of it |
| `tied_plan_ids` | string |  |  | Their plans, separated by semicolons |
| `higher_margin_plan_id` | string |  |  | The higher margin alternative, when there is one |
| `higher_margin_cost_cu` | double | CU |  | Its modeled cost |
| `margin_gained` | string |  |  | The headroom it gains on the lowest-cost choice, in its own unit |
| `margin_traded` | string |  |  | The headroom it gives up, in its own unit |
| `reference_plan_id` | string |  |  | The declared same-season reference plan |
| `reference_status` | string |  |  | Its status in this study |
| `reference_reason` | string |  |  | Why it is not eligible, when it is not |
| `reference_cost_cu` | double | CU |  | Its modeled cost; empty when it is not eligible |
| `lowest_vs_reference_cu` | double | CU | the lowest-cost choice minus the reference plan | Modeled cost difference of the lowest-cost choice; empty when the reference plan is not eligible |
| `delta_suppressed_reason` | string |  |  | Why no difference against the reference plan is shown, when none is |
| `queued_for_check` | int |  |  | Replays asked for |
| `estimator` | string |  |  | The estimator that screened |
| `model_version_id` | string |  |  | Its version |
| `screening_seconds` | double | s |  | Computation: predicting, screening and ranking the candidates of the study |
| `seconds_to_shortlist` | double | s |  | Computation: from reading the study's brief to its shortlist with evidence |
| `timing_label` | string |  |  | What kind of time this is: measured locally, computation only |

### case_evidence

The evidence behind every study candidate: how far up the ladder it has been taken. Evidence is separate from eligibility.

Grain: one row for each study_id, plan_id. Key: `study_id, plan_id`. Evidence class: evidence record. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `study_case_id` | string |  |  | study_id and plan_id joined by a bar |
| `study_id` | string |  |  | The study |
| `plan_id` | string |  |  | The candidate plan |
| `evidence_level` | string |  |  | screened or reference-checked |
| `screened_by` | string |  |  | The estimator and version that screened |
| `replay_status` | string |  |  | not requested, matched, missing or mismatched |
| `replay_source_type` | string |  |  | The source class of the replay |
| `replay_standing` | string |  |  | A matched replay against the criteria, compared directly: inside, touching or outside |
| `replay_agrees` | string |  |  | What the replay says of the screen's status |
| `max_abs_dp_diff_kpa` | double | kPa | absolute value of replay minus prediction | Largest discrepancy of the drop between replay and prediction |
| `max_abs_temperature_diff_c` | double | degC | absolute value of replay minus prediction | Largest discrepancy of the temperature between replay and prediction |
| `replay_share_within_band` | double | share |  | Share of replayed values inside the prediction's error band |
| `replay_drop_headroom_kpa` | double | kPa | allowance minus signed drop: positive inside the allowance | The replay's own smallest allowance minus signed drop |
| `replay_temperature_headroom_c` | double | degC | distance to the nearer edge of the band: positive inside the band | The replay's own least distance to the nearer edge of the temperature band |
| `solver_check` | string |  |  | Always not performed in this lab |
| `engineer_review` | string |  |  | Always not performed in this lab |
| `note` | string |  |  | What is to be said about the replay |

### agreement_metric

How the screen's verdicts stand against reference data, for held-out families and for replays.

Grain: one row for each scope, metric. Key: `scope, metric`. Evidence class: measured against synthetic reference simulation (stand-in generator). Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `scope` | string |  |  | test, challenge or study replays |
| `metric` | string |  |  | What is counted |
| `value` | double |  |  | The count or share |
| `detail` | string |  |  | How to read it |

### price_consumption_effect

A change of cost between two studies split into what the tariff did and what consumption did.

Grain: one row for each comparison_id. Key: `comparison_id`. Evidence class: arithmetic on ledger costs. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `comparison_id` | string |  |  | Identifier of the comparison |
| `basis` | string |  |  | same plan, or lowest cost eligible in each study |
| `plan_id` | string |  |  | The plan, for a same-plan comparison |
| `base_study_id` | string |  |  | First conditions at the first tariff |
| `price_study_id` | string |  |  | First conditions at the second tariff |
| `consumption_study_id` | string |  |  | Second conditions at the first tariff |
| `both_study_id` | string |  |  | Second conditions at the second tariff |
| `shown` | boolean |  |  | False when a plan is not eligible in one of the studies: no difference is shown then |
| `suppressed_reason` | string |  |  | Why it is not shown |
| `base_cu` | double | CU |  | Cost at the first conditions and tariff |
| `price_effect_cu` | double | CU | second tariff minus first tariff | Change from the tariff alone |
| `consumption_effect_cu` | double | CU | second conditions minus first conditions | Change from conditions alone, at the first tariff |
| `interaction_cu` | double | CU |  | What belongs to neither alone |
| `total_change_cu` | double | CU | the later study minus the base study | The whole change; the three parts add up to it |

### cost_plan_month

Modeled variable cost by fictional planning period, for the cost plan. Not a forecast and not a budget.

Grain: one row for each month_id, plan_basis, cost_line. Key: `month_id, plan_basis, cost_line`. Evidence class: arithmetic on ledger costs. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `month_id` | string |  |  | Planning period |
| `season_id` | string |  |  | Season assumed for the period |
| `study_id` | string |  |  | The study whose daily cost is carried into the period |
| `plan_basis` | string |  |  | lowest cost eligible, higher margin alternative or reference plan |
| `plan_id` | string |  |  | The plan that the basis picks in that study; empty when there is none |
| `cost_line` | string |  |  | Electricity or DRA |
| `quantity` | double | kWh or L |  | Consumption in the period |
| `quantity_unit` | string |  |  | kWh or L |
| `modeled_cost_cu` | double | CU |  | Modeled variable cost in the period; empty when the basis has no eligible plan |
| `delivered_m3` | double | m3 |  | Volume delivered in the period |
| `study_days` | int | d |  | Study days in the period |

### quality_check

Checks the run makes on its own outputs. A failed check is written down, not hidden.

Grain: one row for each check_id. Key: `check_id`. Evidence class: record of the run. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `check_id` | string |  |  | Identifier of the check |
| `area` | string |  |  | splits, units, accounting, ranking, evidence or contracts |
| `passed` | boolean |  |  | Whether it passed |
| `observed` | string |  |  | What was found |
| `expected` | string |  |  | What was required |

### run_timing

Wall time of each step of the run that wrote the tables. Computation only.

Grain: one row for each step. Key: `step`. Evidence class: timing of computation. Measured at run time, different on every run.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `step` | string |  |  | The step |
| `stage` | string |  |  | setup, screening, evidence assembly, shortlist triage or checks of the run |
| `seconds` | double | s |  | Wall time |
| `rows` | int |  |  | Rows the step handled |
| `environment` | string |  |  | Where the run happened: local or fabric |
| `timing_label` | string |  |  | What kind of time this is: measured locally, computation only |

### timing_stage

What was timed and what was not: setup, screening for each case, time to a decision-ready shortlist, and signoff. Human stages are not measured and nothing is added up into an end-to-end time.

Grain: one row for each stage_order. Key: `stage_order`. Evidence class: timing of computation. Measured at run time, different on every run.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `stage_order` | int |  |  | Order of the stage |
| `stage` | string |  |  | The stage |
| `start_event` | string |  |  | What starts the clock |
| `stop_event` | string |  |  | What stops it |
| `seconds` | double | s |  | Wall time; empty when not measured |
| `batch_size` | int |  |  | How many units the time covers; empty when it does not apply |
| `batch_unit` | string |  |  | candidate case or study |
| `seconds_per_unit` | double | s |  | The time divided by the batch size |
| `basis` | string |  |  | What clock, on what machine |
| `human_work_observed` | string |  |  | Always no: nobody's work was observed |
| `status` | string |  |  | measured locally: computation only, or not measured |
| `note` | string |  |  | What the time does and does not say |

### thermal_family

Optional illustration: the invented conditions behind each family of invented offline observations. These families take no part in training, evaluation, ranking or evidence.

Grain: one row for each observation_family_id. Key: `observation_family_id`. Evidence class: invented offline observation, not field data. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `observation_family_id` | string |  |  | Identifier of the invented observation family |
| `role` | string |  |  | calibration (the adjustment is fitted on it) or replay (the adjustment is tried on it) |
| `season_id` | string |  |  | Season of the invented conditions |
| `target_volume_m3` | double | m3 |  | Volume of the invented window |
| `ground_temp_c` | double | degC |  | Invented ground temperature |
| `inlet_temp_c` | double | degC |  | Invented inlet temperature |
| `viscosity_cst_15c` | double | cSt |  | Invented viscosity at 15 degC |
| `density_kg_m3` | double | kg/m3 |  | Invented density |
| `plan_id` | string |  |  | The plan the temperatures are modeled for |
| `label` | string |  |  | Says that these are invented offline observations and not field data |

### thermal_observation

Optional illustration: invented, noisy offline observations of segment outlet temperature, beside the modeled temperature before and after the adjustment. Not field data.

Grain: one row for each observation_family_id, interval_index, segment_id. Key: `observation_family_id, interval_index, segment_id`. Evidence class: invented offline observation, not field data. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `observation_family_id` | string |  |  | The invented observation family |
| `role` | string |  |  | calibration or replay |
| `interval_index` | int |  |  | Interval of the window, 0 first |
| `segment_id` | string |  |  | The directed segment |
| `observed_temperature_c` | double | degC | at the outlet of the directed segment | The invented observation at the segment outlet |
| `modeled_before_c` | double | degC | at the outlet of the directed segment | The stand-in's temperature before the adjustment |
| `modeled_after_c` | double | degC | at the outlet of the directed segment | The stand-in's temperature with the adjustment |
| `label` | string |  |  | Says that the observation is invented and offline, not field data |

### thermal_adjustment

Optional illustration: the one thermal parameter fitted on the calibration-only families.

Grain: one row for each parameter. Key: `parameter`. Evidence class: illustration on invented offline observation, not field data. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `parameter` | string |  |  | The parameter that is adjusted |
| `search_low` | double |  |  | Lower end of the search |
| `search_high` | double |  |  | Upper end of the search |
| `steps` | int |  |  | Values tried |
| `fitted_value` | double |  |  | The value with the lowest error on the calibration families |
| `calibration_families` | int |  |  | Invented observation families it was fitted on |
| `calibration_rows` | int |  |  | Their observations |
| `rmse_before_c` | double | degC |  | Error on those families before the adjustment |
| `rmse_after_c` | double | degC |  | Error on those families with it |
| `label` | string |  |  | Says that the observations are invented and offline, not field data |
| `note` | string |  |  | That nothing was calibrated, monitored or deployed |

### thermal_comparison

Optional illustration: modeled temperature against invented offline observations, before and after the adjustment, for each observation family.

Grain: one row for each observation_family_id. Key: `observation_family_id`. Evidence class: illustration on invented offline observation, not field data. Reproducible from the seed.

| Column | Type | Unit | Orientation | Meaning |
|---|---|---|---|---|
| `observation_family_id` | string |  |  | The invented observation family |
| `role` | string |  |  | calibration or replay |
| `season_id` | string |  |  | Season of the invented conditions |
| `observations` | int |  |  | Observations of the family |
| `bias_before_c` | double | degC | modeled minus invented observation | Mean of modeled minus observed, before the adjustment |
| `rmse_before_c` | double | degC |  | Root mean squared difference, before |
| `bias_after_c` | double | degC | modeled minus invented observation | Mean of modeled minus observed, with the adjustment |
| `rmse_after_c` | double | degC |  | Root mean squared difference, with it |
| `label` | string |  |  | Says that the observations are invented and offline, not field data |
