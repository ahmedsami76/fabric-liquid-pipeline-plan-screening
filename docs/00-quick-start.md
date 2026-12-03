# Quick start

Internal working material. Two paths run on a laptop with no network, and each ends with something you can look
at. The third installs the package in a Fabric tenant: it is written down and **has not been executed**, and
running it is a decision for whoever owns the tenant.

## 1. On a laptop, no network (2 minutes)

You need Python 3.10 or later and numpy.

```bash
python -m pip install -r requirements.txt      # numpy, nothing else
python lab.py run
python lab.py story
```

`run` prints three lines for its three jobs, says where the three views and the review packets are, and ends with
`Verified`. Open `out/views/planner.html`, then `out/views/engineering.html`, then `out/views/line.html`, which
draws the line itself with one plan under two studies (`docs/05-line-view.md`). All three are single files that
need no connection. `out/exports/` holds one review packet for each study: shortlist, exclusions, assumptions,
evidence and open questions.

No pip either? See "Offline staging" in `docs/03-local-workshop.md`.

The optional thermal illustration is not part of `run`. To add it to the engineering view:

```bash
python lab.py thermal      # reads data/fixtures/invented_offline_observations.csv; invented, not field data
```

## 2. Rehearse the installation on a laptop, no network (2 minutes)

```bash
python tools/deploy.py preflight --offline
python tools/deploy.py plan --new --offline
```

`plan` prints a table of every step and, as its last line, the `apply` command with the plan's digest. Run that
line. The notebooks' own cells run on your computer against a stand-in for Spark, notebook 90 verifies the tables,
and the runner ends with `demo-ready` and a reminder that this was a rehearsal.

To rehearse the previews and the optional thermal illustration as well, add the options to `plan` and to `apply`
alike:

```bash
python tools/deploy.py plan --offline --allow-preview ontology --allow-preview data-agent --allow-preview plan --enable-thermal-illustration
```

A rehearsal proves the runner's logic, the package's consistency and the notebooks' code. It proves nothing about
Fabric, and it is not an authorization to install anything anywhere.

## 3. Install in Fabric: written down, not executed

**Stop here unless this has been decided.** The build and its outputs are internal. Installing them in a tenant
needs the agreement of whoever owns that tenant, and only synthetic data may go there. Nothing in this path has
been executed by the author; `docs/23-pilot-handoff.md` says what to watch for on a first run.

You would need: the Azure CLI, signed in (`az login`); an existing Fabric capacity on which you may create
workspaces; permission to create workspaces in the tenant.

```bash
python tools/deploy.py preflight                       # lists the capacities you can use
python tools/deploy.py plan --new --capacity NAME      # shows the plan; changes nothing
python tools/deploy.py apply --approve DIGEST          # the line that plan printed
```

The core plan creates one workspace named `PipelineScenarioLab-<suffix>` and, inside it, a Lakehouse, an
environment that holds the lab's library as a wheel, four notebooks attached to it, one pipeline, a semantic model
and a report. It runs the pipeline once and then notebook 90, which compares the tables with the expected measures.
When that passes the runner says `demo-ready` and prints the workspace's address.

Three of its steps wait for Fabric, and each has a way by hand if Fabric answers differently than documented:

| Step | What it waits for | By hand, then `--confirm STEP` |
|---|---|---|
| `p1.environment` | Fabric publishing the environment with the wheel. Some minutes | `docs/30-manual-core.md`, section 3 |
| `p2.sql-sync` | The SQL analytics endpoint listing the tables the batch wrote | Refresh in the endpoint's own page |
| `p2.model-refresh` | One refresh of the semantic model, so that it points at the tables as they are | Refresh now, on the semantic model |

The training notebook also mirrors its run to MLflow in the workspace: one experiment, `ScenarioLabTraining`, and
one registered model, `ScenarioLabSurrogate-L-01`. That is a mirror for people who look for models there. The
batch does not depend on it, and notebook 90 says whether it was recorded.

A session that installs an environment's library starts more slowly than a bare one: Microsoft's documentation, as
read on 2 December 2026, speaks of half a minute to a few minutes more. Allow for it when you run a notebook live.

Whatever the runner prints ends with the line to run next. If it stops, read the last lines, do what they say, and
run the line it gives you.

### The parts you opt in to

| Option, on `plan` and on `apply` | Adds | Needs first |
|---|---|---|
| `--allow-preview ontology` | The ontology `ScenarioLabOntology`, bound to the Lakehouse | Two tenant settings, listed by the runner |
| `--allow-preview data-agent` | The read-only data agent `ScenarioLabAgent`, published | Tenant settings for data agents and Copilot |
| `--allow-preview plan` | The Plan item `ScenarioLabPlan`; its sheet is built by hand the first time | Tenant settings for Plan; a capacity that supports XMLA endpoints |
| `--enable-thermal-illustration` | Notebook 10 and its pipeline, run once on the file of invented observations | Nothing more |

The runner does not read or change tenant settings. With a preview allowed, it stops once, lists the settings, and
waits for `--confirm p3.tenant-settings`.

There is no option for an Eventhouse, an eventstream or a source. No stream is needed for the workshop, and none is
deployed: `docs/37-event-templates-disabled.md`.

## By hand instead

`docs/30-manual-core.md` and the guides after it do the same in the portal, step by step.
