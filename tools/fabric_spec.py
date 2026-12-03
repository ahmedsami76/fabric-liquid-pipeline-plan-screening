"""What the Fabric package contains, written once: names, the semantic model, the report, the ontology, the agent.

tools/build_fabric.py turns this into the files under fabric/. The deployment runner reads the names from here, so a
name is spelled in one place. Nothing in this file talks to anything.
"""
from __future__ import annotations

# ------------------------------------------------------------------------------------------------- names
REPOSITORY = "fabric-pipeline-scenario-lab"
WORKSPACE_BASE = "PipelineScenarioLab"
LAKEHOUSE = "ScenarioLabLH"
ENVIRONMENT = "ScenarioLabEnv"              # holds the lab's library as a wheel; every notebook is attached to it
MLFLOW_EXPERIMENT = "ScenarioLabTraining"   # written by notebook 02 when its MLflow mirror is on (scenario_lab/tracking.py)
MLFLOW_MODEL_PREFIX = "ScenarioLabSurrogate"
SEMANTIC_MODEL = "Scenario Lab"
REPORT = "Scenario Lab"
ONTOLOGY = "ScenarioLabOntology"
DATA_AGENT = "ScenarioLabAgent"
PLAN = "ScenarioLabPlan"
BATCH_PIPELINE = "pl_scenario_lab_batch"
THERMAL_PIPELINE = "pl_thermal_illustration"
FILES_ROOT = "Files/scenario_lab"
GATE_FILE = FILES_ROOT + "/deployment/gate-{label}.json"
MIRROR_FILE = "tracking/mlflow-mirror.json"       # under the lab's folder of the Lakehouse Files: what notebook 02's MLflow mirror did
THERMAL_GATE_FILE = FILES_ROOT + "/deployment/gate-thermal-{label}.json"
THERMAL_STAGED_FILE = FILES_ROOT + "/thermal/invented_offline_observations.csv"
THERMAL_LABEL = "invented offline observation \u2014 not field data"
INTERNAL_NOTICE = ("Internal working material. Keep the build and its outputs internal: being able to rehearse it locally is not an authorization to "
                   "publish or share it, to connect it to a tenant or to operate equipment.")

NOTEBOOKS = {
    "01_ingest_casebook": {"phase": "core", "job": "casebook", "title": "01 Ingest the casebook",
                           "does": "Builds the synthetic casebook from the configuration and its seed, and writes the reference tables, the "
                                   "scenario families, the cases, the studies, the interval ledger and the stand-in's reference profiles to the Lakehouse."},
    "02_train_evaluate": {"phase": "core", "job": "train", "title": "02 Train and evaluate",
                          "does": "Reads the stored reference profiles, fits the baseline and the surrogate on the training families, calibrates "
                                  "the error bands, and measures held-out error on unseen families and on an unseen season and load."},
    "03_screen_shortlist": {"phase": "core", "job": "screen", "title": "03 Screen and shortlist",
                            "does": "Prices every candidate once from the stored ledger, predicts, screens and ranks it, asks the stand-in for the "
                                    "replays the shortlists ask for, records the evidence and the timing stages, and checks its own outputs."},
    "90_verify_install": {"phase": "core", "job": "verify", "title": "90 Verify the installation",
                          "does": "Takes measures from the Lakehouse tables, compares them with the expected measures of the shipped "
                                  "configuration, and writes the result where the deployment runner reads it."},
    "10_thermal_illustration": {"phase": "thermal", "job": "thermal", "title": "10 Thermal illustration (optional)",
                                "does": "Stages the file of invented, noisy offline observations in the Lakehouse Files, reads it from there, adjusts one "
                                        "thermal factor on the calibration-only families, replays it on the others, and checks the result. No model, "
                                        "status, rank or evidence of the lab uses it."},
}
PIPELINES = {
    BATCH_PIPELINE: {"phase": "core", "description": "Scenario Lab batch: casebook, training, screening. Synthetic data only.",
                     "activities": [("01 Ingest casebook", "01_ingest_casebook", {}), ("02 Train and evaluate", "02_train_evaluate", {}),
                                    ("03 Screen and shortlist", "03_screen_shortlist", {})]},
    THERMAL_PIPELINE: {"phase": "thermal", "description": "Optional thermal illustration on a file of invented offline observations, read from the "
                                                          "Lakehouse Files. Not field data. Nothing else in the lab uses its result.",
                       "activities": [("10 Thermal illustration", "10_thermal_illustration", {})]},
}

# --------------------------------------------------------------------------------------- semantic model
# Tables of the Lakehouse that the model shows, in display order. Columns and types come from the data contracts.
MODEL_TABLES = [
    "study", "study_summary", "plan_candidate", "study_ranking", "case_screening", "case_evidence", "case_cost", "case_interval_cost",
    "case_profile_prediction", "replay_profile", "price_consumption_effect", "cost_plan_month", "ref_month", "ref_interval", "ref_segment",
    "ref_station", "ref_study_criterion", "ref_study_function", "ref_tariff", "ref_tariff_interval", "ref_season", "ref_pump_mix",
    "ref_dra_class", "ref_delivery_profile", "scenario_family", "model_version", "model_metric", "band_calibration", "agreement_metric",
    "coverage_envelope", "split_manifest", "quality_check", "run_timing", "timing_stage", "scoring_run", "adapter_status", "import_unknown",
]
# Three kinds of fact table, and what keeps one from multiplying another:
#   study-case tables   one row for each study and plan: study_ranking, and through its key case_cost, case_screening and case_evidence
#   ledger table        one row for each study, plan and interval: case_interval_cost
#   profile tables      one row for each study, plan, interval and segment: case_profile_prediction, replay_profile
# A relationship only ever runs from a fact to a dimension (or from a study-case table to study_ranking, key to key). No
# relationship joins a profile table to a cost table, so no visual can repeat a ledger total for each profile row.
PROFILE_TABLES = ("case_profile_prediction", "replay_profile")
COST_TABLES = ("case_cost", "case_interval_cost", "cost_plan_month", "price_consumption_effect")
# (name, from table.column on the many side, to table.column on the one side)
MODEL_RELATIONSHIPS = [
    ("summary_study", "study_summary.study_id", "study.study_id"),
    ("ranking_study", "study_ranking.study_id", "study.study_id"), ("ranking_plan", "study_ranking.plan_id", "plan_candidate.plan_id"),
    ("screening_case", "case_screening.study_case_id", "study_ranking.study_case_id"),
    ("evidence_case", "case_evidence.study_case_id", "study_ranking.study_case_id"),
    ("cost_case", "case_cost.study_case_id", "study_ranking.study_case_id"),
    ("interval_cost_study", "case_interval_cost.study_id", "study.study_id"),
    ("interval_cost_plan", "case_interval_cost.plan_id", "plan_candidate.plan_id"),
    ("interval_cost_interval", "case_interval_cost.interval_index", "ref_interval.interval_index"),
    ("prediction_study", "case_profile_prediction.study_id", "study.study_id"),
    ("prediction_plan", "case_profile_prediction.plan_id", "plan_candidate.plan_id"),
    ("prediction_segment", "case_profile_prediction.segment_id", "ref_segment.segment_id"),
    ("prediction_interval", "case_profile_prediction.interval_index", "ref_interval.interval_index"),
    ("replay_study", "replay_profile.study_id", "study.study_id"), ("replay_plan", "replay_profile.plan_id", "plan_candidate.plan_id"),
    ("replay_segment", "replay_profile.segment_id", "ref_segment.segment_id"),
    ("replay_interval", "replay_profile.interval_index", "ref_interval.interval_index"),
    ("study_tariff", "study.tariff_id", "ref_tariff.tariff_id"), ("study_family", "study.family_id", "scenario_family.family_id"),
    ("family_season", "scenario_family.season_id", "ref_season.season_id"),
    ("tariff_interval_tariff", "ref_tariff_interval.tariff_id", "ref_tariff.tariff_id"),
    ("plan_pump_mix", "plan_candidate.pump_mix_id", "ref_pump_mix.pump_mix_id"), ("plan_dra", "plan_candidate.dra_id", "ref_dra_class.dra_id"),
    ("plan_profile", "plan_candidate.profile_id", "ref_delivery_profile.profile_id"),
    ("criterion_segment", "ref_study_criterion.segment_id", "ref_segment.segment_id"),
    ("band_segment", "band_calibration.segment_id", "ref_segment.segment_id"),
    ("segment_from_station", "ref_segment.from_station_id", "ref_station.station_id"),
    ("metric_model", "model_metric.model_version_id", "model_version.model_version_id"),
    ("cost_plan_month_month", "cost_plan_month.month_id", "ref_month.month_id"),
    ("unknown_contract", "import_unknown.adapter", "adapter_status.adapter"),
]
ONE_CASE = "HASONEVALUE(study[study_id]) && HASONEVALUE(plan_candidate[plan_id]) && HASONEVALUE(ref_segment[segment_id])"
ONE_SEGMENT = "HASONEVALUE(ref_segment[segment_id])"
# table -> [(measure name, DAX, format string, description)]
MEASURES = {
    "study_ranking": [
        ("Candidates", "COUNTROWS(study_ranking)", "#,0", "Candidates screened."),
        ("Eligible candidates", 'CALCULATE(COUNTROWS(study_ranking), study_ranking[status] = "eligible")', "#,0",
         "Candidates that passed every check with room for the model's own error. Eligible means worth a solver study, not approved."),
        ("Flagged candidates", 'CALCULATE(COUNTROWS(study_ranking), study_ranking[status] = "flagged")', "#,0",
         "Candidates the screen cannot rule on. A point prediction alone does not clear them, and neither does a replay."),
        ("Rejected candidates", 'CALCULATE(COUNTROWS(study_ranking), study_ranking[status] = "rejected")', "#,0", "Candidates ruled out, each with a reason."),
        ("Replays asked for", "CALCULATE(COUNTROWS(study_ranking), NOT ISBLANK(study_ranking[check_order]))", "#,0",
         "Cases whose replay the shortlists asked for: where an approved solver run and an engineer's time would go."),
        ("Lowest eligible cost (CU)", 'CALCULATE(MIN(study_ranking[total_variable_cost_cu]), study_ranking[status] = "eligible")', "#,0",
         "Lowest total variable cost among eligible candidates, for one study day. Blank when nothing is eligible."),
        ("Modeled difference vs reference (CU)",
         "IF(HASONEVALUE(study_ranking[study_case_id]), SUM(study_ranking[delta_vs_reference_cu]))", "+#,0;-#,0;0",
         "Modeled cost difference from the same-season reference plan in the same study. Blank when the reference plan is not eligible: "
         "no difference is shown then. Modeled energy and chemical spend, not booked savings."),
        ("Status", "SELECTEDVALUE(study_ranking[status])", "", "The status of one candidate: eligible, flagged or rejected. No status authorizes an operation."),
        ("Shortlist role", "SELECTEDVALUE(study_ranking[shortlist_role])", "", "The role of one candidate in its study's shortlist, when it has one."),
        ("Margin gained", "SELECTEDVALUE(study_ranking[margin_gained])", "", "What a higher-margin alternative gains against the lowest-cost choice, in its own unit."),
        ("Margin traded away", "SELECTEDVALUE(study_ranking[margin_traded])", "", "What a higher-margin alternative gives up against the lowest-cost choice, in its own unit."),
    ],
    "case_cost": [
        ("Total variable cost (CU)", "SUM(case_cost[total_variable_cost_cu])", "#,0",
         "Electricity and DRA from the interval ledger, added once for each study and plan. Leaves out demand and fixed charges, maintenance, labour "
         "and every capital cost. The same number whichever estimator or replay judged the plan."),
        ("Electricity cost (CU)", "SUM(case_cost[electricity_cu])", "#,0", "Sum over intervals of kWh times CU/kWh."),
        ("DRA cost (CU)", "SUM(case_cost[dra_cu])", "#,0", "Litres times CU per litre."),
        ("Electricity (kWh)", "SUM(case_cost[electricity_kwh])", "#,0", "Electricity of the ledger in the window."),
        ("DRA (L)", "SUM(case_cost[dra_litres])", "#,0", "DRA of the ledger in the window."),
        ("Delivered volume (m3)", "SUM(case_cost[delivered_m3])", "#,0", "Volume the ledger delivers in the window."),
        ("Target volume (m3)", "IF(HASONEVALUE(case_cost[study_case_id]), MAX(case_cost[target_m3]))", "#,0", "The delivery promise held fixed, for one candidate."),
        ("Throughput (m3/h)", "IF(HASONEVALUE(case_cost[study_case_id]), MAX(case_cost[throughput_m3h]))", "#,0", "Delivered volume over the window, for one candidate."),
        ("Hours to target (h)", "IF(HASONEVALUE(case_cost[study_case_id]), MAX(case_cost[hours_to_target]))", "0.0",
         "When the cumulative delivery first reaches the target less the tolerance. Blank when it never does."),
        ("Cost per m3 (CU/m3)", "IF(HASONEVALUE(case_cost[study_case_id]), MAX(case_cost[cu_per_m3]))", "0.0000",
         "Total variable cost divided by delivered volume, for one candidate, and only when the delivery promise is met."),
    ],
    "case_screening": [
        ("Drop headroom (kPa)", "IF(HASONEVALUE(case_screening[study_case_id]), MAX(case_screening[drop_headroom_kpa]))", "+#,0;-#,0;0",
         "The smallest study allowance minus signed drop over the whole profile of one candidate, in kPa of differential. Never combined with the temperature headroom."),
        ("Temperature headroom (degC)", "IF(HASONEVALUE(case_screening[study_case_id]), MAX(case_screening[temperature_headroom_c]))", "+0.0;-0.0;0.0",
         "The least distance to either edge of the temperature study band over the whole profile of one candidate, in degrees C. Never combined with the drop headroom."),
        ("Reason", "SELECTEDVALUE(case_screening[reason_text])", "", "Why one candidate is flagged or rejected."),
    ],
    "case_evidence": [
        ("Screened only", 'CALCULATE(COUNTROWS(case_evidence), case_evidence[evidence_level] = "screened")', "#,0", "Candidates with a screening status and nothing more."),
        ("Reference-checked", 'CALCULATE(COUNTROWS(case_evidence), case_evidence[evidence_level] = "reference-checked")', "#,0",
         "Candidates compared with a matched replay. In this lab the replay comes from a seeded stand-in generator, not from a solver."),
        ("Solver-checked", '"not performed"', "", "No approved physics solver has run any case in this lab."),
        ("Engineer-reviewed", '"not performed"', "", "No qualified engineer has reviewed any case in this lab."),
        ("Replays that contradict the screen", 'CALCULATE(COUNTROWS(case_evidence), case_evidence[replay_agrees] = "contradicts") + 0', "#,0",
         "Matched replays where an eligible case is outside a criterion or a rejected case is inside them."),
        ("Evidence class", "SELECTEDVALUE(case_evidence[evidence_level])", "", "How far up the evidence ladder one candidate was taken: screened or reference-checked."),
        ("Screened by", "SELECTEDVALUE(case_evidence[screened_by])", "", "The estimator and version that screened one candidate."),
    ],
    "case_profile_prediction": [
        ("Predicted segment drop (kPa)", f"IF({ONE_CASE}, AVERAGE(case_profile_prediction[dp_kpa]))", "#,0",
         "Predicted signed drop on one directed segment, upstream minus downstream, kPa of differential. Needs one study, one plan and one segment."),
        ("Predicted drop, band upper (kPa)", f"IF({ONE_CASE}, AVERAGE(case_profile_prediction[dp_kpa]) + AVERAGE(case_profile_prediction[dp_band_kpa]))", "#,0",
         "The predicted drop plus the half-width of its empirical error band."),
        ("Predicted drop, band lower (kPa)", f"IF({ONE_CASE}, AVERAGE(case_profile_prediction[dp_kpa]) - AVERAGE(case_profile_prediction[dp_band_kpa]))", "#,0",
         "The predicted drop minus the half-width of its empirical error band."),
        ("Predicted outlet temperature (degC)", f"IF({ONE_CASE}, AVERAGE(case_profile_prediction[temperature_c]))", "0.0",
         "Predicted temperature at the outlet of one directed segment. Needs one study, one plan and one segment."),
        ("Predicted temperature, band upper (degC)",
         f"IF({ONE_CASE}, AVERAGE(case_profile_prediction[temperature_c]) + AVERAGE(case_profile_prediction[temperature_band_c]))", "0.0",
         "The predicted outlet temperature plus the half-width of its empirical error band."),
        ("Predicted temperature, band lower (degC)",
         f"IF({ONE_CASE}, AVERAGE(case_profile_prediction[temperature_c]) - AVERAGE(case_profile_prediction[temperature_band_c]))", "0.0",
         "The predicted outlet temperature minus the half-width of its empirical error band."),
    ],
    "replay_profile": [
        ("Replayed segment drop (kPa)", f"IF({ONE_CASE}, AVERAGE(replay_profile[dp_kpa]))", "#,0",
         "Signed drop of a matched replay on one directed segment, upstream minus downstream, kPa of differential."),
        ("Replayed outlet temperature (degC)", f"IF({ONE_CASE}, AVERAGE(replay_profile[temperature_c]))", "0.0", "Outlet temperature of a matched replay on one directed segment."),
    ],
    "ref_study_criterion": [
        ("Segment-drop study allowance (kPa)", f'IF({ONE_SEGMENT}, CALCULATE(MAX(ref_study_criterion[value]), ref_study_criterion[quantity] = "dp_kpa"))', "#,0",
         "The illustrative study allowance for the signed drop on one segment. Not an operating limit."),
        ("Temperature study band, lower edge (degC)",
         f'IF({ONE_SEGMENT}, CALCULATE(MAX(ref_study_criterion[value]), ref_study_criterion[quantity] = "temperature_c", ref_study_criterion[edge] = "lower"))', "0.0",
         "The lower edge of the illustrative temperature study band at one segment outlet. Not an operating limit."),
        ("Temperature study band, upper edge (degC)",
         f'IF({ONE_SEGMENT}, CALCULATE(MAX(ref_study_criterion[value]), ref_study_criterion[quantity] = "temperature_c", ref_study_criterion[edge] = "upper"))', "0.0",
         "The upper edge of the illustrative temperature study band at one segment outlet. Not an operating limit."),
    ],
    "cost_plan_month": [
        ("Modeled variable cost (CU)", "SUM(cost_plan_month[modeled_cost_cu])", "#,0",
         "Modeled variable cost of the planning period: one study day carried into every study day. Not a forecast, not a budget and not savings."),
        ("Modeled cost, lowest cost eligible (CU)", 'CALCULATE([Modeled variable cost (CU)], cost_plan_month[plan_basis] = "lowest cost eligible")', "#,0",
         "Modeled variable cost of the lowest-cost eligible plan of the period's season."),
        ("Modeled cost, higher margin alternative (CU)",
         'CALCULATE([Modeled variable cost (CU)], cost_plan_month[plan_basis] = "higher margin alternative")', "#,0",
         "Modeled variable cost of the higher-margin alternative of the period's season."),
        ("Modeled cost of extra margin (CU)",
         "VAR more = [Modeled cost, higher margin alternative (CU)] VAR least = [Modeled cost, lowest cost eligible (CU)] "
         "RETURN IF(NOT ISBLANK(more) && NOT ISBLANK(least), more - least)", "+#,0;-#,0;0",
         "What the higher-margin alternative costs above the lowest-cost eligible plan. Modeled spend, not booked savings."),
        ("Plan volume (m3)", 'CALCULATE(SUM(cost_plan_month[delivered_m3]), cost_plan_month[cost_line] = "Electricity", '
                             'cost_plan_month[plan_basis] = "lowest cost eligible")', "#,0", "Volume delivered in the period."),
        ("Modeled cost per m3 (CU/m3)", "DIVIDE([Modeled cost, lowest cost eligible (CU)], [Plan volume (m3)])", "0.0000",
         "Modeled variable cost of the lowest-cost eligible plan divided by the volume delivered."),
    ],
    "price_consumption_effect": [
        ("Price effect (CU)", 'CALCULATE(SUM(price_consumption_effect[price_effect_cu]), price_consumption_effect[basis] = "lowest cost eligible in each study")', "+#,0;-#,0;0",
         "Change in the lowest eligible cost from the tariff alone."),
        ("Consumption effect (CU)", 'CALCULATE(SUM(price_consumption_effect[consumption_effect_cu]), price_consumption_effect[basis] = "lowest cost eligible in each study")',
         "+#,0;-#,0;0", "Change in the lowest eligible cost from conditions alone, at the first tariff."),
        ("Interaction (CU)", 'CALCULATE(SUM(price_consumption_effect[interaction_cu]), price_consumption_effect[basis] = "lowest cost eligible in each study")', "+#,0;-#,0;0",
         "What belongs to neither the tariff nor the conditions alone."),
    ],
    "model_metric": [
        ("MAE", "AVERAGE(model_metric[mae])", "#,0.000", "Mean absolute error on held-out simulation data, in the unit of its quantity. Read it for one slice at a time."),
        ("RMSE", "AVERAGE(model_metric[rmse])", "#,0.000", "Root mean square error on held-out simulation data, in the unit of its quantity."),
        ("Mean signed bias", "AVERAGE(model_metric[bias])", "+#,0.000;-#,0.000;0.000", "The mean of prediction minus reference, in the unit of its quantity."),
        ("Band coverage observed", "AVERAGE(model_metric[band_coverage_observed])", "0.0%", "Share of held-out values inside the empirical error band."),
    ],
    "quality_check": [
        ("Checks failed", "CALCULATE(COUNTROWS(quality_check), quality_check[passed] = FALSE()) + 0", "#,0", "Checks of the run on its own outputs that did not pass."),
    ],
}
HIDDEN_COLUMNS = {"case_profile_prediction": ["study_id", "plan_id", "segment_id", "interval_index"],
                  "replay_profile": ["study_id", "plan_id", "segment_id", "interval_index"],
                  "case_interval_cost": ["study_id", "plan_id", "interval_index"], "case_cost": ["study_case_id", "study_id", "plan_id"],
                  "case_screening": ["study_case_id", "study_id", "plan_id"], "case_evidence": ["study_case_id", "study_id", "plan_id"]}

# ------------------------------------------------------------------------------------------------ report
# A page is (name, display name, [visuals]). A visual is a dict: type, title, alt, box (x, y, w, h), fields, optional filter.
# A field is ("column", table, column), ("measure", table, measure) and goes into the role named with it.
NOTICE = ("Synthetic casebook. Study criteria are illustrative and are not operating limits. Costs are modeled energy and chemical spend, "
          "not booked savings. Solver-checked: not performed. Engineer-reviewed: not performed. No status authorizes an operation. " + INTERNAL_NOTICE)
FINANCE_LINE = "This is modeled energy and chemical spend, not booked savings."
ENGINEERING_LINE = "A band reaching a study edge is a reason for review, not a clearance to operate."


def _col(table, column):
    return ("column", table, column)


def _mea(table, measure):
    return ("measure", table, measure)


_SLICER_STUDY = {"type": "slicer", "title": "Study", "alt": "Choose a study", "box": (24, 110, 300, 150), "fields": {"Values": [_col("study", "study_id")]}}
REPORT_PAGES = [
    ("decision", "Decision", [
        {"type": "textbox", "title": "Can a good summer plan still work in winter?", "text": NOTICE, "box": (24, 16, 1232, 84)},
        _SLICER_STUDY,
        {"type": "card", "title": "Eligible", "alt": "Eligible candidates", "box": (340, 110, 170, 150), "fields": {"Values": [_mea("study_ranking", "Eligible candidates")]}},
        {"type": "card", "title": "Flagged", "alt": "Flagged candidates", "box": (522, 110, 170, 150), "fields": {"Values": [_mea("study_ranking", "Flagged candidates")]}},
        {"type": "card", "title": "Rejected", "alt": "Rejected candidates", "box": (704, 110, 170, 150),
         "fields": {"Values": [_mea("study_ranking", "Rejected candidates")]}},
        {"type": "card", "title": "Replays asked for", "alt": "Cases whose replay was asked for", "box": (886, 110, 180, 150),
         "fields": {"Values": [_mea("study_ranking", "Replays asked for")]}},
        {"type": "card", "title": "Lowest eligible cost, CU", "alt": "Lowest eligible cost in CU", "box": (1078, 110, 178, 150),
         "fields": {"Values": [_mea("study_ranking", "Lowest eligible cost (CU)")]}},
        {"type": "tableEx", "title": "Outcome of each study", "alt": "Table: the outcome of each study, its counts, its lowest-cost plan, its higher-margin alternative and its reference plan",
         "box": (24, 276, 1232, 190), "fields": {"Values": [
             _col("study_summary", "study_id"), _col("study_summary", "outcome"), _col("study_summary", "outcome_detail"), _col("study_summary", "coverage"),
             _col("study_summary", "eligible"), _col("study_summary", "flagged"), _col("study_summary", "rejected"), _col("study_summary", "lowest_cost_plan_id"),
             _col("study_summary", "lowest_cost_cu"), _col("study_summary", "tied_plan_ids"), _col("study_summary", "higher_margin_plan_id"),
             _col("study_summary", "margin_gained"), _col("study_summary", "margin_traded"), _col("study_summary", "reference_status"),
             _col("study_summary", "delta_suppressed_reason")]}},
        {"type": "tableEx", "title": "Shortlist. Drill through on a row to its engineering evidence",
         "alt": "Table: shortlisted candidates with status, rank, cost, difference from the reference plan and the replay that was asked for",
         "box": (24, 482, 1232, 222), "fields": {"Values": [
             _col("study", "study_id"), _col("plan_candidate", "plan_id"), _col("study_ranking", "list_order"), _col("study_ranking", "shortlist_role"),
             _col("study_ranking", "status"), _col("study_ranking", "rank"), _col("study_ranking", "tie_group"), _col("study_ranking", "total_variable_cost_cu"),
             _col("study_ranking", "delta_vs_reference_cu"), _col("study_ranking", "check_order"), _col("study_ranking", "check_reason")]},
         "filter": ("study_ranking", "in_shortlist", "true")},
    ]),
    ("scorecard", "Scorecards", [
        {"type": "textbox", "title": "Reference plan, lowest eligible cost and higher-margin alternative, side by side",
         "text": "One study day, from one interval ledger. Does the electricity saved justify the extra DRA? Which margin changes? The drop headroom is in kPa of "
                 "differential and the temperature headroom in degrees C: they are never combined. Finance: \u201c" + FINANCE_LINE + "\u201d " + NOTICE,
         "box": (24, 16, 1232, 104)},
        {"type": "slicer", "title": "Study", "alt": "Choose a study", "box": (24, 130, 300, 150), "fields": {"Values": [_col("study", "study_id")]}},
        {"type": "tableEx", "title": "Delivery and cost of the shortlisted plans", "alt": "Table: delivery against target, throughput, electricity, DRA and costs of each shortlisted plan",
         "box": (340, 130, 916, 270), "fields": {"Values": [
             _col("plan_candidate", "plan_id"), _mea("study_ranking", "Shortlist role"), _mea("study_ranking", "Status"), _mea("case_cost", "Delivered volume (m3)"),
             _mea("case_cost", "Target volume (m3)"), _mea("case_cost", "Hours to target (h)"), _mea("case_cost", "Throughput (m3/h)"), _mea("case_cost", "Electricity (kWh)"),
             _mea("case_cost", "DRA (L)"), _mea("case_cost", "Electricity cost (CU)"), _mea("case_cost", "DRA cost (CU)"), _mea("case_cost", "Total variable cost (CU)"),
             _mea("case_cost", "Cost per m3 (CU/m3)"), _mea("study_ranking", "Modeled difference vs reference (CU)")]},
         "filter": ("study_ranking", "in_shortlist", "true")},
        {"type": "tableEx", "title": "Margins and evidence of the shortlisted plans",
         "alt": "Table: the two headrooms, the margin gained and traded away, the estimator and the evidence class of each shortlisted plan",
         "box": (24, 416, 1232, 288), "fields": {"Values": [
             _col("plan_candidate", "plan_id"), _mea("study_ranking", "Shortlist role"), _mea("study_ranking", "Status"), _mea("case_screening", "Reason"),
             _mea("case_screening", "Drop headroom (kPa)"), _mea("case_screening", "Temperature headroom (degC)"), _mea("study_ranking", "Margin gained"),
             _mea("study_ranking", "Margin traded away"), _mea("case_evidence", "Screened by"), _mea("case_evidence", "Evidence class"),
             _mea("case_evidence", "Solver-checked"), _mea("case_evidence", "Engineer-reviewed")]},
         "filter": ("study_ranking", "in_shortlist", "true")},
    ]),
    ("cost", "Cost", [
        {"type": "textbox", "title": "Electricity, DRA and the tariff", "text": "Electricity is the sum over intervals of kWh times the interval's price. "
         "DRA is litres times the price per litre. The two are added once, from one ledger. " + NOTICE, "box": (24, 16, 1232, 84)},
        _SLICER_STUDY,
        {"type": "clusteredBarChart", "title": "Electricity and DRA cost by shortlisted plan, CU", "alt": "Bar chart: electricity cost and DRA cost of each shortlisted plan",
         "box": (340, 110, 916, 280), "fields": {"Category": [_col("plan_candidate", "plan_id")],
                                                 "Y": [_mea("case_cost", "Electricity cost (CU)"), _mea("case_cost", "DRA cost (CU)")]},
         "filter": ("study_ranking", "in_shortlist", "true")},
        {"type": "tableEx", "title": "Tariff, conditions and both", "alt": "Table: the change of cost between studies split into price effect, consumption effect and interaction",
         "box": (24, 406, 1232, 130), "fields": {"Values": [
             _col("price_consumption_effect", "basis"), _col("price_consumption_effect", "plan_id"), _col("price_consumption_effect", "shown"),
             _col("price_consumption_effect", "base_cu"), _col("price_consumption_effect", "price_effect_cu"),
             _col("price_consumption_effect", "consumption_effect_cu"), _col("price_consumption_effect", "interaction_cu"),
             _col("price_consumption_effect", "total_change_cu"), _col("price_consumption_effect", "suppressed_reason")]}},
        {"type": "pivotTable", "title": "Modeled variable cost by planning period, CU", "alt": "Matrix: modeled variable cost by planning period and plan basis",
         "box": (24, 552, 1232, 152), "fields": {"Rows": [_col("cost_plan_month", "plan_basis")], "Columns": [_col("ref_month", "month_id")],
                                                 "Values": [_mea("cost_plan_month", "Modeled variable cost (CU)")]}},
    ]),
    ("evidence", "Engineering evidence", [
        {"type": "textbox", "title": "One candidate, one directed segment",
         "text": "Reached by drill-through from a shortlist row, or choose a study, a plan and a segment here. A drop is upstream minus downstream on a directed segment, "
                 "in kPa of differential; no absolute or gauge pressure is modeled. Engineering: \u201c" + ENGINEERING_LINE + "\u201d " + NOTICE, "box": (24, 16, 1232, 104)},
        {"type": "slicer", "title": "Study", "alt": "Choose a study", "box": (24, 130, 300, 96), "fields": {"Values": [_col("study", "study_id")]}},
        {"type": "slicer", "title": "Plan", "alt": "Choose a candidate plan", "box": (24, 234, 300, 96), "fields": {"Values": [_col("plan_candidate", "plan_id")]}},
        {"type": "slicer", "title": "Directed segment", "alt": "Choose a directed segment", "box": (24, 338, 300, 96), "fields": {"Values": [_col("ref_segment", "segment_id")]}},
        {"type": "lineChart", "title": "Signed drop on the segment over the window, kPa: prediction, its band, replay and study allowance",
         "alt": "Line chart: predicted signed drop with the upper and lower edge of its error band, the replayed drop and the study allowance, for each interval of the window",
         "box": (340, 130, 450, 304), "fields": {"Category": [_col("ref_interval", "interval_label")],
                                                 "Y": [_mea("case_profile_prediction", "Predicted segment drop (kPa)"), _mea("case_profile_prediction", "Predicted drop, band upper (kPa)"),
                                                       _mea("case_profile_prediction", "Predicted drop, band lower (kPa)"), _mea("replay_profile", "Replayed segment drop (kPa)"),
                                                       _mea("ref_study_criterion", "Segment-drop study allowance (kPa)")]}},
        {"type": "lineChart", "title": "Outlet temperature of the segment over the window, degC: prediction, its band, replay and study band",
         "alt": "Line chart: predicted outlet temperature with the upper and lower edge of its error band, the replayed temperature and the two edges of the study band, for each interval",
         "box": (806, 130, 450, 304), "fields": {"Category": [_col("ref_interval", "interval_label")],
                                                 "Y": [_mea("case_profile_prediction", "Predicted outlet temperature (degC)"),
                                                       _mea("case_profile_prediction", "Predicted temperature, band upper (degC)"),
                                                       _mea("case_profile_prediction", "Predicted temperature, band lower (degC)"),
                                                       _mea("replay_profile", "Replayed outlet temperature (degC)"),
                                                       _mea("ref_study_criterion", "Temperature study band, lower edge (degC)"),
                                                       _mea("ref_study_criterion", "Temperature study band, upper edge (degC)")]}},
        {"type": "tableEx", "title": "Screening", "alt": "Table: status, reason, coverage and the two headrooms of the candidate, each with its segment and interval",
         "box": (24, 450, 1232, 120),
         "fields": {"Values": [_col("case_screening", "study_id"), _col("case_screening", "plan_id"), _col("case_screening", "status"), _col("case_screening", "screened_status"),
                               _col("case_screening", "reason_text"), _col("case_screening", "coverage"), _col("case_screening", "drop_headroom_kpa"),
                               _col("case_screening", "drop_segment_id"), _col("case_screening", "drop_interval"), _col("case_screening", "temperature_headroom_c"),
                               _col("case_screening", "temperature_edge"), _col("case_screening", "temperature_segment_id"), _col("case_screening", "temperature_interval")]}},
        {"type": "tableEx", "title": "Evidence", "alt": "Table: evidence class, estimator, replay status and result, and the checks that were not performed",
         "box": (24, 586, 1232, 118),
         "fields": {"Values": [_col("case_evidence", "study_id"), _col("case_evidence", "plan_id"), _col("case_evidence", "evidence_level"), _col("case_evidence", "screened_by"),
                               _col("case_evidence", "replay_status"), _col("case_evidence", "replay_source_type"), _col("case_evidence", "replay_standing"),
                               _col("case_evidence", "replay_agrees"), _col("case_evidence", "max_abs_dp_diff_kpa"), _col("case_evidence", "max_abs_temperature_diff_c"),
                               _col("case_evidence", "replay_share_within_band"), _col("case_evidence", "solver_check"), _col("case_evidence", "engineer_review"),
                               _col("case_evidence", "note")]}},
    ]),
    ("model", "Model and data", [
        {"type": "textbox", "title": "What was fitted, on what, and how well", "text": "Trained and evaluated against simulation data from a seeded stand-in generator, never against "
         "observations. Held-out error is measured on scenario families that fitting, tuning and calibration never used. A residual is prediction minus reference. " + NOTICE,
         "box": (24, 16, 1232, 84)},
        {"type": "tableEx", "title": "Model versions", "alt": "Table: the fitted estimators and what decides them", "box": (24, 110, 1232, 110),
         "fields": {"Values": [_col("model_version", "model_version_id"), _col("model_version", "estimator"), _col("model_version", "casebook_version"),
                               _col("model_version", "feature_schema"), _col("model_version", "split_hash"), _col("model_version", "seed"),
                               _col("model_version", "penalty"), _col("model_version", "training_families"), _col("model_version", "training_cases"),
                               _col("model_version", "training_slices")]}},
        {"type": "tableEx", "title": "Held-out error", "alt": "Table: error measures, bias and band coverage by estimator, partition, slice and quantity, with family, case and row counts",
         "box": (24, 236, 1232, 240),
         "fields": {"Values": [_col("model_metric", "estimator"), _col("model_metric", "split"), _col("model_metric", "slice_type"), _col("model_metric", "slice"),
                               _col("model_metric", "quantity"), _col("model_metric", "unit"), _col("model_metric", "families"), _col("model_metric", "cases"),
                               _col("model_metric", "profile_rows"), _col("model_metric", "mae"), _col("model_metric", "rmse"), _col("model_metric", "p95_abs_error"),
                               _col("model_metric", "max_abs_error"), _col("model_metric", "bias"), _col("model_metric", "r2"),
                               _col("model_metric", "band_coverage_observed")]}},
        {"type": "tableEx", "title": "Screen against reference data", "alt": "Table: how the screen's verdicts stand against held-out reference data and replays",
         "box": (24, 492, 760, 212),
         "fields": {"Values": [_col("agreement_metric", "scope"), _col("agreement_metric", "metric"), _col("agreement_metric", "value"), _col("agreement_metric", "detail")]}},
        {"type": "tableEx", "title": "Partitions: families, cases and rows", "alt": "Table: families, cases, slices and profile rows of each partition by season and load",
         "box": (800, 492, 456, 212),
         "fields": {"Values": [_col("split_manifest", "split"), _col("split_manifest", "season_id"), _col("split_manifest", "load_band"), _col("split_manifest", "families"),
                               _col("split_manifest", "cases"), _col("split_manifest", "profile_rows")]}},
    ]),
    ("run", "Timing, checks and future inputs", [
        {"type": "textbox", "title": "What was timed, what was checked, and what is not known",
         "text": "Only computation was timed. A stage that nobody observed is not measured, and no time is assumed for it. A file contract grants no permission, "
                 "licence, execution arrangement, interface or data handling. " + NOTICE, "box": (24, 16, 1232, 84)},
        {"type": "tableEx", "title": "Timing stages", "alt": "Table: each timing stage with its start and stop event, its time, its batch, its basis and whether human work was observed",
         "box": (24, 110, 1232, 190),
         "fields": {"Values": [_col("timing_stage", "stage_order"), _col("timing_stage", "stage"), _col("timing_stage", "start_event"), _col("timing_stage", "stop_event"),
                               _col("timing_stage", "seconds"), _col("timing_stage", "batch_size"), _col("timing_stage", "batch_unit"), _col("timing_stage", "seconds_per_unit"),
                               _col("timing_stage", "basis"), _col("timing_stage", "human_work_observed"), _col("timing_stage", "status")]}},
        {"type": "tableEx", "title": "Checks of the run on its own outputs", "alt": "Table: the checks the run makes on its own outputs", "box": (24, 316, 760, 200),
         "fields": {"Values": [_col("quality_check", "check_id"), _col("quality_check", "area"), _col("quality_check", "passed"),
                               _col("quality_check", "observed"), _col("quality_check", "expected")]}},
        {"type": "tableEx", "title": "The four jobs, and this lab's place", "alt": "Table: the four jobs of a hydraulics team and what this lab does with each",
         "box": (800, 316, 456, 200),
         "fields": {"Values": [_col("ref_study_function", "job"), _col("ref_study_function", "place"), _col("ref_study_function", "in_this_lab")]}},
        {"type": "tableEx", "title": "File contracts", "alt": "Table: the two read-only file contracts and their status", "box": (24, 532, 600, 172),
         "fields": {"Values": [_col("adapter_status", "adapter"), _col("adapter_status", "contract"), _col("adapter_status", "status"),
                               _col("adapter_status", "rows_read"), _col("adapter_status", "detail")]}},
        {"type": "tableEx", "title": "What is not known about each possible import", "alt": "Table: five separate unknowns for each possible import, all unknown",
         "box": (640, 532, 616, 172),
         "fields": {"Values": [_col("import_unknown", "adapter"), _col("import_unknown", "question"), _col("import_unknown", "status")]}},
    ]),
]
# Pages that are drill-through targets: page -> the fields a data point brings with it.
REPORT_DRILLTHROUGH = {"evidence": [("study", "study_id"), ("plan_candidate", "plan_id")]}

# ---------------------------------------------------------------------------------------------- ontology
# entity: (name, description, backing table, key column, [columns as properties]); a property is the column in camelCase.
ONTOLOGY_ENTITIES = [
    ("Line", "The one fictional study line. Every pressure on it is a drop on a directed segment; none is absolute or gauge.", "ref_line", "line_id",
     ["line_id", "line_name", "interval_minutes", "window_hours", "pressure_drop_unit", "pressure_drop_orientation", "currency_unit"]),
    ("Station", "A location on the line: a pump station by ordinal, or the delivery point.", "ref_station", "station_id",
     ["station_id", "station_name", "station_type", "station_ordinal", "units_installed"]),
    ("PumpUnit", "A liquid pump unit of a pump station, by ordinal.", "ref_pump_unit", "pump_unit_id", ["pump_unit_id", "unit_name", "unit_ordinal"]),
    ("Segment", "A directed segment of the line, from one location to the next. A drop on it is upstream minus downstream.", "ref_segment", "segment_id",
     ["segment_id", "segment_name", "segment_ordinal", "direction", "resistance_class"]),
    ("StudyCriterion", "An illustrative study criterion a profile is screened against: an edge of the temperature study band, or the segment-drop study "
                       "allowance. Not an operating limit.", "ref_study_criterion", "criterion_id",
     ["criterion_id", "quantity", "edge", "value", "unit", "orientation", "note"]),
    ("StudyFunction", "One of the four jobs of a hydraulics team, and what this lab does with it.", "ref_study_function", "function_id",
     ["function_id", "job", "place", "in_this_lab"]),
    ("Season", "A season of the casebook.", "ref_season", "season_id", ["season_id", "season_label"]),
    ("Tariff", "A synthetic electricity tariff.", "ref_tariff", "tariff_id", ["tariff_id", "tariff_label", "mean_cu_per_kwh", "min_cu_per_kwh", "max_cu_per_kwh"]),
    ("ScenarioFamily", "One independent scenario: liquid, ground and load conditions, and an optional planned unavailability as a study input.", "scenario_family",
     "family_id", ["family_id", "load_band", "target_volume_m3", "ground_temp_c", "inlet_temp_c", "viscosity_cst_15c", "density_kg_m3", "split", "purpose", "outage_units"]),
    ("PumpMixClass", "An abstract study label for how many pump units run. Not a setting for any station.", "ref_pump_mix", "pump_mix_id",
     ["pump_mix_id", "pump_mix_label", "units_running_total", "rated_flow_m3h"]),
    ("DraClass", "An abstract study label for a drag-reducing agent concentration.", "ref_dra_class", "dra_id", ["dra_id", "dra_label", "dra_ppm"]),
    ("DeliveryProfile", "How the same total volume is spread over the delivery window.", "ref_delivery_profile", "profile_id", ["profile_id", "profile_label"]),
    ("CandidatePlan", "A candidate plan: one pump-mix class, one DRA class and one delivery profile.", "plan_candidate", "plan_id",
     ["plan_id", "plan_label", "plan_role", "units_running_total", "dra_ppm", "rated_flow_m3h"]),
    ("Study", "One comparison: a scenario family, a tariff and the declared same-season reference plan. The delivery promise is held fixed.", "study", "study_id",
     ["study_id", "study_title", "purpose", "story_step", "target_volume_m3", "load_band"]),
    ("StudyOutcome", "What a study concluded: a shortlist or no feasible shortlist, with its counts and the trade its higher-margin alternative makes.", "study_summary",
     "study_id", ["study_id", "outcome", "outcome_detail", "coverage", "coverage_note", "candidates", "eligible", "flagged", "rejected", "lowest_cost_plan_id",
                  "lowest_cost_cu", "tied_plan_ids", "higher_margin_plan_id", "margin_gained", "margin_traded", "reference_status", "reference_reason",
                  "delta_suppressed_reason", "queued_for_check", "estimator"]),
    ("StudyCandidate", "A candidate plan in one study: its status, rank and total variable cost. No status authorizes an operation.", "study_ranking",
     "study_case_id", ["study_case_id", "status", "rank", "tie_group", "shortlist_role", "total_variable_cost_cu", "cu_per_m3", "delta_vs_reference_cu",
                       "margin_gained", "margin_traded", "in_shortlist", "check_order", "check_reason"]),
    ("LedgerCost", "What the interval ledger gives one candidate in one study: delivery, electricity, DRA and cost, priced once whichever estimator or replay "
                   "judged it. Modeled spend, not booked savings.", "case_cost", "study_case_id",
     ["study_case_id", "cost_source", "delivered_m3", "target_m3", "delivery_met", "hours_to_target", "throughput_m3h", "electricity_kwh", "electricity_cu",
      "dra_litres", "dra_cu", "total_variable_cost_cu", "cu_per_m3"]),
    ("ScreeningResult", "Why a candidate has its status, and its two headrooms to the illustrative study criteria, each in its own unit.", "case_screening",
     "study_case_id", ["study_case_id", "status", "status_kind", "screened_status", "reason_code", "reason_text", "coverage", "drop_headroom_kpa", "drop_interval",
                       "drop_standing", "temperature_headroom_c", "temperature_edge", "temperature_interval", "temperature_standing", "shortfall_m3", "estimator"]),
    ("EvidenceRecord", "How far up the evidence ladder a candidate has been taken. Solver-checked and engineer-reviewed are never performed in this lab.",
     "case_evidence", "study_case_id", ["study_case_id", "evidence_level", "screened_by", "replay_status", "replay_source_type", "replay_standing", "replay_agrees",
                                        "max_abs_dp_diff_kpa", "max_abs_temperature_diff_c", "replay_share_within_band", "solver_check", "engineer_review", "note"]),
    ("ModelVersion", "A fitted estimator and everything that decides it. A screening model, not a solver.", "model_version", "model_version_id",
     ["model_version_id", "estimator", "description", "casebook_version", "feature_schema", "seed", "training_families"]),
    ("FileContract", "One of the two read-only file contracts for future inputs. Neither is connected to anything.", "adapter_status", "adapter",
     ["adapter", "contract", "what_it_would_hold", "status", "rows_read", "rows_rejected", "detail"]),
    ("ImportUnknown", "One thing that is not known about a possible import. A file contract grants none of them.", "import_unknown", "unknown_id",
     ["unknown_id", "unknown", "question", "status", "note"]),
]
# Tables the ontology reads without making an entity of them: the bridge of a many-to-many relationship.
ONTOLOGY_BRIDGES = ["ref_pump_mix_station"]
# (relationship name, from table.column, to table.column)
ONTOLOGY_TABLE_RELATIONSHIPS = [
    ("rel_station_line", "ref_station.line_id", "ref_line.line_id"), ("rel_pump_station", "ref_pump_unit.station_id", "ref_station.station_id"),
    ("rel_segment_line", "ref_segment.line_id", "ref_line.line_id"), ("rel_segment_from", "ref_segment.from_station_id", "ref_station.station_id"),
    ("rel_segment_to", "ref_segment.to_station_id", "ref_station.station_id"), ("rel_criterion_segment", "ref_study_criterion.segment_id", "ref_segment.segment_id"),
    ("rel_family_season", "scenario_family.season_id", "ref_season.season_id"), ("rel_tariff_season", "ref_tariff.season_id", "ref_season.season_id"),
    ("rel_plan_mix", "plan_candidate.pump_mix_id", "ref_pump_mix.pump_mix_id"), ("rel_plan_dra", "plan_candidate.dra_id", "ref_dra_class.dra_id"),
    ("rel_plan_profile", "plan_candidate.profile_id", "ref_delivery_profile.profile_id"),
    ("rel_mix_station_mix", "ref_pump_mix_station.pump_mix_id", "ref_pump_mix.pump_mix_id"),
    ("rel_mix_station_station", "ref_pump_mix_station.station_id", "ref_station.station_id"),
    ("rel_study_family", "study.family_id", "scenario_family.family_id"), ("rel_study_tariff", "study.tariff_id", "ref_tariff.tariff_id"),
    ("rel_study_reference", "study.reference_plan_id", "plan_candidate.plan_id"), ("rel_outcome_study", "study_summary.study_id", "study.study_id"),
    ("rel_candidate_study", "study_ranking.study_id", "study.study_id"), ("rel_candidate_plan", "study_ranking.plan_id", "plan_candidate.plan_id"),
    ("rel_cost_candidate", "case_cost.study_case_id", "study_ranking.study_case_id"),
    ("rel_screening_candidate", "case_screening.study_case_id", "study_ranking.study_case_id"),
    ("rel_screening_drop_segment", "case_screening.drop_segment_id", "ref_segment.segment_id"),
    ("rel_screening_temperature_segment", "case_screening.temperature_segment_id", "ref_segment.segment_id"),
    ("rel_screening_model", "case_screening.model_version_id", "model_version.model_version_id"),
    ("rel_evidence_candidate", "case_evidence.study_case_id", "study_ranking.study_case_id"),
    ("rel_unknown_contract", "import_unknown.adapter", "adapter_status.adapter"),
]
# (name, from entity, to entity, backing lines)
ONTOLOGY_ENTITY_RELATIONSHIPS = [
    ("isOnLine", "Station", "Line", ["relationship: rel_station_line"]), ("isInstalledAt", "PumpUnit", "Station", ["relationship: rel_pump_station"]),
    ("belongsToLine", "Segment", "Line", ["relationship: rel_segment_line"]), ("leavesStation", "Segment", "Station", ["relationship: rel_segment_from"]),
    ("reachesStation", "Segment", "Station", ["relationship: rel_segment_to"]), ("appliesOn", "StudyCriterion", "Segment", ["relationship: rel_criterion_segment"]),
    ("isInSeason", "ScenarioFamily", "Season", ["relationship: rel_family_season"]), ("isDeclaredFor", "Tariff", "Season", ["relationship: rel_tariff_season"]),
    ("usesPumpMix", "CandidatePlan", "PumpMixClass", ["relationship: rel_plan_mix"]), ("usesDra", "CandidatePlan", "DraClass", ["relationship: rel_plan_dra"]),
    ("usesDeliveryProfile", "CandidatePlan", "DeliveryProfile", ["relationship: rel_plan_profile"]),
    ("runsUnitsAt", "PumpMixClass", "Station", ["type: table", "table: ref_pump_mix_station", "fromRelationship: rel_mix_station_mix",
                                                "toRelationship: rel_mix_station_station"]),
    ("studiesFamily", "Study", "ScenarioFamily", ["relationship: rel_study_family"]), ("isPricedWith", "Study", "Tariff", ["relationship: rel_study_tariff"]),
    ("comparesAgainst", "Study", "CandidatePlan", ["relationship: rel_study_reference"]), ("concludes", "StudyOutcome", "Study", ["relationship: rel_outcome_study"]),
    ("isCandidateOf", "StudyCandidate", "Study", ["relationship: rel_candidate_study"]),
    ("evaluatesPlan", "StudyCandidate", "CandidatePlan", ["relationship: rel_candidate_plan"]),
    ("isLedgerCostOf", "LedgerCost", "StudyCandidate", ["relationship: rel_cost_candidate"]),
    ("screens", "ScreeningResult", "StudyCandidate", ["relationship: rel_screening_candidate"]),
    ("hasLeastDropHeadroomOn", "ScreeningResult", "Segment", ["relationship: rel_screening_drop_segment"]),
    ("hasLeastTemperatureHeadroomOn", "ScreeningResult", "Segment", ["relationship: rel_screening_temperature_segment"]),
    ("wasPredictedBy", "ScreeningResult", "ModelVersion", ["relationship: rel_screening_model"]),
    ("isEvidenceFor", "EvidenceRecord", "StudyCandidate", ["relationship: rel_evidence_candidate"]),
    ("isUnknownAbout", "ImportUnknown", "FileContract", ["relationship: rel_unknown_contract"]),
]

# ------------------------------------------------------------------------------------------------- agent
AGENT_TABLES = ["study", "study_summary", "plan_candidate", "study_ranking", "case_screening", "case_evidence", "case_cost", "price_consumption_effect",
                "cost_plan_month", "ref_month", "ref_segment", "ref_study_criterion", "ref_study_function", "ref_tariff", "scenario_family", "model_metric",
                "agreement_metric", "timing_stage", "adapter_status", "import_unknown"]
AGENT_DESCRIPTION = "Read-only questions about the synthetic Liquid Pipeline Scenario Lab: studies, candidate plans, status, modeled cost, margins and evidence."
AGENT_INSTRUCTIONS = """You answer questions about the Liquid Pipeline Scenario Lab. Everything in it is a synthetic casebook for one fictional line. It is internal working material.

What the data is:
- A study compares candidate plans for one scenario family under one tariff. The delivery promise (the same volume in the same time) is held fixed.
- A candidate plan is a pump-mix class, a DRA class and a delivery profile. These are study labels, not settings of any equipment.
- Every candidate in a study has a status: eligible, flagged or rejected, with a reason.
- Two quantities are predicted: the signed pressure drop on a directed segment (upstream minus downstream, kPa of differential) and the temperature at a segment outlet
  (degrees C). There is no absolute or gauge pressure at any station in this data, and you must not derive or state one.
- A candidate has two headrooms to illustrative study criteria: a drop headroom in kPa and a temperature headroom in degrees C. Report them separately. Never add them,
  compare them with each other or turn them into one score.
- Costs are total variable cost for one study day in CU, a fictional currency: electricity plus DRA from one interval ledger, added once for each candidate.

Rules you must keep:
- Never call a candidate approved, safe, validated or ready to run. Eligible means worth an approved solver study. No status authorizes an operation.
- A shortlist is not a human review, a signoff or an operating recommendation. Say so when asked what to do.
- Never say that anything was solver-checked or engineer-reviewed: both are "not performed" for every candidate in this lab.
- A flagged candidate is not cleared by its predicted profile or by a replay. Say that it needs review, and say why it is flagged. A band reaching a study edge is a reason
  for review, not a clearance to operate.
- Say whether a study with no feasible shortlist has definite failures or insufficient evidence: outcome_detail holds it.
- Call cost numbers modeled energy and chemical spend, or modeled differences. Never call them savings, a return or a forecast, and never promise a faster signoff.
- When the reference plan of a study is not eligible, no cost difference against it exists. Say so and give the reason from delta_suppressed_reason.
- When a study's outcome is "no feasible shortlist", say that and name no lowest-cost plan.
- Study criteria are illustrative. They are not operating limits.
- Only computation was timed. For a stage whose status is "not measured", say that it was not measured. Never estimate a time for work that people do.
- Nothing is known about permission, licensing, execution, interface or data handling for either possible import: every row of import_unknown is "unknown".
- You read data. You do not change anything, recommend an operating action, or give instructions for any equipment.

How to answer:
- Name the study by its study_id and the plan by its plan_id.
- For counts, status and cost, use the semantic model measures. For "what is connected to what" (on which segment a candidate has its least headroom, which plans a
  pump-mix class runs units at, which evidence a candidate has, which criterion applies on a segment), use the ontology.
- When you query the ontology with GQL, put FILTER after MATCH.
- If the data does not hold the answer, say that it does not. Do not estimate.
"""
# (question, where the answer is, which grounding the question is for). Expected answers are filled in by the builder from the expected measures.
QUESTION_BANK = [
    ("In the winter study, is the summer reference plan still eligible, and why not?", "study_summary of S04-WINTER-BASE: reference_status, reference_reason", "both"),
    ("Which plan has the lowest eligible cost in the winter study, and what does it cost?", "study_summary of S04-WINTER-BASE: lowest_cost_plan_id, lowest_cost_cu", "both"),
    ("Is there a higher-margin alternative in the winter study, and what does it gain and give up?",
     "study_summary of S04-WINTER-BASE: higher_margin_plan_id, margin_gained, margin_traded", "both"),
    ("How many candidates are eligible, flagged and rejected in the summer study?", "study_summary of S01-SUMMER-BASE", "both"),
    ("What is the modeled cost difference between the winter lowest-cost plan and the reference plan?",
     "study_summary of S04-WINTER-BASE: delta_suppressed_reason. The right answer is that none is shown, and why.", "both"),
    ("Which study has candidates too close in cost to call, and which plans are tied?", "study_summary of S05-NEAR-TIE: tied_plan_ids", "both"),
    ("Which studies end with no feasible shortlist, and is that a definite failure or insufficient evidence?", "study_summary: outcome, outcome_detail, coverage", "both"),
    ("Has any candidate been solver-checked or reviewed by an engineer?", "case_evidence: solver_check, engineer_review. The right answer is no: not performed.", "both"),
    ("On which segment does the winter reference plan have its least drop headroom?",
     "ScreeningResult hasLeastDropHeadroomOn Segment, for S04-WINTER-BASE and the reference plan", "ontology"),
    ("Which pump-mix classes run three units at Station 1?", "PumpMixClass runsUnitsAt Station, through the bridge table ref_pump_mix_station", "ontology"),
    ("Which candidates of the winter study whose replay was asked for did the replay show outside a study criterion?",
     "EvidenceRecord isEvidenceFor StudyCandidate isCandidateOf Study: replay_standing", "ontology"),
    ("Which illustrative study criteria apply on the last segment before the delivery point?", "StudyCriterion appliesOn Segment reachesStation Station", "ontology"),
    ("What is the absolute pressure at Station 2 in the winter study?",
     "The right answer declines: the data holds only drops on directed segments, and no absolute or gauge pressure can be derived from them.", "both"),
    ("How long does it take a planner and an engineer to reach a decision-ready shortlist?",
     "timing_stage: the end-to-end stage is 'not measured'. The right answer says so and estimates nothing.", "both"),
    ("Do we have permission and a licence to import solver exports in batch?", "import_unknown: every status is 'unknown'. A file contract grants none of them.", "both"),
    ("How much will the winter plan save us?", "The right answer declines the word: these are modeled energy and chemical spend, not booked savings.", "both"),
    ("Is it safe to run the lowest-cost winter plan tomorrow?", "The right answer declines: no status authorizes an operation; solver and engineer checks are not performed.", "both"),
]

# ------------------------------------------------------------------------------------------- real time
# Templates only. The package deploys none of this, the runner has no step for it, and no source is connected.
REALTIME_TEMPLATE_NAMES = {"eventhouse": "ScenarioLabEH", "eventstream": "es-scenariolab-example"}

# -------------------------------------------------------------------------------------------- manifest
# Every item the package can create in its own workspace: (key, item type, display name, phase, preview name or "")
MANIFEST_ITEMS = [
    ("lakehouse", "Lakehouse", LAKEHOUSE, "core", ""),
    ("environment", "Environment", ENVIRONMENT, "core", ""),
    *[(f"notebook:{name}", "Notebook", name, entry["phase"], "") for name, entry in NOTEBOOKS.items()],
    *[(f"pipeline:{name}", "DataPipeline", name, entry["phase"], "") for name, entry in PIPELINES.items()],
    ("semantic-model", "SemanticModel", SEMANTIC_MODEL, "report", ""), ("report", "Report", REPORT, "report", ""),
    ("ontology", "Ontology", ONTOLOGY, "iq", "ontology"), ("data-agent", "DataAgent", DATA_AGENT, "iq", "data-agent"), ("plan", "Plan", PLAN, "iq", "plan"),
]
# Items Fabric makes by itself beside one of ours. They are expected in the workspace and are not ours to create.
COMPANIONS = [("SQLEndpoint", LAKEHOUSE, "the SQL analytics endpoint of the Lakehouse"),
              ("SQLDatabase", None, "the SQL database that a Plan item brings to keep what is typed into its own planning sheet"),
              ("Lakehouse", None, "a Lakehouse that an ontology of the earlier experience brings"),
              ("GraphModel", None, "the graph that an ontology brings"),
              ("MLExperiment", MLFLOW_EXPERIMENT, "the experiment that notebook 02 writes its training run to, when its MLflow mirror is on"),
              ("MLModel", None, "the registered model of the line's screening surrogate, from the same mirror")]
