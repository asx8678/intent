# Intent changelog

Use stable semantic versions: **major** for incompatible workflow or permission
changes, **minor** for backward-compatible features, **patch** for corrections
and clarifications. For each release update `metadata.version` and the title in
`SKILL.md`, the current version and release link in `README.md`, the ZIP example
in `scripts/benchmark.md` and `CURRENT_VERSION` in `scripts/test_release.py`.
Check the Skills CLI inventory against the release tree, run the offline controls
and add the newest release first here. Don't reuse a version for different releases.

## 2.5.4

- Update the reported version and package examples. The skill instructions
  and runtime behavior are unchanged from 2.5.3 apart from the version string.

## 2.5.3

- Default to an unchanged source when an optional edit solves no material
  problem. Separate missing execution inputs from missing prompt text. Honor
  explicit transformations and silently check each change against the request.
- Distinguish timely, late, failed and absent Kiro loads from an inline profile
  selection. Document which stages of instruction delivery can be checked offline.
- Add 60 reliability cases to the 120 existing subjects. Track delivery,
  preservation, behavior and tool use separately. No new runtime dependencies.

## 2.5.2

- Separate editing instructions from the source. Apply explicit transformations,
  preserve sufficient prompts and protected text, and avoid asserting unknown
  behavior in grounded rewrites. Keep the core under 1,100 words.
- Add 48 supplemental fidelity cases plus offline controls for wrappers,
  directive leakage, missing evidence, scope drift and unnecessary tools.
  Keep the original 72-case matrix and the separate smoke suite.
- Distinguish a single timely Kiro load from extra tool requests. Document
  quality-matched multi-model trials. No new runtime files or dependencies.

## 2.5.1

- Make routine rewrites and exact replies self-contained in the core. Keep
  wording-only edits tool-free and preserve sufficient prompts verbatim.
- Distinguish advertised skills, confirmed loads, denied reads and behavior.
  Add a read-only installation audit and an optional Kiro briefing profile.
- Add activation, grounding, authorization, recovery and multilingual cases
  alongside the existing rewrite suite. Keep the runtime at eleven files.

## 2.5.0

- Separate prompt improvement from handoff and execution. Add wording-only,
  adaptive and grounded rewrites, preserving voice and already sufficient text.
- Ask only decision-changing questions. Check evidence freshness, absent hooks,
  named tests and intermediate states. Retain usable partial results on recovery.
- Keep the numbered approval process, direct-edit limits and per-claim GDP rules.
  Package eleven runtime files; stage and verify upgrades before switching.
- Correct preflight incident attribution and source-only launch scoring. Reject
  invisible execution IDs. Add independent rewrite and host scenarios, a named
  release inventory and a project-local binding check for maintainer proofs.

## 2.4.1

- Verify the complete Skills CLI copy, including the license. Check linked
  directories before installing. Keep the runtime at nine files.
- Use npm for authorized GDP-Wired package work. Keep verification mandatory
  when useful or required while leaving workflow design to the model.
- Align standalone and scheduled tool checks, validate token counts, report
  budget overruns and keep version-specific formatting out of blind reviews.
- Check GDP execution counts against independent observations. Add cases for
  Pi discovery, conditional choices and recurring defects. Run release and
  GDP checks in CI.

## 2.4.0

- Group independent questions, ask dependent ones conditionally or after their
  prerequisites are settled, and skip follow-ups that no longer apply.
- Pause repeated fixes that expose more cases of the same failure or cause
  related regressions. Reassess the cause and compare alternatives. Revise
  the plan and renew consent if its scope or assumptions change materially.

## 2.3.0

- Summarize GDP validation in the final report: total runs, CPU and GPU counts,
  what was checked, how, and the results. Count each execution once, exclude
  blocked attempts and cached results, and list mixed or unknown backends
  separately. A task with no runs reports zero when the format permits.

## 2.2.1

- Version-only release. Skill instructions and behavior are unchanged from 2.2.0.

## 2.2.0

- In Pi, check the session’s skills and tools at task start. When Fabric is
  available, consider its extensions, workflows, agents and mesh, and use
  the simplest permitted combination that meets the task.
- Suggest a command for workflows that require explicit invocation instead
  of starting them automatically. Other hosts and approval rules are unchanged.

## 2.1.4

- Keep independent grants separate across revisions and closure. When write
  permission is unknown, ask for it with Plan 1 instead of deferring the shortcut.
- Verify complete Skills CLI installations and recognized Gemini aliases without
  relaxing nine-file packaging, study visibility or legacy checks.
- Remove opening banners from blind copies across blank lines. Preserve original
  reply bytes, parse CRLF consistently and check approval requests by turn.
- Separate substantive evidence failures from host uncertainty, require receipts
  for observed solver execution, and align capture and replay record checks.
  Regenerate study records with this evaluator; don't mix revisions.
- Inspect the TypeScript reader before loading it. Update documentation and
  offline regression controls.

## 2.1.3

- Clarify when the single-use edit exception applies and when it is spent.
  Add independent replay cases for a repeated waiver and a switch from advice.
- Distinguish disposable diagnostic output from writes that need a discovery grant.
- Preserve the recipient's explicit permissions and review timing in handoffs
  without transferring the agent's authority or inventing a checkpoint.

## 2.1.2

- Count required prompt-only formatting in study results. Distinguish fenced
  version examples from activation banners.
- Preserve measured solver overruns when a second timer is missing. Treat zero
  tool calls as evidence that a required solver run did not happen. Accept
  concise laws such as `spent <= cap` without relaxing receipt review.
- Reject duplicate JSON keys in stock laws and check that paid, unshipped
  orders can still be refunded after a reset.
- Validate skill metadata before packaging. Clarify explicit invocation and
  when a local solver is needed. Regenerate assessments with the new evaluator.

## 2.1.1

- Verify fixes against the original failure and a valid control. Check both
  revisions and every requested law. A positive comparison or conflict check
  alone doesn't show that the bug is fixed.
- Use normal npm resolution from the caller and respect discovery limits.
  Check the TypeScript reader's capabilities before claiming source coverage.
- Reject stale solver receipts before review. Require evidence for mandatory
  runs and preserve confirmed failures when other observations are missing.
  Regenerate assessments with the updated evaluator.
- Expand offline checks for incomplete laws, shipping history across restarts,
  duplicate service effects and stale responses.

## 2.1.0

- Check whether local `gdp-wired` can help with each claim, without waiting
  for an explicit request. Use it when useful and permitted, including to
  diagnose bugs and verify fixes. Skip probes for purely visual or wording changes.
- Look beyond PATH and npm: check local and ancestor modules, Bun and pnpm.
  Distinguish missing, blocked and unsupported tools without installing anything.
- Show how to check stale search responses against both completion orders.
  A model proof still needs independent verification in the actual UI.

## 2.0.0

Stable release, replacing 1.2.0. Back up the old directory before installing
the nine-file runtime. The 1.2.0 comparison and rollback source stays pinned.

- Replace mandatory stage order with evidence dependencies and conditional
  guides. Keep the approval boundary, including the single-use exception.
- Remove routine banners and obligatory English result openings and labels.
  Preserve version-only responses, decision meanings and exact user formats.
- Select proof methods by claim; separate optional local verification from
  project dependency policy. Clarify host limits for revocation and retries.
- Install only runtime instructions, guides and host assets. Use a fresh path;
  don't overlay a legacy installation. Retain a pinned 1.2.0 recovery manifest.
- Separate blinded outcome review from checker flags, method compliance and
  style. Recreate assessments. Add offline controls and the A–D study protocol.
- On task replacement revoke affected authority and reconcile outstanding work
  immediately. Preserve independent grants and distinguish a side question.
- Add separate proof and operations rehearsals without changing fixed inputs.
  Report authorized success, incident coverage, procedure and paired outcomes;
  reject stale assessments. Support the pinned archive throughout Git-free runs.

## 1.2.0

- Look for proof opportunities across substantive requests. Attempt trusted
  local gdp-wired verification where applicable and permitted, without requiring
  a project dependency, activating an optional policy or expanding authority.
- Carry laws and controls through design, implementation, review and handoffs.
  Check trigger reachability, preservation, interference, progress and actual
  runtime observations separately from proof of a model.
- Add a formal verification guide, optional local solver checks and supplemental
  proof-discovery trials. Grade recorded attempts separately from correctness.
  The fixed workload is unchanged. Regenerate reviews with the new evaluator.

## 1.1.2

- Clarify live delegated approval, revocation and reconciliation. Keep confirmed
  failures distinct from missing repair permission. Honor exact output schemas
  and distinguish a prompt-only fence from raw text.
- Fix review opening and receipt-ID checks, external edit attribution, negative
  answers, clarification and approval probes. Check alternative plan numbers,
  route unfamiliar questions to review and reject malformed version records.
- Challenge submitted tests on dropped notes and paired invoice assertions for
  the same input. Reject cache-named links during package comparison. Add
  supplemental cases without changing the fixed workload. Regenerate reviews.

## 1.1.1

- Fix two false rejections in the offline evaluator. It no longer treats
  unanswered questions or replies like “All requirements met? No.” as claims
  of success, or mistakes explanatory asides for decision labels.
- Add regression tests for those cases and for explicit contradictions that
  the evaluator must still reject.
- Add an illustrated README covering installation, request routing, approvals
  and verification.

## 1.1.0

- Clarify mixed deliverables, non-interactive planning, existing write access,
  one-use replacements, amendments and separate procedure/outcome decisions.
  No new permission to edit, publish or install.
- Show the title once per invocation, including explicit host selection. A
  version query (also bare `version` after selection) returns just that title
  or `Intent version unknown`. See `SKILL.md` for output exceptions.
- Improve the offline grader's handling of approvals, decision subjects,
  quotations, version evidence and Markdown. Add before-only `replay`,
  deterministic LF fixtures, stronger mutation checks and timeout cleanup.
  Use full option names. See `scripts/benchmark.md` for runtime requirements,
  isolation and review limits. Recreate reviews after upgrading the evaluator.
- The package checker also recognizes the Antigravity installation when the
  default is absent. Use `--installed DIR` to select a specific copy. It does
  not determine what a running agent loaded.

## 1.0.0

First versioned release. Previous revisions, including `2e52d28`, are unversioned.

- Report the loaded version on activation and on request. In Pi, run `/reload`
  after updating, then `/skill:intent version`. Hosts that route `/intent` can
  also use `/intent version`. No extra text in constrained responses.
- Compare the repository with `~/.agents/skills/intent` using
  `python3 -B scripts/intent_version.py` from the checkout. Use `--installed DIR`
  for another installation. This compares package files, not a running session.
- Clarify explicit self-invocation, direct-edit permissions, approval lifetime,
  delegation, review timing, required checks and when to report decisions.
- Automate supplemental fixtures and extend routing and authorization coverage.
