# Liquid Pipeline Scenario Lab: one-page brief

*Internal working material. Synthetic casebook, one fictional line.*

**The question.** Can a good summer plan still work in winter?

**Why it is asked.** One steady-state case can be quick to run. The bottleneck is the number of comparable
options: each season, tariff and load has its own candidate plans, and engineering study time is scarce. A screen
in front of the study does not make one run faster. It shortens the list, and says why each candidate is on it or
off it.

**The fixed promise.** The same volume in the same time: 48,000 m³ in 24 hours, held fixed in every comparison. A
plan that does not deliver it is rejected, and is never costed as if it had.

**The same-season baseline.** A cost difference is shown only against the commercial reference plan of the same
season, and only when that plan is itself eligible. Here the summer reference plan is **rejected in winter**, so
the winter cards show no difference against it.

**The cost and margin trade-off.** Each study prices 72 comparable plans once, from one ledger, and screens them.
In winter the cheapest eligible plan costs 21,221 CU for the day. A higher-margin alternative costs 886 CU more:
less electricity, more DRA, more drop headroom, a little less temperature headroom. The lab names what is gained
and what is traded, each in its own unit, and leaves the choice to people.

> "This is modeled energy and chemical spend, not booked savings."

**The cases worth a solver check.** 648 candidates in nine studies; 37 put forward. A review packet for each study
holds the shortlist, the exclusions and their reasons, the assumptions, the evidence and open questions. Which
cases to check, with which approved solver and against which criteria, is a qualified engineer's choice.

**Why trust it, as far as it goes.**

- It says how wrong it is, on scenarios it never saw, in the unit of each quantity, and names where it is weakest.
- A prediction alone clears nothing. A band reaching a study edge is a reason for review, not a clearance to
  operate.
- Outside what it was trained on it ranks nothing, and says the evidence is insufficient.
- Every case carries its evidence. **Solver-checked and engineer-reviewed are "not performed"**, on every page.
- Only computation was timed. The time people need was not observed and is not estimated.

**What it is not.** Not a solver. Not a review, a signoff or an operating recommendation: no status authorizes an
operation, and nothing connects to equipment, a live source or a stream. Not a savings case: capital is outside
the comparison, and nothing here speaks of a return or of a faster signoff. Not validated against any measurement:
there is no field data in it.

**On Microsoft Fabric.** Notebooks and a pipeline over a Lakehouse, a Direct Lake semantic model, and a report
with an executive comparison and an engineering drill-through; optionally an ontology, a read-only data agent and
a Plan item. *Authored and rehearsed offline. Not executed in any tenant.*

**The pilot decision.** A pilot, not a purchase. Planning selects comparable studies. Finance confirms the cost
basis. A qualified engineer chooses the cases, the approved solver and the evaluation criteria. Compare, against
the same manual or reference workflow: cases evaluated, shortlist agreement, false-feasible cases, modeled cost
differences and elapsed time, with time to a shortlist and time to an eventual signoff kept separate. Real data,
solver studies and cloud work each need their own approval, and the build stays internal until they have it.
