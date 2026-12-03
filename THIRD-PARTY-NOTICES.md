# Third-party notices

The lab's own code depends on one package.

| Package | Version measured with | Licence | Used by | Needed for |
|---|---|---|---|---|
| Python standard library | 3.13.18 and 3.11.18 | PSF License | everything | everything |
| numpy | 2.5.3 and 1.26.4 | BSD 3-Clause | `scenario_lab/` | the lab |
| MLflow | whatever the Fabric session has; never installed or imported by the lab | Apache 2.0 | called by the last cell of notebook `02`, through `scenario_lab/tracking.py`, which is handed the module | an optional mirror of the training; nothing reads it back |

Nothing else is imported by the lab, the runner or the tests. `requirements.txt` names the floor and
`requirements.lock` the exact versions measured with.

- The runner uses the Azure CLI as a program that is already installed on the workstation; it does not import it,
  and an offline rehearsal does not start it.
- The three local views are single HTML files with no external script, font or style. The line view draws in three
  dimensions with a small projection of its own, written for this lab: no graphics library is used or included.
- No notebook installs a package or reaches the network. Version 1 pinned two client packages for a playback
  notebook; that notebook and both pins are gone.
- Inside Fabric, the notebooks would use what the runtime provides (PySpark). That is part of the Fabric runtime,
  not of this repository.

Check the licences against the packages' own distributions before you redistribute: this table is the author's
reading on 2 December 2026, not legal advice.

This repository is internal working material. Its own licence is for its owner to set; none is asserted here.
