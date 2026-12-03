# Integration points that are not verified

Internal working material. Places where this lab would meet something outside itself. For each: what the lab does
today, what it assumes, and what nobody has checked. Nothing here is a claim of compatibility, and nothing here is
connected.

| Integration point | Today | Assumed | Not verified |
|---|---|---|---|
| **A reference tool's export** (precomputed simulations) | A read-only file contract of the lab's own, `scenario-lab-reference-export/2`. Path empty; status `unavailable` | That results can be laid out as one row for each study, plan, interval and directed segment: a signed drop (upstream minus downstream, kPa of differential) and an outlet temperature (°C) | Any real export format. The contract was written against none and tested with invented fixtures only. Its five unknowns (permission, licensing, execution, interface, data handling) are all open |
| **An existing single-line model's predictions** | A second, separate file contract, `scenario-lab-model-predictions/2`. Path empty; status `unavailable`. Supplied predictions could be compared and could only be flagged, never made eligible | That such a model can write its predictions in that layout | The model's schema, weights, accuracy, or whether it transfers to another line. None is assumed. The same five unknowns, all open |
| **Field observations for thermal calibration** | Only the invented observations of the optional illustration, read from a file in this repository | Nothing | Any observation source: sensor placement, time base, quality codes, sampling, gaps. The illustration is not a design for reading one |
| **Historical or live station data** | **Nothing.** No stream is deployed and no source is connected. Three disabled templates under `fabric/realtime/` show where an event schema and a destination mapping would sit; the runner has no step for them | Nothing | Any historian, connector, tag naming, time zone or sampling rate. `docs/37-event-templates-disabled.md` lists what would have to be decided first |
| **An enterprise data platform outside Fabric** (another Spark and Delta platform, another catalog) | Tables are Delta in OneLake. The library is an ordinary wheel that needs numpy; its Spark store uses the documented PySpark and Delta calls and one folder for small files, which can be set. The tables of the line, its stations and its segments carry a `line_id` | That another engine can read Delta tables in place, that a wheel installs there, and that the store's few calls behave the same | Any such engine, catalog or store. **The library has run on a laptop only**: not on Fabric yet, and on no other platform. "Portable by design" is all that can be said. Reading the lab's tables from another catalog, or that platform's tables from Fabric, would each be a connection with its own approval and its own preview status to check |
| **A tracking server and a model registry** | The training notebook mirrors one run and one registered model for the line to the workspace's MLflow. Nothing reads it back | That the same standard calls would write to another MLflow server | Any registry but the workspace's own. And that one **was not executed** either: the mirror ran against a recorder |
| **An agent platform outside Fabric** | Nothing was connected. The data agent is an opt-in preview, read-only. **Publishing it also makes it reachable from outside Fabric:** Microsoft documents that a published data agent answers as a Model Context Protocol (MCP) server at an address of its own, to a caller that holds a Fabric token and permission on the workspace and the agent | That such a caller gets the same read-only answers | No outside client or agent was connected, and the package uses and records no such address. Microsoft's pages warn that answers given to an outside client may leave Fabric's compliance boundary or region. Connecting one is a new decision (`docs/33`) |
| **Asset, maintenance or GIS systems** | Nothing. The ontology has entity types for line, station, pump unit and directed segment with ordinal identifiers | That real identifiers could be bound to those entity types later | Any such system. No schema of one was read. A planned unavailability is a study input here, not a prediction about an asset |
| **Tariff and price sources** | Three synthetic tariffs and one DRA price in `config/lab.json` | That a real tariff can be written as a price for each interval of the window | Demand charges, tiers, riders, contracts. All outside the cost model |
| **The Plan item's writeback** | The Plan item would write to its own SQL database | That planning inputs stay there | Nothing reads a writeback into screening, and nothing was built to |
| **Identity and access** | The runner would act as the signed-in user through the Azure CLI | That this user may create a workspace on the named capacity | Service principals, managed identities, row-level security, sharing. None was configured |
| **Sensitivity labels, data loss prevention, tenant policies** | None applied | That a workspace of synthetic data needs none | Any tenant's policies. They may refuse or change what the runner creates |

## Prerequisites are checks, not entitlements

For an authorized installation. The runner checks what it can see and says so. It cannot see, and does not claim,
that you have:

| Needed for | What | How it is checked |
|---|---|---|
| Everything | A decision by the tenant's owner that this internal material may be installed there | Not checked by any tool. It is yours to have |
| Everything | A Fabric capacity (an F SKU, a trial, or a Premium capacity) that is Active | `pre.capacity` reads the capacities you can see |
| Everything | Permission to create workspaces, and the contributor role on the capacity | Not readable beforehand. `p1.workspace` reports a refusal in words |
| Notebooks | A Spark runtime with Python 3.10 or later and numpy 1.26 or later; an environment that may hold a custom library | The library was run on Python 3.11 with numpy 1.26. The runtime itself is not checked. `p1.environment` reports a refusal in words |
| The refresh of the semantic model | The Power BI REST API reachable for your user | `p2.model-refresh` reports a refusal in words and says how to refresh by hand |
| The MLflow mirror | Nothing you must have: if the session has no MLflow, or the workspace refuses, the notebook writes the reason and goes on | Notebook 90 reports the mirror's state |
| The report | A Power BI licence that lets you view content in the workspace | Not checked |
| Ontology, data agent, Plan | Preview features turned on in tenant settings; for the agent, Copilot and Azure OpenAI settings | Not readable by the runner. It lists them and waits for your confirmation |
| Plan | A capacity that supports XMLA endpoints, in a region where the Plan item exists | Not checked. The runner keeps no list of regions: version 2.0.0 had one and it was stale. Where the item cannot be created, `p3.plan` reports what Fabric answered |
| The thermal illustration | Nothing beyond phase 1. Notebook 10 installs no package of its own and reaches no network: the invented file travels in the wheel | Checked offline: the package check refuses a notebook that imports a network or service module |

Preview features change. What the runner would send for the ontology, the data agent and the Plan item is what
Microsoft's samples and reference showed on 1 December 2026; for the environment, the endpoint sync and the model
refresh, what they showed on 2 December 2026.
