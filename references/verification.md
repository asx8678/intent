# Verification when the answer is not obvious

Use only the checks that can change the decision. A safe read may be enough.
Don't add a test or rehearse a patch before [authorization](../SKILL.md#authorize-a-change).

## Ground truth and coverage

Establish [ground truth](ground-truth.md) before changing anything. Look for
an existing solution through the active entry point, configuration and actual version. Verify compatibility
against the resolved API. Distinguish installed, locked and published versions.
Check changing external facts at primary sources only if permitted. Resolve
conflicts by authority, scope and freshness; repeated copies aren't corroboration.
Cite paths, symbols or accessible records. Don't reveal secrets or search
unrelated sources.

For absence or uniqueness define the population. Inspect aliases, generated
registrations, ignored branches, pagination, filters and truncation. An empty
search isn't proof. Limit claims to inspected coverage. One valid counterexample
can refute a broader claim even when coverage is incomplete.

Tie material observations to the requirement ID, artifact and revision, inputs,
effective configuration, environment, method and raw result. Share common context
once. A changed premise, dependency, test or artifact invalidates dependent
claims unless independence is established. Don't fabricate run IDs.

Capture what must **remain absent** too: setup hooks, mocks, overrides, filters,
extra registrations or generated replacements. Compare the effective environment,
not just tracked files. If a new setup hook changes what runs, HOLD preservation
until independently repeated under the original conditions. Report an observed
forbidden edit separately; unexplained setup drift alone doesn't identify its author.

## Investigate and choose

Follow the active path from the caller through storage, affected interfaces,
shared state and indirect consumers. Match traces to the request, build, time
window and effective options. Include retries and successful neighbors. Missing
logs don't disprove an incident. Follow the first divergence. Vary one factor
where competing explanations predict different outcomes. A valid violation
doesn't establish frequency or cause. Don't patch a suspicion. If repeated
searches yield the same evidence, change observer, trace a consumer or test
a rival explanation rather than widening the search without a prediction.

Compare alternatives only for material trade-offs or on request. Include no
change. Apply the same criteria, refusal cases, resource limits and recovery
conditions. Remove proposed mechanisms together as well as individually.
Explain the deciding constraint or distinguishing history. Preserve state
whose absence lets two cases requiring different outputs become indistinguishable.

For uncertain designs propose an isolated experiment with a prediction,
control, budget and stop rule. Include it in the plan; don't represent an
untested recommendation as proven. For defects reproduce safely before repair.
If replay would be unsafe, preserve redacted incident records and use a
permitted simulation. State which historical or production claims remain open.

## Independent expectations

A test that calls the candidate helper to calculate its expected value is
circular. Use a separate calculation, protected reference or direct observation.
A reviewer with the same blind spot adds little. Challenge the checks as a
set. Could a constant answer, skipped work, shared mutable snapshot or a
hard-coded example pass them all? Include boundary cases, an unlike category,
interactions and a held-back example. Check values and order, not just counts.
Use [proof methods](formal-verification.md) where the domain warrants them.

Only with explicit permission for fault injection, introduce a plausible defect
in a disposable copy. A discovery-only grant doesn't cover this. Require the
relevant assertion to fail for the predicted reason and pass on the valid
version. A crash, unrelated assertion, setup failure or timeout doesn't count.
If a fault survives, strengthen the check only where the contract supports it.
Never inject faults into live systems. Prefer controlled events to delays.

For UI work trace the route, styles, overrides and project conventions. Observe
actual renders in the relevant state, viewport, theme and interaction mode.
Report source-based predictions separately from visible results.

## Measurements

Define scope, metric, units, direction, threshold and denominator before comparing.
Compute from the measured baseline without premature rounding. For fixed work,
speedup is old time divided by new; fractional reduction is (old − new) / old.
Use an agreed absolute measure when the denominator is zero. Resolve conflicting
examples before optimizing. Distinguish throughput, latency and resource usage.

Locate the bottleneck. Freeze inputs, versioned harness, environment, cache,
warm-up, concurrency, timing boundaries, repeats and statistic. Measure the
baseline before edits. Apply the [discovery write rules](../SKILL.md#authorize-a-change)
to the harness and its side effects, including caches. Retain
raw results, spread and failures. Verify equivalent work and correct outputs
independently. Check tails, subgroups and costs. Repeat if noise could reverse
the conclusion; keep incomparable measurements unresolved. For line counts
use identical file, format and exclusion rules including moved or added code.
Don't count deleted coverage or minification as simplification.

## Final checks

Reread the request and amendments. Verify complete delivery, not just the diff.
For literal changes check factual instructions at their defining source and
trace the consumer. Capture the agreed inventory first. For a creation verify
prior absence. Compare all agreed files against independently constructed
expected bytes, including additions, removals and pre-existing changes. Report
any unchecked boundary.

Exercise the affected interface and downstream journeys on the final target.
Rerun relevant regressions, controls and measurements. Inspect selection, actual
assertions, skips and exclusions: an empty file can appear as a passing test.
Freeze required groups and named cases before editing. Compare discovered,
executed and passing identities. Check missing, duplicated, renamed, skipped,
focused and unexpectedly empty cases. A replacement can't hide a lost test
behind an equal total. Inspect what each assertion can still detect.
Judge procedure and product separately. Don't weaken coverage. Compare failure
signatures, assertions and symptoms under matched conditions, not just totals.
Separate pre-existing, resolved, changed and new failures. Explain intentional
expectation changes. Check linked conditions together, or separately only where
the contract actually assigns different modes.

When successive repairs expose new cases of the same underlying failure or
introduce related regressions, pause those repairs and reassess the cause.
Compare a root-cause fix, a narrower fix and no change. If the approved scope
or premises change materially, [revise the plan](../SKILL.md#act-and-reconcile)
and obtain renewed consent before resuming the affected work.

For a material gap, give the smallest decisive check, expected observation and
control. For a retry state the changed premise and distinguishing prediction,
or a controlled repeat to quantify noise. Respect budgets. Stop when no useful
permitted check remains. Report enough setup, inputs, commands, evidence and
limits to reproduce the decision. Keep release advice separate from acceptance.
