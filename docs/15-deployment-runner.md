# The deployment runner

Internal working material. `python tools/deploy.py` installs the lab in a Fabric workspace of its own, or rehearses
that on your computer. It uses the Python standard library, the Azure CLI's sign-in and the Fabric REST API.

**Cloud installation and verification: not executed.** The runner has been rehearsed offline and has never been
pointed at a tenant by the author. Being able to rehearse it is not an authorization to connect it to one: running
it without `--offline` is a decision for whoever owns the tenant, and only the synthetic casebook may go there. It
has been run on Linux only; on Windows, use WSL (`docs/22-limitations-and-evidence.md`).

## The five verbs

| Verb | Does | Changes |
|---|---|---|
| `preflight` | Checks the package on this computer, the sign-in, and lists the capacities you can use | Nothing |
| `plan` | Shows every step and what the runner would do. `--new` starts a deployment | Writes the deployment's settings and the plan under `.deploy/` |
| `apply --approve DIGEST` | Runs the plan that was shown, in order, and stops at the first step that needs you, fails, or is still running | The workspace |
| `status` | What the checkpoint says. The cloud is not asked | Nothing |
| `reset-preview` | Lists what a teardown would remove. Removes nothing | Nothing |

## How a deployment goes

1. `plan --new --capacity NAME` picks a suffix of three characters, writes `.deploy/<suffix>/demo.env`, looks at
   everything, and prints the plan with its digest.
2. You read the plan. Each step says one of:

   | Word | Meaning |
   |---|---|
   | `done` | It is there. The runner looked. |
   | `will run` | The runner does it, and says what it changes. |
   | `YOUR STEP` | Only you can do it. The runner says what, and waits for `--confirm STEP`. |
   | `needs approval` | It waits for an opt-in: a preview, or the thermal illustration. |
   | `optional, yours` | Yours, when you want it. Never stops an apply. |
   | `BLOCKED` | It cannot go on until something is fixed. The runner says what. |
   | `NOT CHECKED` | The runner could not look. It goes on; the step that depends on it says so if it fails. |
   | `DRIFT, will be redone` | It was complete and is no longer what the package says. A new approval is needed. |

3. `apply --approve DIGEST` runs exactly that plan. If anything that the approval covers has changed since (the
   signed-in user, the capacity, an option, a file of the package, the runner's own code), it refuses and says
   what differs.
4. It ends with `demo-ready` (everything in place and notebook 90 passed), `provisioned` (in place, not verified),
   or the reason it stopped. The last line is always the line to run next.

Run the same `apply` again after any stop. It looks first and continues where it stopped.

## Exit codes

`0` done · `1` a step failed · `2` refused, nothing changed · `3` a step waits for you · `4` something is still
running in Fabric · `130` interrupted.

## What it creates

One workspace, `PipelineScenarioLab-<suffix>`, and inside it only the items of `fabric/manifest.json`:

| Phase | Items |
|---|---|
| 1, core | Lakehouse `ScenarioLabLH`; environment `ScenarioLabEnv`, with the lab's library published in it as a wheel; notebooks `01_ingest_casebook`, `02_train_evaluate`, `03_screen_shortlist`, `90_verify_install`, each attached to the environment; pipeline `pl_scenario_lab_batch` |
| 2, report | Semantic model `Scenario Lab` (Direct Lake); report `Scenario Lab` |
| 3, Fabric IQ, each behind its own `--allow-preview` | Ontology `ScenarioLabOntology`; data agent `ScenarioLabAgent`; Plan item `ScenarioLabPlan` |
| 4, behind `--enable-thermal-illustration` | Notebook `10_thermal_illustration`; pipeline `pl_thermal_illustration`. Run once, it stages the file of invented observations in the Lakehouse Files and writes four `thermal_*` tables |

Fabric makes a few items by itself beside these: the SQL analytics endpoint of the Lakehouse, a graph beside the
ontology, a SQL database beside the Plan item. And the training notebook's MLflow mirror makes two when it runs:
the experiment `ScenarioLabTraining` and the registered model `ScenarioLabSurrogate-L-01`. `reset-preview` lists
all of them as such.

## The three steps that wait for Fabric

| Step | What the runner does | What it checks before it says `done` | If Fabric answers differently |
|---|---|---|---|
| `p1.environment` | Creates the environment, sends it `fabric/environment/scenario_lab-<version>-py3-none-any.whl` as a custom library, publishes, and waits. Allow some minutes | The publish state is `Success` **and** that wheel, and no other build of the library, is among the published libraries. The state alone proves nothing about what is in the environment, so the libraries are read as well | By hand: `docs/30-manual-core.md`, section 3. Then `--confirm p1.environment` |
| `p2.sql-sync` | Asks the SQL analytics endpoint to sync its metadata now | The endpoint's own answer lists every table the semantic model reads, each synced without an error | Refresh in the endpoint's page; then `--confirm p2.sql-sync` |
| `p2.model-refresh` | Asks Power BI for one refresh of the semantic model and waits for it | The refresh history's newest entry is this refresh and says `Completed` | Refresh now on the model; then `--confirm p2.model-refresh` |

The first makes the notebooks readable: they import a package, and hold nothing encoded. The other two close a gap
that version 2.1.0 left to a person: a model made before the endpoint lists the tables can fail or show nothing, and a
Direct Lake model that was never refreshed can show empty visuals.

For the refresh the runner asks the Azure CLI for a second token, for Power BI. It goes to the Power BI API and
nowhere else, and like every token it is never printed and never stored. It is the runner's only call outside the
Fabric API and OneLake.

A foreign build of the library in the environment blocks: the runner names the file and removes nothing.

It creates **no Eventhouse, no KQL database and no eventstream**, and connects no source. The files under
`fabric/realtime/` are disabled templates that the manifest lists under `templates_not_deployed`; no step reads
them, and there is no option that would (`docs/37-event-templates-disabled.md`).

## What it never does

- It **deletes nothing**. There is no delete call in its code.
- It **changes no tenant setting** and reads none. For a preview it lists the settings and waits for you.
- It **creates, resizes, pauses or resumes no capacity**. You name an existing one.
- It **stores no secret**. Tokens come from the Azure CLI, live in memory, and are taken out of every line before
  it is printed or written. No connection string exists anywhere in the package: no notebook reaches a service, a
  stream or the network.
- It **connects no source and deploys no stream**.
- It does not **call a step complete because a command returned**. After acting, it looks again.
- It does not **start a job twice**. Before it asks Fabric to run a notebook or a pipeline it writes its intent
  down; if an apply is cut off between the request and the answer, the next apply stops and asks you which run it
  was (`--adopt-job STEP=JOB`) or whether there was none (`--resubmit STEP`).
- It does not **continue a deployment made with another repository**, and it never mixes a rehearsal with a real
  deployment.

## Options

| Option | Use |
|---|---|
| `--new` | Start a new deployment |
| `--deployment SUFFIX` | Work on a deployment other than the current one |
| `--capacity NAME` | The existing capacity for the workspace |
| `--allow-preview ontology\|data-agent\|plan` | One preview each; repeat for more |
| `--enable-thermal-illustration` | The optional thermal illustration, on invented observations |
| `--up-to preflight\|core\|report\|iq\|thermal` | Stop after a phase |
| `--confirm STEP` | You did a step by hand |
| `--adopt-job STEP=JOB`, `--resubmit STEP` | After an apply was cut off while starting a job |
| `--offline` | Rehearse against a stand-in workspace on this computer |
| `--save-profile` | Remember the capacity for the next `--new` |
| `--no-input` | Accepted for unattended use. The runner never asks a question anyway |

Give `plan` and `apply` the same options: the approval covers them.

## Files under `.deploy/` (never committed)

| File | Holds |
|---|---|
| `current` | The suffix of the current deployment |
| `<suffix>/demo.env` | The deployment's settings. No secret |
| `<suffix>/state.json` | The checkpoint: what each step did, with evidence; what is under way |
| `<suffix>/plans/<digest>.json` | What each plan covered, so a refusal can say what differs |
| `<suffix>/apply.lock` | One apply at a time |
| `<suffix>/offline-world.json`, `offline-lakehouse/` | A rehearsal's stand-in workspace |
| `profiles/default.json` | The remembered capacity |

## When it stops

| It says | Do |
|---|---|
| `REFUSED: The plan is now … and you approved …` | Something changed. Run `plan` again, read it, approve the new digest. |
| `BLOCKED pre.package` | A generated file was changed by hand, or the expected measures are not for this configuration. `python tools/package_check.py`, then `python tools/build_fabric.py`. |
| `BLOCKED pre.capacity` | Name a capacity: `plan --capacity NAME`. The message lists the ones you can use. |
| `BLOCKED p1.workspace … did not let you create the workspace` | You need the tenant's permission to create workspaces and the contributor role on the capacity. |
| `BLOCKED p1.gate … Verification did not pass` | The message lists what notebook 90 found. If you changed the configuration, that is expected: the expected measures apply to the shipped one only. |
| `BLOCKED p3.tenant-settings` | Turn the listed settings on (or ask an administrator), wait a few minutes, then add `--confirm p3.tenant-settings`. |
| `waiting …` (exit 4) | A job or an operation is still running. Run the same apply again in a few minutes. |
| `BLOCKED p4.gate … do not carry the label` | The thermal tables hold a row without the label of invented observations. Only the invented file of the package belongs there: `docs/35-manual-thermal-illustration.md`. |
| `FAILED …` with a message from the Fabric API | Read it. For the report, the ontology, the data agent and the Plan item, the manual guides (`docs/31` to `34`) are the fallback, and `docs/23-pilot-handoff.md` says what to keep for each finding. |
