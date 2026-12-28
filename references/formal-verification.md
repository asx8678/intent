# Prove the right claim

Use for subtle domains, rules or histories. Choose a method for each claim,
not a tool for the whole task. Tool use isn't evidence by itself.

## Define the domain before the check

Separate three questions: **Do the laws express the requirement? Does the
model satisfy them? Does the running implementation match that model?**
Evidence for one doesn't settle the others.

- Map each requirement ID to named statements or an explicit gap. Preserve
  quantifiers, units and exact boundaries: “no later than 30 days” permits
  equality; “if completed, on time” doesn't require completion. Give an allowed
  observation and a legal violation to look for, independently of the proposed code.
- Separate fixed parameters, per-event inputs, persistent state and observable
  results. Define initial and loadable states, legal events and atomic boundaries.
  Include retries, restarts and all affected keys. Check precision, rounding,
  signedness, overflow, missing values, aliasing and storage semantics.
- For each premise identify its source, where it's enforced and the cases it
  removes. Check the premises together are satisfiable. Don't assume serialization,
  trusted callers or the desired outcome. If oversize requests must be rejected,
  they're legal inputs to the model, not cases to exclude.

## Pick the smallest decisive argument

- **Invariant:** under valid parameters prove the whole invariant set at
  initialization, then show that from any state satisfying it every permitted
  step preserves it. Prove supporting invariants too. Check every permitted
  restore establishes the set; reachability from a fresh start isn't enough.
- **Transition:** given the pre-state, legal input and trigger, what must be
  true of the decision, next state and effects? Use eligibility from the
  requirement, not the candidate's success flag. Cover promised success, refusal,
  idle cases and what must not change. A cap allows refusing everything. Even a
  correct balance can't show whether a zero-cost charge was accepted.
- **History:** a fixed sequence law covers only its horizon. For “no refund
  after shipping”, banning `shipped → refunded` misses `shipped → paid → refunded`.
  Don't trust the candidate's history flag. Establish `everShipped = false`
  initially and `everShipped′ = everShipped ∨ shippedThisStep` on every step
  from the actual shipping event. Forbid refunds thereafter. Try two resets
  and a restart; compare restored history with independent dispatch records.
  Protect a permitted refund before shipping. The status needn't stay shipped.
- For a small finite domain, justify completeness, enumerate all cases and
  compare with independently derived expectations. Report the actual coverage.
  For an unbounded domain a finite search can refute but cannot generally prove.
- For ordering and interference, compare legal histories. Include all writers,
  reads, stale state, retries and partial commits. Split non-atomic steps.
  Use controlled schedules or a formal model if examples alone can't settle it.
- For migration relate old and new observations, not just separate invariants.
  For equivalence check both directions. For isolation compare two executions
  holding public inputs fixed and varying another principal's data. Include
  visible refusals and effects.
- For progress explain why a pending state cannot last forever. Identify helpful
  events, a decreasing measure where relevant, delivery assumptions, recovery
  and scheduler fairness. Try starvation. Distinguish weak fairness for a
  continuously enabled event from strong fairness for recurring opportunities.
  A fixed observation window or a safety property alone doesn't imply progress.

For [eligible claims](../SKILL.md#establish-what-would-count), use the local
[gdp-wired adapter](adapters/gdp-wired.md) during diagnosis as well as verification.
Seek a legal counterexample on the baseline. Check the fix against the same law,
any failing trace and a valid control. For example, if the latest search wins,
start A then B and finish B then A. B must appear and A must not replace it.
Replay both completion orders in the actual UI. Dropping both responses
prevents stale updates but must fail. For retries compare a lost request with a
lost reply across restart: count actual creations per ID at the service, not
just client acknowledgments or stored counters.

When a project or user requires a method, check the designated route within
permission. Never infer permission from a package or guide. A blocked run
stays a separate procedure gap even if another argument settles the result.

## Challenge and connect

Try a plausible wrong implementation against **all** the laws. Exhibit a legal
trace to each material trigger, including triggers inside implications. Check
the entire legal window for multi-step implications: a reachable first event
and an independently possible last event need not coexist in one run. Replay
each prefix, including intermediate outputs. A transient excess followed by a
refund still violates an always-on cap. Check both sides of boundaries and
compare outcomes for cases the implementation
might conflate. If possible, let the next result vary freely: can it satisfy
all the laws yet violate the requirement? Conversely, don't reject permitted
alternatives. Keep a valid control and a fault rejected for the intended reason.
Never weaken a requirement to obtain a proof.

An induction failure can start in an impossible state. Find a legal path or a
permitted loaded state, minimize the history and replay without losing the
violation. Distinguish failure to prove from a proved failure. A model witness
is a product counterexample only if the implementation admits it.

Bind results to IDs, revision, domain, method, checked statements, assumptions
and budget. Reuse only the original checked receipt with matching statements,
premises, scope, subject and verifier revisions. A renamed duplicate predicate
doesn't cover a missing obligation. Report conditional or partial results as
such. Independently observe actual inputs, outputs, state and committed
effects. Test a mismatched observation. Conformance of sampled runs is not an
all-runs proof. Recheck affected claims on the final revision and report model,
source and runtime coverage separately.
