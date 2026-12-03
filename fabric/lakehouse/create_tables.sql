-- Lakehouse tables of the Liquid Pipeline Scenario Lab, from the data contracts (scenario_lab/contracts.py).
-- The notebooks create these tables themselves when they write them. This file is for a manual installation
-- that wants the empty tables first, and for reading. Every value that lands in them is synthetic.

CREATE TABLE IF NOT EXISTS ref_line (
  line_id STRING COMMENT 'Identifier of the fictional line',
  line_name STRING COMMENT 'Its name, which says that it is fictional',
  interval_minutes BIGINT COMMENT 'Length of one study interval: one steady-state slice Unit: min.',
  window_hours DOUBLE COMMENT 'Length of the delivery window that a study covers Unit: h.',
  n_intervals BIGINT COMMENT 'Intervals in the window',
  pressure_drop_unit STRING COMMENT 'Unit of every pressure drop: kPa, a differential. No table holds an absolute or gauge pressure',
  pressure_drop_orientation STRING COMMENT 'How every pressure drop is signed: upstream minus downstream on a directed segment',
  temperature_unit STRING COMMENT 'Unit of every temperature',
  volume_unit STRING COMMENT 'Unit of every volume',
  energy_unit STRING COMMENT 'Unit of every energy',
  dra_unit STRING COMMENT 'Unit of every DRA quantity',
  currency_unit STRING COMMENT 'The fictional currency unit',
  notice STRING COMMENT 'What this casebook is, and is not',
  casebook_version STRING COMMENT 'Names the casebook: its assumptions and the code that generates it'
) USING DELTA COMMENT 'The one fictional study line, and the units every other table uses. Grain: one row for each line_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_station (
  station_id STRING COMMENT 'Ordinal identifier of the location',
  line_id STRING COMMENT 'The line it is on',
  station_ordinal BIGINT COMMENT 'Position along the line, 1 first',
  station_name STRING COMMENT 'Ordinal name, such as Station 1',
  station_type STRING COMMENT 'pump_station or delivery_point',
  units_installed BIGINT COMMENT 'Pump units installed (0 at the delivery point)'
) USING DELTA COMMENT 'The locations of the line in order: pump stations by ordinal, then one delivery point. Grain: one row for each station_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_pump_unit (
  pump_unit_id STRING COMMENT 'Ordinal identifier of the unit',
  station_id STRING COMMENT 'The pump station it is in',
  unit_ordinal BIGINT COMMENT 'Position in the station, 1 first',
  unit_name STRING COMMENT 'Ordinal name, such as Station 1 unit 2'
) USING DELTA COMMENT 'The pump units of each pump station, by ordinal. Liquid pumps; nothing here is a compressor. Grain: one row for each pump_unit_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_segment (
  segment_id STRING COMMENT 'Ordinal identifier of the directed segment',
  line_id STRING COMMENT 'The line it is on',
  segment_ordinal BIGINT COMMENT 'Position along the line, 1 first',
  segment_name STRING COMMENT 'Ordinal name, such as Segment 1: Station 1 to Station 2',
  from_station_id STRING COMMENT 'The upstream location: where the segment starts',
  to_station_id STRING COMMENT 'The downstream location: where the segment ends, and where its outlet temperature is taken',
  direction STRING COMMENT 'The direction in words, upstream location first',
  resistance_class STRING COMMENT 'Abstract class of hydraulic resistance. Not a length, a diameter or a roughness'
) USING DELTA COMMENT 'The directed segments of the line: from one location to the next, with an abstract resistance class instead of dimensions. Grain: one row for each segment_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_study_criterion (
  criterion_id STRING COMMENT 'Identifier of the criterion',
  segment_id STRING COMMENT 'The directed segment it applies to',
  quantity STRING COMMENT 'temperature_c or dp_kpa',
  edge STRING COMMENT 'lower or upper for the temperature band; allowance for the segment drop',
  value DOUBLE COMMENT 'The edge, in the unit of its quantity Unit: see unit.',
  unit STRING COMMENT 'degC, or kPa of differential',
  orientation STRING COMMENT 'How the quantity is taken: at the segment outlet, or upstream minus downstream',
  note STRING COMMENT 'That the criterion is illustrative and was set independently of any model'
) USING DELTA COMMENT 'The illustrative study criteria a profile is screened against: a temperature band with two edges and a drop allowance for each segment. They are not operating limits. Grain: one row for each criterion_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_study_function (
  function_id STRING COMMENT 'Identifier of the job',
  job STRING COMMENT 'The job',
  place STRING COMMENT 'Its place here: the lab, an optional illustration, a distinct planning job, or outside',
  in_this_lab STRING COMMENT 'What the lab does about it, and what it does not'
) USING DELTA COMMENT 'The four jobs a hydraulics team does, and where this lab stands on each. Grain: one row for each function_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_season (
  season_id STRING COMMENT 'summer or winter',
  season_label STRING COMMENT 'Display name',
  ground_temp_low_c DOUBLE COMMENT 'Lowest ground temperature drawn for the season Unit: degC.',
  ground_temp_high_c DOUBLE COMMENT 'Highest ground temperature drawn for the season Unit: degC.',
  inlet_temp_low_c DOUBLE COMMENT 'Lowest liquid temperature entering the line Unit: degC.',
  inlet_temp_high_c DOUBLE COMMENT 'Highest liquid temperature entering the line Unit: degC.'
) USING DELTA COMMENT 'The two seasons of the casebook and the ranges their scenario families are drawn from. Grain: one row for each season_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_tariff (
  tariff_id STRING COMMENT 'Identifier of the tariff',
  tariff_label STRING COMMENT 'Display name, which says that it is synthetic',
  season_id STRING COMMENT 'The season it is declared for; empty for the flat tariff',
  mean_cu_per_kwh DOUBLE COMMENT 'Mean price over the window Unit: CU/kWh.',
  min_cu_per_kwh DOUBLE COMMENT 'Lowest interval price Unit: CU/kWh.',
  max_cu_per_kwh DOUBLE COMMENT 'Highest interval price Unit: CU/kWh.'
) USING DELTA COMMENT 'The synthetic electricity tariffs. Grain: one row for each tariff_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_tariff_interval (
  tariff_id STRING COMMENT 'The tariff',
  interval_index BIGINT COMMENT 'Interval of the window, 0 first',
  interval_label STRING COMMENT 'Start of the interval as hh:mm into the window',
  cu_per_kwh DOUBLE COMMENT 'Price of electricity in the interval Unit: CU/kWh.'
) USING DELTA COMMENT 'The price of electricity in each interval of each tariff. Grain: one row for each tariff_id, interval_index. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_interval (
  interval_index BIGINT COMMENT 'Interval of the window, 0 first',
  interval_label STRING COMMENT 'Start of the interval as hh:mm into the window',
  interval_hours DOUBLE COMMENT 'Length of the interval Unit: h.'
) USING DELTA COMMENT 'The intervals of the delivery window. Grain: one row for each interval_index. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_price (
  price_id STRING COMMENT 'Identifier of the price',
  item STRING COMMENT 'What is priced',
  value DOUBLE COMMENT 'The price Unit: CU/L.',
  unit STRING COMMENT 'Its unit'
) USING DELTA COMMENT 'Prices that do not vary by interval. Grain: one row for each price_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_pump_mix (
  pump_mix_id STRING COMMENT 'Identifier of the class',
  pump_mix_label STRING COMMENT 'Display name',
  units_running_total BIGINT COMMENT 'Units running along the whole line',
  rated_flow_m3h DOUBLE COMMENT 'The largest flow the class is taken to deliver Unit: m3/h.'
) USING DELTA COMMENT 'Pump-mix classes: abstract study labels for how many units run. Not a setting for any station. Grain: one row for each pump_mix_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_pump_mix_station (
  pump_mix_id STRING COMMENT 'The class',
  station_id STRING COMMENT 'The pump station',
  units_running BIGINT COMMENT 'Units running there under the class'
) USING DELTA COMMENT 'Units running at each pump station under each pump-mix class. Grain: one row for each pump_mix_id, station_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_dra_class (
  dra_id STRING COMMENT 'Identifier of the class',
  dra_label STRING COMMENT 'Display name',
  dra_ppm DOUBLE COMMENT 'Concentration by volume at each injection point Unit: ppm.'
) USING DELTA COMMENT 'Drag-reducing agent (DRA) classes: abstract study labels for a concentration. Grain: one row for each dra_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_delivery_profile (
  profile_id STRING COMMENT 'Identifier of the class',
  profile_label STRING COMMENT 'Display name',
  largest_share DOUBLE COMMENT 'Largest share of the volume in one interval',
  smallest_share DOUBLE COMMENT 'Smallest share of the volume in one interval'
) USING DELTA COMMENT 'Delivery-profile classes: how the same total volume is spread over the window. Grain: one row for each profile_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_delivery_profile_interval (
  profile_id STRING COMMENT 'The class',
  interval_index BIGINT COMMENT 'Interval of the window, 0 first',
  volume_share DOUBLE COMMENT 'Share of the target volume delivered in the interval; shares add up to 1'
) USING DELTA COMMENT 'Share of the target volume in each interval of each delivery profile. Grain: one row for each profile_id, interval_index. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS ref_month (
  month_id STRING COMMENT 'Identifier of the period, P01 to P12',
  month_number BIGINT COMMENT '1 to 12',
  month_label STRING COMMENT 'Display name, such as Period 01',
  season_id STRING COMMENT 'The season assumed for the period',
  study_days BIGINT COMMENT 'Study days in the period Unit: d.'
) USING DELTA COMMENT 'Twelve fictional planning periods of thirty study days, for the cost plan. Not calendar months. Grain: one row for each month_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS plan_candidate (
  plan_id STRING COMMENT 'Identifier of the plan',
  pump_mix_id STRING COMMENT 'Its pump-mix class',
  dra_id STRING COMMENT 'Its DRA class',
  profile_id STRING COMMENT 'Its delivery-profile class',
  plan_role STRING COMMENT 'reference, energy_intensive or dra_intensive for the three named plans; otherwise empty',
  plan_label STRING COMMENT 'Display name',
  units_running_total BIGINT COMMENT 'Units running along the line',
  dra_ppm DOUBLE COMMENT 'DRA concentration Unit: ppm.',
  rated_flow_m3h DOUBLE COMMENT 'The largest flow its pump-mix class is taken to deliver Unit: m3/h.'
) USING DELTA COMMENT 'Every candidate plan: one pump-mix class, one DRA class, one delivery profile. Grain: one row for each plan_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS scenario_family (
  family_id STRING COMMENT 'Identifier of the family',
  season_id STRING COMMENT 'Its season',
  load_band STRING COMMENT 'low, medium or high; marked below- or above- when outside all three',
  target_volume_m3 DOUBLE COMMENT 'Volume to deliver in the window Unit: m3.',
  ground_temp_c DOUBLE COMMENT 'Ground temperature Unit: degC.',
  inlet_temp_c DOUBLE COMMENT 'Liquid temperature entering the line Unit: degC.',
  viscosity_cst_15c DOUBLE COMMENT 'Kinematic viscosity of the liquid at 15 degC Unit: cSt.',
  density_kg_m3 DOUBLE COMMENT 'Density of the liquid Unit: kg/m3.',
  split STRING COMMENT 'train, tune, calibrate, test, challenge or study',
  purpose STRING COMMENT 'pool (drawn from the seed) or study (written out in the configuration)',
  replicates BIGINT COMMENT 'How many times each of its cases is generated with fresh noise',
  outage_station_id STRING COMMENT 'Station with a planned pump outage as a scenario input; empty when there is none',
  outage_units BIGINT COMMENT 'Units out at that station',
  casebook_version STRING COMMENT 'The casebook it belongs to'
) USING DELTA COMMENT 'One independent scenario: liquid, ground and load conditions. A family stays whole in one split. Grain: one row for each family_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS scenario_case (
  case_id STRING COMMENT 'Identifier of the case',
  family_id STRING COMMENT 'Its family',
  replicate BIGINT COMMENT 'Replicate number, 0 first',
  plan_id STRING COMMENT 'Its plan',
  split STRING COMMENT 'The split of its family',
  plan_available BOOLEAN COMMENT 'False when the plan needs a pump unit that the planned outage takes away'
) USING DELTA COMMENT 'One family, one replicate, one plan: the unit that has a profile. Grain: one row for each case_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS split_manifest (
  split STRING COMMENT 'train, tune, calibrate, test, challenge or study',
  season_id STRING COMMENT 'Season of the cell',
  load_band STRING COMMENT 'Load band of the cell',
  families BIGINT COMMENT 'Independent scenario families in the cell',
  cases BIGINT COMMENT 'Cases of those families: every replicate and plan',
  slices BIGINT COMMENT 'Steady-state slices: cases times intervals',
  profile_rows BIGINT COMMENT 'Rows of one quantity: slices times directed segments. The support of an error measure, not a count of cases'
) USING DELTA COMMENT 'How the families are divided, by season and load. Splitting happens before any preprocessing. Families are independent; cases, slices and profile rows are not. Grain: one row for each split, season_id, load_band. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS study (
  study_id STRING COMMENT 'Identifier of the study',
  study_title STRING COMMENT 'What the study asks',
  purpose STRING COMMENT 'story or edge case',
  story_step STRING COMMENT 'Where it appears in the ten-minute story; empty when it does not',
  family_id STRING COMMENT 'The scenario family',
  tariff_id STRING COMMENT 'The tariff',
  reference_plan_id STRING COMMENT 'The declared reference plan',
  season_id STRING COMMENT 'Season of the family',
  load_band STRING COMMENT 'Load band of the family',
  target_volume_m3 DOUBLE COMMENT 'The delivery promise that is held fixed Unit: m3.'
) USING DELTA COMMENT 'One comparison: a scenario family, a tariff and the declared same-season reference plan. Grain: one row for each study_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS study_case (
  study_case_id STRING COMMENT 'study_id and plan_id joined by a bar',
  study_id STRING COMMENT 'The study',
  plan_id STRING COMMENT 'The candidate plan',
  case_id STRING COMMENT 'The case of the study''s family that carries this plan',
  case_key STRING COMMENT 'Names the assumptions of the case. A replay has to carry the same key to be compared'
) USING DELTA COMMENT 'The candidates of each study: every plan, with the case that carries its ledger and its profile. Grain: one row for each study_id, plan_id. Evidence class: invented assumption.';

CREATE TABLE IF NOT EXISTS case_profile_reference (
  case_id STRING COMMENT 'The case',
  interval_index BIGINT COMMENT 'Interval of the window, 0 first: one steady-state slice',
  segment_id STRING COMMENT 'The directed segment',
  dp_kpa DOUBLE COMMENT 'Signed pressure drop on the segment, a differential Unit: kPa. Orientation: upstream minus downstream on the directed segment.',
  temperature_c DOUBLE COMMENT 'Temperature of the liquid at the segment outlet Unit: degC. Orientation: at the outlet of the directed segment.',
  source_type STRING COMMENT 'Where the values come from: synthetic_stand_in'
) USING DELTA COMMENT 'Reference profiles of the pool cases from the seeded stand-in generator: segment drop and outlet temperature. Not solver output, and not an observation. Grain: one row for each case_id, interval_index, segment_id. Evidence class: synthetic reference simulation (stand-in generator).';

CREATE TABLE IF NOT EXISTS case_interval_ledger (
  case_id STRING COMMENT 'The case',
  interval_index BIGINT COMMENT 'Interval of the window, 0 first',
  interval_hours DOUBLE COMMENT 'Duration of the interval Unit: h.',
  requested_m3 DOUBLE COMMENT 'Volume the delivery profile asks for in the interval Unit: m3.',
  delivered_m3 DOUBLE COMMENT 'Volume delivered: the request, capped at the rated flow of the pump-mix class Unit: m3.',
  flow_m3h DOUBLE COMMENT 'Flow of the interval Unit: m3/h.',
  electricity_kwh DOUBLE COMMENT 'Electricity of the pump stations in the interval, by the ledger''s assumptions Unit: kWh.',
  dra_litres DOUBLE COMMENT 'DRA injected in the interval Unit: L.',
  assumed_lift_kpa DOUBLE COMMENT 'The lift the ledger assumed, summed over the pump stations. An accounting assumption, not a predicted drop Unit: kPa.',
  source STRING COMMENT 'Where the values come from: ledger estimate from assumptions'
) USING DELTA COMMENT 'The interval ledger of every case: delivery, electricity and DRA estimated from assumptions and plan choices before anything is simulated. One row for each case and interval; never sum a profile table instead. Grain: one row for each case_id, interval_index. Evidence class: ledger estimate from assumptions.';

CREATE TABLE IF NOT EXISTS adapter_status (
  adapter STRING COMMENT 'reference_export or model_predictions',
  contract STRING COMMENT 'The name and version of the file layout',
  what_it_would_hold STRING COMMENT 'What a file in this contract holds',
  status STRING COMMENT 'unavailable, loaded or rejected',
  supplied_path STRING COMMENT 'The configured path, empty when none',
  rows_read BIGINT COMMENT 'Rows accepted',
  rows_rejected BIGINT COMMENT 'Rows refused',
  detail STRING COMMENT 'Why, in words'
) USING DELTA COMMENT 'The two read-only file contracts and whether an authorized file was supplied to each. Grain: one row for each adapter. Evidence class: status of a file contract.';

CREATE TABLE IF NOT EXISTS import_unknown (
  unknown_id STRING COMMENT 'The import and the unknown, as one name',
  adapter STRING COMMENT 'The possible import',
  unknown STRING COMMENT 'permission, licensing, execution, interface or data_handling',
  question STRING COMMENT 'What has to be established, and by somebody who can answer it',
  status STRING COMMENT 'Always unknown in this lab',
  note STRING COMMENT 'That the lab does not establish it'
) USING DELTA COMMENT 'What is not known about each possible import, one thing in each row. A file contract grants none of these, and nothing in the lab can change a status here. Grain: one row for each unknown_id. Evidence class: status of a file contract.';

CREATE TABLE IF NOT EXISTS model_version (
  model_version_id STRING COMMENT 'Names the fitted estimator: a hash of everything in this row',
  estimator STRING COMMENT 'surrogate or baseline',
  description STRING COMMENT 'What kind of model it is',
  casebook_version STRING COMMENT 'The casebook it was fitted on',
  feature_schema STRING COMMENT 'The feature columns, the outputs and the constants of the transforms',
  split_hash STRING COMMENT 'Which family is in which split',
  seed BIGINT COMMENT 'The seed of the casebook',
  code_version STRING COMMENT 'The version of the calculation code',
  config_hash STRING COMMENT 'The whole configuration',
  penalty DOUBLE COMMENT 'The ridge penalty chosen on the tuning families; empty for the baseline',
  training_families BIGINT COMMENT 'Independent families it was fitted on',
  training_cases BIGINT COMMENT 'Cases of those families',
  training_slices BIGINT COMMENT 'Steady-state slices of those cases: the rows of the fit',
  outputs BIGINT COMMENT 'Outputs predicted: directed segments times quantities',
  artifact_path STRING COMMENT 'The file that holds the fitted parameters'
) USING DELTA COMMENT 'One row for each fitted estimator, with everything that decides it. Grain: one row for each model_version_id. Evidence class: record of the run.';

CREATE TABLE IF NOT EXISTS model_metric (
  model_version_id STRING COMMENT 'The fitted estimator',
  estimator STRING COMMENT 'surrogate or baseline',
  split STRING COMMENT 'test or challenge',
  slice_type STRING COMMENT 'overall, season, load_band or season_and_load',
  slice STRING COMMENT 'The slice',
  quantity STRING COMMENT 'dp_kpa or temperature_c',
  unit STRING COMMENT 'kPa of differential, or degC',
  families BIGINT COMMENT 'Independent held-out families behind the row',
  cases BIGINT COMMENT 'Held-out cases of those families. Not independent of one another',
  profile_rows BIGINT COMMENT 'Matched rows: cases times intervals times segments. The support of the measures, not a count of cases',
  mae DOUBLE COMMENT 'Mean absolute error: the typical error Unit: see unit.',
  rmse DOUBLE COMMENT 'Root mean squared error Unit: see unit.',
  p95_abs_error DOUBLE COMMENT '95th percentile of the absolute error Unit: see unit.',
  max_abs_error DOUBLE COMMENT 'Largest absolute error Unit: see unit.',
  bias DOUBLE COMMENT 'Mean signed error Unit: see unit. Orientation: prediction minus reference.',
  r2 DOUBLE COMMENT 'Coefficient of determination; empty where the reference does not vary',
  band_coverage_observed DOUBLE COMMENT 'Share of held-out values inside the error band Unit: share.',
  band_coverage_nominal DOUBLE COMMENT 'The share the band was calibrated for Unit: share.',
  weighting STRING COMMENT 'How rows are weighted in every measure of the row'
) USING DELTA COMMENT 'Held-out error of each estimator against matched synthetic reference simulation: overall and by season and load, for each quantity. Never against an observation. Grain: one row for each model_version_id, split, slice_type, slice, quantity. Evidence class: measured against synthetic reference simulation (stand-in generator).';

CREATE TABLE IF NOT EXISTS band_calibration (
  model_version_id STRING COMMENT 'The fitted estimator',
  estimator STRING COMMENT 'surrogate or baseline',
  season_id STRING COMMENT 'Season the band is for',
  segment_id STRING COMMENT 'The directed segment',
  quantity STRING COMMENT 'dp_kpa or temperature_c',
  unit STRING COMMENT 'kPa of differential, or degC',
  band_quantile DOUBLE COMMENT 'The quantile of absolute residuals that is the half-width Unit: share.',
  halfwidth DOUBLE COMMENT 'Half-width of the band Unit: see unit. Orientation: half-width, to both sides of the prediction.',
  calibration_slices BIGINT COMMENT 'Slices of the calibration families behind it'
) USING DELTA COMMENT 'Half-width of the empirical error band, from validation residuals of the calibration families. Grain: one row for each model_version_id, season_id, segment_id, quantity. Evidence class: record of the run.';

CREATE TABLE IF NOT EXISTS coverage_envelope (
  kind STRING COMMENT 'range (an input) or cell (a season and load)',
  name STRING COMMENT 'The input, or a season and a load band joined by a slash',
  low DOUBLE COMMENT 'Lowest training value of the input',
  high DOUBLE COMMENT 'Highest training value of the input',
  unit STRING COMMENT 'Unit of the input',
  training_families BIGINT COMMENT 'Families behind the entry'
) USING DELTA COMMENT 'What the training families cover: the range of each input, and the families in each season and load. Grain: one row for each kind, name. Evidence class: record of the run.';

CREATE TABLE IF NOT EXISTS penalty_search (
  model_version_id STRING COMMENT 'The surrogate''s version',
  penalty DOUBLE COMMENT 'Penalty tried',
  tune_score DOUBLE COMMENT 'Mean over outputs of the mean absolute error divided by the output''s spread in training',
  chosen BOOLEAN COMMENT 'True for the penalty that was kept'
) USING DELTA COMMENT 'Every ridge penalty tried and its error on the tuning families. Grain: one row for each model_version_id, penalty. Evidence class: record of the run.';

CREATE TABLE IF NOT EXISTS scoring_run (
  run_id STRING COMMENT 'Names the run: a hash of the versions below',
  estimator STRING COMMENT 'The estimator that screened',
  model_version_id STRING COMMENT 'Its pinned version',
  baseline_version_id STRING COMMENT 'The baseline it was compared with',
  casebook_version STRING COMMENT 'The casebook',
  assumptions_version STRING COMMENT 'Criteria, tariffs, prices and tolerances',
  feature_schema STRING COMMENT 'The feature schema of the model',
  code_version STRING COMMENT 'The version of the calculation code',
  seed BIGINT COMMENT 'The seed of the casebook',
  studies BIGINT COMMENT 'Studies screened',
  candidates BIGINT COMMENT 'Candidates screened',
  replays_requested BIGINT COMMENT 'Replays the shortlists asked for'
) USING DELTA COMMENT 'One row for the screening run: the model version it pinned and everything else it used. Grain: one row for each run_id. Evidence class: record of the run.';

CREATE TABLE IF NOT EXISTS case_profile_prediction (
  study_id STRING COMMENT 'The study',
  plan_id STRING COMMENT 'The candidate plan',
  interval_index BIGINT COMMENT 'Interval of the window, 0 first',
  segment_id STRING COMMENT 'The directed segment',
  dp_kpa DOUBLE COMMENT 'Predicted signed pressure drop on the segment, a differential Unit: kPa. Orientation: upstream minus downstream on the directed segment.',
  temperature_c DOUBLE COMMENT 'Predicted temperature at the segment outlet Unit: degC. Orientation: at the outlet of the directed segment.',
  dp_band_kpa DOUBLE COMMENT 'Half-width of the error band of the drop Unit: kPa. Orientation: half-width, to both sides of the prediction.',
  temperature_band_c DOUBLE COMMENT 'Half-width of the error band of the temperature Unit: degC. Orientation: half-width, to both sides of the prediction.'
) USING DELTA COMMENT 'The surrogate''s predicted profile of every study candidate, with its error band. A profile table: never sum it to get a volume, an energy or a cost. Grain: one row for each study_id, plan_id, interval_index, segment_id. Evidence class: prediction of a screening estimator.';

CREATE TABLE IF NOT EXISTS replay_profile (
  study_id STRING COMMENT 'The study',
  plan_id STRING COMMENT 'The candidate plan',
  interval_index BIGINT COMMENT 'Interval of the window, 0 first',
  segment_id STRING COMMENT 'The directed segment',
  dp_kpa DOUBLE COMMENT 'Replayed signed pressure drop on the segment, a differential Unit: kPa. Orientation: upstream minus downstream on the directed segment.',
  temperature_c DOUBLE COMMENT 'Replayed temperature at the segment outlet Unit: degC. Orientation: at the outlet of the directed segment.',
  source_type STRING COMMENT 'The source class of the replay'
) USING DELTA COMMENT 'Replay profiles of the candidates a shortlist asked to check. From the stand-in unless a file was supplied. Grain: one row for each study_id, plan_id, interval_index, segment_id. Evidence class: synthetic reference simulation (stand-in generator), unless the source says a file was supplied.';

CREATE TABLE IF NOT EXISTS case_interval_cost (
  study_id STRING COMMENT 'The study',
  plan_id STRING COMMENT 'The candidate plan',
  interval_index BIGINT COMMENT 'Interval of the window, 0 first',
  interval_hours DOUBLE COMMENT 'Duration of the interval Unit: h.',
  flow_m3h DOUBLE COMMENT 'Flow of the interval, from the ledger Unit: m3/h.',
  delivered_m3 DOUBLE COMMENT 'Volume delivered in the interval, from the ledger Unit: m3.',
  electricity_kwh DOUBLE COMMENT 'Electricity of the interval, from the ledger Unit: kWh.',
  cu_per_kwh DOUBLE COMMENT 'Price of electricity in the interval Unit: CU/kWh.',
  electricity_cu DOUBLE COMMENT 'Electricity times price Unit: CU.',
  dra_litres DOUBLE COMMENT 'DRA of the interval, from the ledger Unit: L.',
  dra_cu DOUBLE COMMENT 'DRA times its price Unit: CU.'
) USING DELTA COMMENT 'The ledger of every study candidate priced by interval under the study''s tariff. Grain: one row for each study_id, plan_id, interval_index. Evidence class: ledger estimate from assumptions, priced.';

CREATE TABLE IF NOT EXISTS case_cost (
  study_case_id STRING COMMENT 'study_id and plan_id joined by a bar',
  study_id STRING COMMENT 'The study',
  plan_id STRING COMMENT 'The candidate plan',
  tariff_id STRING COMMENT 'The tariff of the study',
  cost_source STRING COMMENT 'Where the quantities come from: ledger estimate from assumptions',
  electricity_kwh DOUBLE COMMENT 'Electricity over the window Unit: kWh.',
  electricity_cu DOUBLE COMMENT 'Its modeled cost Unit: CU.',
  dra_litres DOUBLE COMMENT 'DRA over the window Unit: L.',
  dra_cu DOUBLE COMMENT 'Its modeled cost Unit: CU.',
  total_variable_cost_cu DOUBLE COMMENT 'Electricity and DRA added once. Modeled spend, not a booked saving Unit: CU.',
  delivered_m3 DOUBLE COMMENT 'Volume delivered over the window Unit: m3.',
  target_m3 DOUBLE COMMENT 'The promised volume Unit: m3.',
  delivery_met BOOLEAN COMMENT 'Whether the delivery is within the declared tolerance of the target',
  cu_per_m3 DOUBLE COMMENT 'Total divided by delivered volume; empty when the promise is not met Unit: CU/m3.',
  window_hours DOUBLE COMMENT 'The promised window Unit: h.',
  hours_to_target DOUBLE COMMENT 'Time at which the cumulative delivery reaches the target less the tolerance; empty when it never does Unit: h.',
  throughput_m3h DOUBLE COMMENT 'Delivered volume divided by the window Unit: m3/h.'
) USING DELTA COMMENT 'Window totals of every study candidate, priced once from the ledger. One row for each study and plan, whatever screened it. Grain: one row for each study_id, plan_id. Evidence class: ledger estimate from assumptions, priced.';

CREATE TABLE IF NOT EXISTS case_screening (
  study_case_id STRING COMMENT 'study_id and plan_id joined by a bar',
  study_id STRING COMMENT 'The study',
  plan_id STRING COMMENT 'The candidate plan',
  case_id STRING COMMENT 'The case that carries the plan',
  status STRING COMMENT 'eligible, flagged or rejected, after the replays. No status authorizes an operation',
  status_kind STRING COMMENT 'For a case that is not eligible: whether it fails a check, the evidence is insufficient, or it is too close to tell',
  screened_status STRING COMMENT 'What the screen said before any replay was looked at',
  reason_code STRING COMMENT 'The deciding reason; empty for an eligible case',
  reason_text STRING COMMENT 'The same in words',
  all_reason_codes STRING COMMENT 'Every reason, the deciding one first, separated by semicolons',
  coverage STRING COMMENT 'Where the study''s inputs stand against the training coverage',
  temperature_headroom_c DOUBLE COMMENT 'Least distance of the predicted temperature to the nearer edge of the band, over the whole profile Unit: degC. Orientation: distance to the nearer edge of the band: positive inside the band.',
  temperature_edge STRING COMMENT 'The edge that headroom is to: lower or upper',
  temperature_segment_id STRING COMMENT 'The segment outlet where it is least',
  temperature_interval BIGINT COMMENT 'The interval where it is least',
  temperature_standing STRING COMMENT 'The prediction with its error band against the band: inside, touching, outside or missing',
  drop_headroom_kpa DOUBLE COMMENT 'Smallest allowance minus predicted signed drop, over the whole profile Unit: kPa. Orientation: allowance minus signed drop: positive inside the allowance.',
  drop_segment_id STRING COMMENT 'The segment where it is smallest',
  drop_interval BIGINT COMMENT 'The interval where it is smallest',
  drop_standing STRING COMMENT 'The prediction with its error band against the allowance: inside, touching, outside or missing',
  delivered_m3 DOUBLE COMMENT 'Volume delivered, from the ledger Unit: m3.',
  target_m3 DOUBLE COMMENT 'The promised volume Unit: m3.',
  shortfall_m3 DOUBLE COMMENT 'What is missing from the target Unit: m3. Orientation: target minus delivered, never negative.',
  estimator STRING COMMENT 'The estimator that screened',
  model_version_id STRING COMMENT 'Its version'
) USING DELTA COMMENT 'The status of every study candidate, its reason, and its two headrooms with where each is least. The headrooms are in different units and are never combined. Grain: one row for each study_id, plan_id. Evidence class: screen result.';

CREATE TABLE IF NOT EXISTS study_ranking (
  study_case_id STRING COMMENT 'study_id and plan_id joined by a bar',
  study_id STRING COMMENT 'The study',
  plan_id STRING COMMENT 'The candidate plan',
  status STRING COMMENT 'eligible, flagged or rejected',
  rank BIGINT COMMENT 'Rank by cost among the eligible candidates; empty for the others',
  tie_group BIGINT COMMENT 'Number of the tie the candidate is in; empty when its rank is its own',
  list_order BIGINT COMMENT 'Place in the listing of the eligible candidates',
  shortlist_role STRING COMMENT 'Lowest cost eligible, tied for lowest cost, higher margin alternative, reference plan, or empty',
  total_variable_cost_cu DOUBLE COMMENT 'Modeled cost from the ledger Unit: CU.',
  cu_per_m3 DOUBLE COMMENT 'Cost for each delivered m3; empty when the promise is not met Unit: CU/m3.',
  delta_vs_reference_cu DOUBLE COMMENT 'Modeled cost difference; empty when the reference plan is not eligible or the candidate is rejected Unit: CU. Orientation: this plan minus the reference plan.',
  margin_gained STRING COMMENT 'For the higher margin alternative: the headroom it gains on the lowest-cost choice, in its own unit',
  margin_traded STRING COMMENT 'For the higher margin alternative: the headroom it gives up, in its own unit',
  in_shortlist BOOLEAN COMMENT 'Among the first eligible candidates of the listing, or the reference plan',
  check_order BIGINT COMMENT 'Place in the queue of cases whose replay was asked for; empty when it was not',
  check_reason STRING COMMENT 'Why it was asked for'
) USING DELTA COMMENT 'Eligible candidates ranked by total variable cost, with ties, and the check queue of each study. Grain: one row for each study_id, plan_id. Evidence class: screen result.';

CREATE TABLE IF NOT EXISTS study_summary (
  study_id STRING COMMENT 'The study',
  outcome STRING COMMENT 'shortlist, or no feasible shortlist',
  outcome_detail STRING COMMENT 'Without a shortlist: whether the candidates fail a check or the evidence is insufficient',
  coverage STRING COMMENT 'Where the study''s inputs stand against the training coverage',
  coverage_note STRING COMMENT 'Which inputs are outside, when any is',
  candidates BIGINT COMMENT 'Candidates screened',
  eligible BIGINT COMMENT 'Eligible after the replays',
  flagged BIGINT COMMENT 'Flagged: uncertain, a review is needed',
  rejected BIGINT COMMENT 'Rejected',
  lowest_cost_plan_id STRING COMMENT 'The first-listed candidate of rank 1; empty without a shortlist',
  lowest_cost_cu DOUBLE COMMENT 'Its modeled cost Unit: CU.',
  tied_for_lowest BIGINT COMMENT 'Other candidates within the tie tolerance of it',
  tied_plan_ids STRING COMMENT 'Their plans, separated by semicolons',
  higher_margin_plan_id STRING COMMENT 'The higher margin alternative, when there is one',
  higher_margin_cost_cu DOUBLE COMMENT 'Its modeled cost Unit: CU.',
  margin_gained STRING COMMENT 'The headroom it gains on the lowest-cost choice, in its own unit',
  margin_traded STRING COMMENT 'The headroom it gives up, in its own unit',
  reference_plan_id STRING COMMENT 'The declared same-season reference plan',
  reference_status STRING COMMENT 'Its status in this study',
  reference_reason STRING COMMENT 'Why it is not eligible, when it is not',
  reference_cost_cu DOUBLE COMMENT 'Its modeled cost; empty when it is not eligible Unit: CU.',
  lowest_vs_reference_cu DOUBLE COMMENT 'Modeled cost difference of the lowest-cost choice; empty when the reference plan is not eligible Unit: CU. Orientation: the lowest-cost choice minus the reference plan.',
  delta_suppressed_reason STRING COMMENT 'Why no difference against the reference plan is shown, when none is',
  queued_for_check BIGINT COMMENT 'Replays asked for',
  estimator STRING COMMENT 'The estimator that screened',
  model_version_id STRING COMMENT 'Its version',
  screening_seconds DOUBLE COMMENT 'Computation: predicting, screening and ranking the candidates of the study Unit: s.',
  seconds_to_shortlist DOUBLE COMMENT 'Computation: from reading the study''s brief to its shortlist with evidence Unit: s.',
  timing_label STRING COMMENT 'What kind of time this is: measured locally, computation only'
) USING DELTA COMMENT 'The outcome of each study in one row. Grain: one row for each study_id. Evidence class: screen result.';

CREATE TABLE IF NOT EXISTS case_evidence (
  study_case_id STRING COMMENT 'study_id and plan_id joined by a bar',
  study_id STRING COMMENT 'The study',
  plan_id STRING COMMENT 'The candidate plan',
  evidence_level STRING COMMENT 'screened or reference-checked',
  screened_by STRING COMMENT 'The estimator and version that screened',
  replay_status STRING COMMENT 'not requested, matched, missing or mismatched',
  replay_source_type STRING COMMENT 'The source class of the replay',
  replay_standing STRING COMMENT 'A matched replay against the criteria, compared directly: inside, touching or outside',
  replay_agrees STRING COMMENT 'What the replay says of the screen''s status',
  max_abs_dp_diff_kpa DOUBLE COMMENT 'Largest discrepancy of the drop between replay and prediction Unit: kPa. Orientation: absolute value of replay minus prediction.',
  max_abs_temperature_diff_c DOUBLE COMMENT 'Largest discrepancy of the temperature between replay and prediction Unit: degC. Orientation: absolute value of replay minus prediction.',
  replay_share_within_band DOUBLE COMMENT 'Share of replayed values inside the prediction''s error band Unit: share.',
  replay_drop_headroom_kpa DOUBLE COMMENT 'The replay''s own smallest allowance minus signed drop Unit: kPa. Orientation: allowance minus signed drop: positive inside the allowance.',
  replay_temperature_headroom_c DOUBLE COMMENT 'The replay''s own least distance to the nearer edge of the temperature band Unit: degC. Orientation: distance to the nearer edge of the band: positive inside the band.',
  solver_check STRING COMMENT 'Always not performed in this lab',
  engineer_review STRING COMMENT 'Always not performed in this lab',
  note STRING COMMENT 'What is to be said about the replay'
) USING DELTA COMMENT 'The evidence behind every study candidate: how far up the ladder it has been taken. Evidence is separate from eligibility. Grain: one row for each study_id, plan_id. Evidence class: evidence record.';

CREATE TABLE IF NOT EXISTS agreement_metric (
  scope STRING COMMENT 'test, challenge or study replays',
  metric STRING COMMENT 'What is counted',
  value DOUBLE COMMENT 'The count or share',
  detail STRING COMMENT 'How to read it'
) USING DELTA COMMENT 'How the screen''s verdicts stand against reference data, for held-out families and for replays. Grain: one row for each scope, metric. Evidence class: measured against synthetic reference simulation (stand-in generator).';

CREATE TABLE IF NOT EXISTS price_consumption_effect (
  comparison_id STRING COMMENT 'Identifier of the comparison',
  basis STRING COMMENT 'same plan, or lowest cost eligible in each study',
  plan_id STRING COMMENT 'The plan, for a same-plan comparison',
  base_study_id STRING COMMENT 'First conditions at the first tariff',
  price_study_id STRING COMMENT 'First conditions at the second tariff',
  consumption_study_id STRING COMMENT 'Second conditions at the first tariff',
  both_study_id STRING COMMENT 'Second conditions at the second tariff',
  shown BOOLEAN COMMENT 'False when a plan is not eligible in one of the studies: no difference is shown then',
  suppressed_reason STRING COMMENT 'Why it is not shown',
  base_cu DOUBLE COMMENT 'Cost at the first conditions and tariff Unit: CU.',
  price_effect_cu DOUBLE COMMENT 'Change from the tariff alone Unit: CU. Orientation: second tariff minus first tariff.',
  consumption_effect_cu DOUBLE COMMENT 'Change from conditions alone, at the first tariff Unit: CU. Orientation: second conditions minus first conditions.',
  interaction_cu DOUBLE COMMENT 'What belongs to neither alone Unit: CU.',
  total_change_cu DOUBLE COMMENT 'The whole change; the three parts add up to it Unit: CU. Orientation: the later study minus the base study.'
) USING DELTA COMMENT 'A change of cost between two studies split into what the tariff did and what consumption did. Grain: one row for each comparison_id. Evidence class: arithmetic on ledger costs.';

CREATE TABLE IF NOT EXISTS cost_plan_month (
  month_id STRING COMMENT 'Planning period',
  season_id STRING COMMENT 'Season assumed for the period',
  study_id STRING COMMENT 'The study whose daily cost is carried into the period',
  plan_basis STRING COMMENT 'lowest cost eligible, higher margin alternative or reference plan',
  plan_id STRING COMMENT 'The plan that the basis picks in that study; empty when there is none',
  cost_line STRING COMMENT 'Electricity or DRA',
  quantity DOUBLE COMMENT 'Consumption in the period Unit: kWh or L.',
  quantity_unit STRING COMMENT 'kWh or L',
  modeled_cost_cu DOUBLE COMMENT 'Modeled variable cost in the period; empty when the basis has no eligible plan Unit: CU.',
  delivered_m3 DOUBLE COMMENT 'Volume delivered in the period Unit: m3.',
  study_days BIGINT COMMENT 'Study days in the period Unit: d.'
) USING DELTA COMMENT 'Modeled variable cost by fictional planning period, for the cost plan. Not a forecast and not a budget. Grain: one row for each month_id, plan_basis, cost_line. Evidence class: arithmetic on ledger costs.';

CREATE TABLE IF NOT EXISTS quality_check (
  check_id STRING COMMENT 'Identifier of the check',
  area STRING COMMENT 'splits, units, accounting, ranking, evidence or contracts',
  passed BOOLEAN COMMENT 'Whether it passed',
  observed STRING COMMENT 'What was found',
  expected STRING COMMENT 'What was required'
) USING DELTA COMMENT 'Checks the run makes on its own outputs. A failed check is written down, not hidden. Grain: one row for each check_id. Evidence class: record of the run.';

CREATE TABLE IF NOT EXISTS run_timing (
  step STRING COMMENT 'The step',
  stage STRING COMMENT 'setup, screening, evidence assembly, shortlist triage or checks of the run',
  seconds DOUBLE COMMENT 'Wall time Unit: s.',
  rows BIGINT COMMENT 'Rows the step handled',
  environment STRING COMMENT 'Where the run happened: local or fabric',
  timing_label STRING COMMENT 'What kind of time this is: measured locally, computation only'
) USING DELTA COMMENT 'Wall time of each step of the run that wrote the tables. Computation only. Grain: one row for each step. Evidence class: timing of computation.';

CREATE TABLE IF NOT EXISTS timing_stage (
  stage_order BIGINT COMMENT 'Order of the stage',
  stage STRING COMMENT 'The stage',
  start_event STRING COMMENT 'What starts the clock',
  stop_event STRING COMMENT 'What stops it',
  seconds DOUBLE COMMENT 'Wall time; empty when not measured Unit: s.',
  batch_size BIGINT COMMENT 'How many units the time covers; empty when it does not apply',
  batch_unit STRING COMMENT 'candidate case or study',
  seconds_per_unit DOUBLE COMMENT 'The time divided by the batch size Unit: s.',
  basis STRING COMMENT 'What clock, on what machine',
  human_work_observed STRING COMMENT 'Always no: nobody''s work was observed',
  status STRING COMMENT 'measured locally: computation only, or not measured',
  note STRING COMMENT 'What the time does and does not say'
) USING DELTA COMMENT 'What was timed and what was not: setup, screening for each case, time to a decision-ready shortlist, and signoff. Human stages are not measured and nothing is added up into an end-to-end time. Grain: one row for each stage_order. Evidence class: timing of computation.';

CREATE TABLE IF NOT EXISTS thermal_family (
  observation_family_id STRING COMMENT 'Identifier of the invented observation family',
  role STRING COMMENT 'calibration (the adjustment is fitted on it) or replay (the adjustment is tried on it)',
  season_id STRING COMMENT 'Season of the invented conditions',
  target_volume_m3 DOUBLE COMMENT 'Volume of the invented window Unit: m3.',
  ground_temp_c DOUBLE COMMENT 'Invented ground temperature Unit: degC.',
  inlet_temp_c DOUBLE COMMENT 'Invented inlet temperature Unit: degC.',
  viscosity_cst_15c DOUBLE COMMENT 'Invented viscosity at 15 degC Unit: cSt.',
  density_kg_m3 DOUBLE COMMENT 'Invented density Unit: kg/m3.',
  plan_id STRING COMMENT 'The plan the temperatures are modeled for',
  label STRING COMMENT 'Says that these are invented offline observations and not field data'
) USING DELTA COMMENT 'Optional illustration: the invented conditions behind each family of invented offline observations. These families take no part in training, evaluation, ranking or evidence. Grain: one row for each observation_family_id. Evidence class: invented offline observation, not field data.';

CREATE TABLE IF NOT EXISTS thermal_observation (
  observation_family_id STRING COMMENT 'The invented observation family',
  role STRING COMMENT 'calibration or replay',
  interval_index BIGINT COMMENT 'Interval of the window, 0 first',
  segment_id STRING COMMENT 'The directed segment',
  observed_temperature_c DOUBLE COMMENT 'The invented observation at the segment outlet Unit: degC. Orientation: at the outlet of the directed segment.',
  modeled_before_c DOUBLE COMMENT 'The stand-in''s temperature before the adjustment Unit: degC. Orientation: at the outlet of the directed segment.',
  modeled_after_c DOUBLE COMMENT 'The stand-in''s temperature with the adjustment Unit: degC. Orientation: at the outlet of the directed segment.',
  label STRING COMMENT 'Says that the observation is invented and offline, not field data'
) USING DELTA COMMENT 'Optional illustration: invented, noisy offline observations of segment outlet temperature, beside the modeled temperature before and after the adjustment. Not field data. Grain: one row for each observation_family_id, interval_index, segment_id. Evidence class: invented offline observation, not field data.';

CREATE TABLE IF NOT EXISTS thermal_adjustment (
  parameter STRING COMMENT 'The parameter that is adjusted',
  search_low DOUBLE COMMENT 'Lower end of the search',
  search_high DOUBLE COMMENT 'Upper end of the search',
  steps BIGINT COMMENT 'Values tried',
  fitted_value DOUBLE COMMENT 'The value with the lowest error on the calibration families',
  calibration_families BIGINT COMMENT 'Invented observation families it was fitted on',
  calibration_rows BIGINT COMMENT 'Their observations',
  rmse_before_c DOUBLE COMMENT 'Error on those families before the adjustment Unit: degC.',
  rmse_after_c DOUBLE COMMENT 'Error on those families with it Unit: degC.',
  label STRING COMMENT 'Says that the observations are invented and offline, not field data',
  note STRING COMMENT 'That nothing was calibrated, monitored or deployed'
) USING DELTA COMMENT 'Optional illustration: the one thermal parameter fitted on the calibration-only families. Grain: one row for each parameter. Evidence class: illustration on invented offline observation, not field data.';

CREATE TABLE IF NOT EXISTS thermal_comparison (
  observation_family_id STRING COMMENT 'The invented observation family',
  role STRING COMMENT 'calibration or replay',
  season_id STRING COMMENT 'Season of the invented conditions',
  observations BIGINT COMMENT 'Observations of the family',
  bias_before_c DOUBLE COMMENT 'Mean of modeled minus observed, before the adjustment Unit: degC. Orientation: modeled minus invented observation.',
  rmse_before_c DOUBLE COMMENT 'Root mean squared difference, before Unit: degC.',
  bias_after_c DOUBLE COMMENT 'Mean of modeled minus observed, with the adjustment Unit: degC. Orientation: modeled minus invented observation.',
  rmse_after_c DOUBLE COMMENT 'Root mean squared difference, with it Unit: degC.',
  label STRING COMMENT 'Says that the observations are invented and offline, not field data'
) USING DELTA COMMENT 'Optional illustration: modeled temperature against invented offline observations, before and after the adjustment, for each observation family. Grain: one row for each observation_family_id. Evidence class: illustration on invented offline observation, not field data.';
