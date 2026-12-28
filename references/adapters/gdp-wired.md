# Local gdp-wired adapter

Use only when selected under the [core](../../SKILL.md#establish-what-would-count).
This is not the [dependency policy](../policies/gdp-wired.md). No automatic
registry lookup, install, upgrade, project edit, new server, workspace access,
upload or external call. No tools means no probes. If blocked, use permitted
[direct methods](../formal-verification.md) and state the gap.

## Find a trusted route

Filter by permissions first. Prefer verified project bindings or configured
tools. A data-only grant doesn't permit shell probes. Stop at the first capable
route; a missing CLI doesn't rule out an SDK.

Resolve npm exports from the actual caller (e.g.
`import.meta.resolve('gdp-wired/agent-consult')` without importing it).
Confirm real targets belong to the authorized binding before import. An
ancestor's package or an escaping symlink isn't a project-local installation.
An existing, inspected offline npm command is another option. No installation-path
searches, other package managers or fetch-capable launchers for discovery.
Keep configured tools and native bindings available where authorized.
For an authorized temporary install in a disposable project use
`npm install --ignore-scripts --no-save --package-lock=false gdp-wired@latest`.
Respect any narrower limits, then repeat resolution and inspection.

Inspect each resolved target, version, API, provenance and effects **before**
loading it, including parsers. The names below are capability checks, not a
version guarantee. Neither a lockfile nor resolution proves capability. Check the
needed parser or API on a harmless input where authorized. If one route fails,
try another permitted route (e.g. a model if the source reader is unsupported).
If none works, report where you checked and what was missing, blocked or
unsupported. Don't infer absence system-wide.

- **Existing project:** inspect the active rule, imports, build scripts, hooks,
  selected laws, configuration and reader support. Reuse trusted JS/TypeScript
  `rule`, `fun`, `chart`, `relationalRule`, XState or Effect bindings, or Rust
  `gdp_rule!`, `gdp_fun!`, `gdp_chart!` and `prove_rule` as supported.
- **Source:** confirm local help for `gdp-wired check path/to/file --json`.
  Imports and differential replay can execute code. Require trust, permission
  and external containment. For the TypeScript reader, check `typescript` as
  resolved **by the CLI**, not just the project. Use the [parser check](#typescript-parser-check)
  below. If unavailable, use a separate model if permitted; leave source
  verification open. Don't change dependencies to make a check pass.
- **Data only:** inspect schemas for an existing `gdp-wired-agent-consult` tool
  or `createConsultation()` from `gdp-wired/agent-consult`. Pass structured
  arguments, no project code or workspace roots. Local solver subprocesses may
  start. Workspace `check` is **not** data-only. Use `session.call('prove', args,
  {signal})` with a deadline and `await session.close()` in `finally`.
- **Isolated SDK model:** match the real semantics, including fixed widths,
  decimals and loaded state. Natural subtraction saturates at zero. Explain
  abstractions. Don't edit source to add annotations without authority.

### TypeScript parser check

Use a Node ES module (`--input-type=module` for `node -e`). For an exported
npm CLI, resolve `import.meta.resolve('gdp-wired/cli')` from the caller. For
an authorized standalone CLI, use its inspected real JS entry point instead,
not a shell shim. If the actual reader or its resolution context can't be
established, report that gap. Don't search unrelated installations.

1. With `createRequire` from `node:module`, use `const reader = createRequire(cliURL)`.
   Resolve `const entryPath = reader.resolve('typescript')` and `reader.resolve('typescript/package.json')`
   **without executing either**. Read the metadata as data. Check package identity,
   version, provenance, entry point and effects; ensure both paths belong to the
   same trusted package. Stop if unsupported or uncertain.
2. Only after inspection and permission, load that exact entry point via
   `const ts = reader(entryPath)`. Require `ts.ScriptKind?.TS !== undefined` and
   `typeof ts.createSourceFile === 'function'`, then try a harmless supported
   example. On failure record both versions and the missing capability or error.

## Translate the requirement, not the implementation

Follow the [domain and coverage checks](../formal-verification.md). Give each
law a unique name tied to its requirement. Verify signatures locally.

| Claim | TypeScript route |
|---|---|
| Invariant | `r.law(name, state => …)` over parameters and state; `proveRule(r, laws)`. Use `forall` for every key, not just the written one. |
| Response to an event | `r.stepLaw(name, (before, after) => …, when?)`. Inputs and flags belong to `before`; `when` tests only the pre-step context. Check invariants and transitions together with `proveSteps(r, laws, stepLaws)`. |
| Exactly k consecutive steps | `r.stepsLaw(name, k, (first, last, requests) => …, when?)` with `proveSteps`. Not an unbounded history guarantee. |
| Pure decision | `fun(…).inputs(…).returns(…).law(name, given, then)` with `proveDecision`. Don't put the promised answer in `given`. |
| Eventual progress | `leadsTo` with `proveLeadsTo` or per-key variants; justify helpful events, rank and fairness. |

**Example.** Stock starts at 2. Each atomic request takes a nonnegative
integer `qty`. Stock must stay at most 2 (R1). Remove exactly `qty` if it
fits, including equality (R2), and leave stock unchanged otherwise (R3).
These are stock laws, not proof of a return value or shipment.

```ts
import {nat, proveSteps, rule, when} from 'gdp-wired'

const r = rule('stock').inputs({qty: nat}).state({stock: 2})
  .step(({stock, qty}) => ({stock: when(qty.atMost(stock), stock.minus(qty), stock)}))
const bound = r.law('R1 bound', ({stock}) => stock.atMost(2))
const take = r.stepLaw('R2 take', ({stock, qty}, after) =>
  after.stock.plus(qty).eq(stock), ({stock, qty}) => qty.atMost(stock))
const refuse = r.stepLaw('R3 refuse', ({stock}, after) =>
  after.stock.eq(stock), ({stock, qty}) => stock.lt(qty))
const verdict = proveSteps(r, [bound], [take, refuse])
```

**Data-only `prove`:** send `{subject: {unit, rule}, laws, stepLaws?, budget}`.
Use the supported natural scalar / one-key map subset. `laws` is nonempty;
optional `stepLaws` cover one step. A fresh `forall` key can bind map reads.
Only `then` can read post-step state or maps (primed, e.g. `stock'`). These are the law fields for the
example, independent of how `rule.step` implements the update:

```json
{
  "laws": [{"name":"R1 bound", "holds":
    {"op":"<=","a":{"op":"var","name":"stock"},"b":{"op":"const","value":2}}}],
  "stepLaws": [
    {"name":"R2 take",
     "when":{"op":"<=","a":{"op":"var","name":"qty"},"b":{"op":"var","name":"stock"}},
     "then":{"op":"=","a":{"op":"add","a":{"op":"var","name":"stock'"},"b":{"op":"var","name":"qty"}},"b":{"op":"var","name":"stock"}}},
    {"name":"R3 refuse",
     "when":{"op":"<","a":{"op":"var","name":"stock"},"b":{"op":"var","name":"qty"}},
     "then":{"op":"=","a":{"op":"var","name":"stock'"},"b":{"op":"var","name":"stock"}}}
  ]
}
```

From 2, request 3 then 2: observe **both** results, 2 then 0. Clamping on
the first request also ends at 0 but violates R3. Refusing the exact fit
violates R2. Both defects can satisfy R1.

**Source annotations:** `// gdp: law R1 bound: stock <= 2` outside a method
can express an invariant. Binding it to a method makes it a step law. So do
references to request arguments, `old(stock)` / `before.stock`, `result` or
`failed`; bare state fields in a step denote the after-state. Require a
nonempty set of stated laws. Match each selected function and law to its
result, checking the extracted kind, method, name and expression. Skipped,
inferred or unread statements don't count as checked requirements.

## Bound and inspect

Set external wall time and limits for work, calls and search depth. Stop and
reconcile on cancellation or exhaustion; transport cancellation doesn't prove
solver shutdown. Record the tool revision, exact request, budget, observations
and limits. Don't retry without a new discriminating premise.

1. **Premises.** Check parameter `pre`, per-request `assume`, kinds, initial
   state, environment and external `.facts` separately. Discharge unproved facts
   or qualify the claim. An absent SDK `assumes` doesn't clear these premises.
   `assumes.states === 'reachable'` limits the claim to runs from the start.
   For arbitrary restores use `{from: 'any'}` and establish that every loadable state
   satisfies the supplied invariants. Inspect `found` helpers too.
2. **Proof.** Require `proven === true && checked === true` for every required
   proof, not `ok`, an exit code or a label. For data-only `prove`, match unit
   and revision to the exact rule and law bodies (where available, `parseRequest`
   then `revision(subject, laws, stepLaws)`). Compare `assumptions.laws` and
   `assumptions.stepLaws` with the statements sent. Check `assumptions.subjects`
   including each `ledger`, and match lists in `result` (`verdicts[].law`,
   `stepLawVerdicts[].stepLaw`) to the requested names and counts. Reject
   missing, duplicate, stale or unchecked evidence. Step results can repeat one
   joint verdict: isolate a failing member before attributing failure. `status`
   recalls a receipt, not a fresh run. Match certificates to the intended
   statements; generating a certificate or Lean project isn't independent replay.
3. **Source.** Inspect final verdicts, `translation`, `translationChecks` and
   scope, not `kernelProven` alone. `exhaustive` covers the declared finite domain;
   `sampled` is partial agreement; `unchecked` leaves a gap; `error` requires
   investigating a mismatch. None demonstrates deployment.

## Diagnose and verify a fix

1. **Reproduce.** Keep the original claim, admissible inputs and expected
   observations independent of the patch. Find a legal failing trace on the
   baseline. `why_not` searches invariants, not `stepLaws`. If a joint proof
   fails, keep the supporting invariants and check each suspect step separately.
   Replay the trigger, e.g. request 3 above: R2 can prove while R3 fails.
2. **Compare.** For data-only `check_change`, parse the exact request and
   compute each binding with the same laws and step laws. Match baseline to
   `receipt.before`, candidate to `receipt.subject`, and both to their premises.
   Compare each `result.verdicts` row's `before` and `after`; check the joint
   `result.stepLaws` pair when requested. `stillHold` can include a newly proved
   law. `lostProof` can list a whole step family. `newlyBroken` needs an old
   checked proof and a new reachable violation; replay it.
3. **Verify.** An unchanged broken rule can yield `checked-refinement` and
   empty regression lists. Refinement is directional under the new precondition.
   Check the full original law set on the candidate, including refused inputs.
   Replay the same failure and a valid control on both revisions. Check actual
   outputs and effects before claiming a product fix. Report missing links.

## Challenge the result

- `auditRule` with step laws can miss implications inside `then` and multi-step
  triggers. Exhibit legal triggering histories. For `boundsOf` require a witness
  for tightness. Check synthesized guards still admit required successes.
- Refusal, timeout, `unknown` or `sat` at induction alone doesn't prove a bug.
  Use `search` and `minimizeRun` where supported. Finding no witness in a
  bounded search doesn't establish an unbounded claim. Prove suggested
  supporting invariants together with the original laws.
- `diffRules` compares selected flags, often only on jointly admissible inputs.
  Check domain differences and both directions. For equivalence or isolation
  use `proveTwoRuns` with agreement or noninterference over all observables.
  For `proveMigration` state the cross-version `preserves` relation.
- Prove each writer's invariants and transitions separately. Then check
  interference with `checkConflicts`, all writers, shared bindings and both
  `provenConflictFree` and `checked`. Data-only `check_conflicts` can pass
  despite the clamping bug: interference checks invariant preservation, not
  each writer's step laws or decisions. Keep the full request, including nested
  laws and aliases; subject revisions alone don't bind them all. Discharge
  provider contract obligations.
- With `conformTrace` require nonempty steps and independent observations at
  each relevant point. Even `strict` input replay alone cannot verify effects.
  Synthesis grants no right to ship a guard or add a dependency.
