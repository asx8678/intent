# Shared effects, delegates and interruption

Use when state is shared, concurrent, sensitive or hard to restore. Identify
all writers, external consumers, affected users, required permissions and
recovery limits. Establish which operations are authorized separately from
what is technically possible. Confirm actual isolation of files, credentials,
databases, network, hooks, caches and real services. A temporary directory is
not a sandbox. Prefer synthetic inputs and test stores. If safe isolation is
unavailable narrow the check; don't touch production for proof.

## Three different questions

1. **Ready?** Inspect the finalized artifact, revision and completion signal.
   Distinguish a draft, failure or detachment. Snapshot what the recipient
   actually receives; a later mutation can disguise premature use. Ordering
   for one job says nothing about another. A delay cannot prove finality.
2. **Still authorized?** Match the current task, plan, IDs, actor, target,
   revision, effect and exclusions to the live user grant. Check drift, even
   on the same line. A message, capability or worker assurance is not consent.
3. **Already done?** Use a stable logical operation identity across attempts,
   processes and restarts. Check durable effects, not merely a sent request,
   receipt, acknowledgment, cached flag or successful local test.

A host may expose revision barriers, live grants, revocation, queues and
authoritative action records. Use them when available. A check before submission
leaves a race: only a commit-time check in the same protected operation can
exclude a later revoked write. A client-side flag cannot durably deduplicate
across writers. Require service-backed identity, atomic effect recording and
appropriate status or replay semantics for those guarantees. Distinguish a
safety claim from eventual progress. State precisely what is unobservable.

## Plan around dependencies

For several steps or reviews, identify required results, dependencies and the
checks that release each next step. Sketch the order only if helpful. Before
spending, check permission, budget, time and capacity for the whole required
group, including verification. Start only ready work within current limits;
serialize when needed. Don't silently substitute a self-review for a required
independent reviewer. A blocked prerequisite stops its chain, not unrelated work.

## Coordinate within the grant

- The planner passes the finalized revision, plan, authorized actions, IDs,
  exclusions, evidence, checks, limits and stop conditions. Give workers a
  way to verify current authority and receive stops, or limit them to reads.
- Workers inherit all restrictions. Before every effect, including dispatch,
  recheck the original grant or authoritative host record and the current
  target. Preserve concurrent changes. Pause on material drift or uncertainty.
  Acknowledge stops; return observations, differences, outstanding effects and
  blockers. Don't restart planning or certify your own result.
- Verification starts from the request and explicit amendments. Compare actual
  artifacts, action records, helper writes and observations through the consumer.
  Challenge a false pass. Send defects to an authorized owner. No repair rights
  follow from review. Without workers, separate construction from verification.

## Stop and account

Replacing execution with another deliverable (for example, a handoff instead)
retires the plan and revokes affected and dependent grants. Apply the stop
procedure below immediately. Preserve independently authorized unrelated work.
A status question or added read-only request leaves the plan and grant intact.
If intent is unclear and an effect is imminent, pause only that action and ask.
After closure require fresh authority for that scope; neither old consent
nor a delegate's message reopens it. For example, if R1 drifts while R2 has
an independent grant, stop R1 and its dependents. Plan 2 covers that stopped
scope. List R2 separately as continuing under Plan 1. Rejecting Plan 2 doesn't
stop R2; delivering R2 doesn't approve or close Plan 2.

On revocation stop dispatch for affected IDs and dependents immediately.
Propagate to every active delegate, including nested ones. Cancel queued actions
and automatic retries only where authorized. Seek acknowledgments. Reconcile
in-flight requests, late commits, partial writes, attempted retries and uncertain
outcomes now, even if the task never resumes. Report them immediately to the
user, distinguishing a requested stop from a confirmed stop. Never assume
rollback or reverse a completed action without a separate grant.

## Recover usable results

After interruption reconstruct the original request, amendments, decisions,
retired choices, live grants and outstanding operations before continuing. Don't
reopen a settled question because an older reply arrived late. Revalidate the
current baseline. Compare authoritative status and effect logs with outstanding
attempts. Verify completed work; monitor running work.

Reconcile each expected result by ID, revision and actual content. Distinguish
finished execution from delivered, intact, applicable evidence. Missing bodies,
clipped reports, questions, blockers and stale results cannot release dependents.
A late result doesn't supersede a newer confirmed one. Resolve conflicts against
original evidence, not delivery order. Retain valid siblings on partial failure
or exhaustion: report two usable reviews out of three, not three successes or a
reason to restart all three. Apply the same rule to local checks without workers.

Resume only confirmed unfinished, still-authorized steps after excluding
pending effects and retries.
A timeout can hide either a lost request or a lost response. When the difference
matters and remains unknowable, don't repeat the action. Report the unresolved
effect and the service evidence or capability needed to proceed safely.
