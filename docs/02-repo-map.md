# Repository map

Internal working material.

```
fabric-pipeline-scenario-lab/
├── README.md
├── lab.py                         the one local entry point: run, story, verify, views, thermal, expected, clean
├── requirements.txt               numpy, with a floor
├── requirements.lock              the exact versions the author measured with
├── THIRD-PARTY-NOTICES.md         what the lab depends on, and under which licence
├── .gitattributes                 LF line ends on every checkout, so that a file is the same bytes on every computer
├── .gitignore                     out/ and .deploy/ stay out of a commit
├── config/
│   └── lab.json                   every assumption and the seed. Invented, all of it
├── scenario_lab/                  the library: laptop, tests and Fabric notebooks all use this one copy
│   ├── config.py  rng.py          configuration; a hash-based random source that is the same everywhere
│   ├── bundle.py                  where the three files that travel with the library are, and the digest that names a build of it
│   ├── casebook.py  physics.py    scenario families and cases; the stand-in generator (NOT a solver)
│   ├── ledger.py  accounting.py   the interval ledger of m3, kWh and litres; the one pricing path to CU
│   ├── features.py  models.py     model inputs; baseline, ridge surrogate, error band
│   ├── screening.py  ranking.py   status, reason and the two headrooms; ranking, ties, margin gained and traded
│   ├── evidence.py  adapters.py   the evidence ladder; two read-only file contracts and their unknowns
│   ├── contracts.py  store.py     every table, with grain, units, orientation and evidence class; CSV and Delta stores
│   ├── tables.py                  arrays laid out as table columns and read back; the timer of the timing stages
│   ├── job_casebook.py  job_train.py  job_screen.py  jobs.py     the three jobs, each as four named steps
│   ├── notebook.py  tracking.py   text tables for a notebook cell; the optional mirror of a training to MLflow
│   ├── thermal.py                 the optional thermal illustration, on invented observations read from disk
│   ├── verify.py  views.py        measures and their comparison; the three local views and the review packets
│   ├── lineview.py                what the line view draws: classes point by point, units, what carries no class
│   └── assets/                    the views' page bodies, one style, the shared script and the line view's drawing code
├── data/fixtures/                 INVENTED files: two exercise the file contracts, one feeds the thermal illustration
├── tests/
│   ├── test_lab.py                the lab
│   └── test_fabric_package.py     the package, the runner and the documents, offline
├── fabric/                        the Fabric package. Generated, except expected-measures.json. NOT EXECUTED
│   ├── manifest.json              every item the package can create, the hash of every generated file, and the templates it does not deploy
│   ├── parameters.template.json   the settings of a deployment, explained
│   ├── expected-measures.json     the measures of a local run of config/lab.json, and of the thermal illustration
│   ├── lakehouse/                 tables.json, create_tables.sql: grain, keys, types, units, orientation, evidence class
│   ├── environment/               the library as a wheel, and environment.json: its name, hash and digest
│   ├── notebooks/                 01, 02, 03, 90; optional 10. A few readable cells each: steps of the library
│   ├── pipelines/                 pl_scenario_lab_batch, pl_thermal_illustration
│   ├── powerbi/                   ScenarioLab.pbip, ScenarioLab.SemanticModel (TMDL), ScenarioLab.Report (PBIR, six pages)
│   ├── ontology/                  ontology.json (summary) and definition/ (TMDL)
│   ├── data-agent/                instructions, agent.json, the question bank
│   └── realtime/                  DISABLED templates and a note. Not deployed; no source is connected
├── tools/
│   ├── deploy.py                  the deployment runner
│   ├── deployer/                  its engine, adapters, steps, offline stand-in, command line
│   ├── fabric_spec.py             names, model, report, ontology and agent, written once
│   ├── build_fabric.py            writes fabric/ from the contracts, the library and fabric_spec.py
│   ├── build_docs.py              writes docs/11-data-dictionary.md from the contracts
│   ├── package_check.py           offline preflight of fabric/
│   ├── check_python_floor.py      keeps the code readable by Python 3.10 and 3.11
│   ├── make_fixtures.py           writes data/fixtures
│   └── read_item_definition.py    saves what Fabric holds for one item; reads only
└── docs/                          00 quick start · 01 architecture · 02 this map · 03 local workshop
                                   04 technical architecture · 05 the line view
                                   10 presenter script · 11 data dictionary · 12 business brief
                                   15 deployment runner
                                   20 verification · 21 reset and teardown · 22 limitations and evidence
                                   23 pilot handoff · 24 integration points not verified · 25 validation log
                                   30 to 34 manual installation · 35 the thermal illustration by hand
                                   37 the disabled event templates
```

Not in the repository, and ignored by git: `out/` (what a local run writes) and `.deploy/` (what the runner writes).

## What a local run writes

```
out/
├── tables/        one CSV file for each table of the data dictionary
├── files/         the fitted model version and the step timings
├── views/         planner.html, engineering.html, line.html: single files, no network
└── exports/       for each study: review-packet-<study>.md, shortlist-<study>.csv, exclusions-<study>.csv
```

## What to change, and what then to run

| You change | Then run |
|---|---|
| `config/lab.json` | `python lab.py run`, `python lab.py thermal`, `python lab.py expected`, `python tools/build_fabric.py` |
| Anything under `scenario_lab/` | The same four, then the tests |
| Only a page of the views (`scenario_lab/assets/`) | `python lab.py views`, then the tests. The wheel does not carry the pages, so the package does not change |
| `tools/fabric_spec.py` (a measure, a report page, an entity) | `python tools/build_fabric.py`, then `python tools/package_check.py` |
| A file under `fabric/` by hand | Do not. The package check refuses it; change its source and build |
| `scenario_lab/contracts.py` | All of the above, and `python tools/build_docs.py` |
| The thermal settings of the configuration | `python tools/make_fixtures.py` first: the invented observations are made from them |

The order matters once: `thermal` and `expected` before `build_fabric`, because the wheel carries the expected
measures of both, and every notebook names the digest of the wheel's content.
