![Intent 2.5 — From request to verified result](docs/images/intent-cover.svg)

# Intent 2.5.4

Intent is a skill for coding agents that keeps track of what you asked to change and what must stay the same. Tell the agent whether you want to improve an existing prompt, brief another agent, get a read-only review, or approve a code change before edits begin.

Suppose your March report drops orders from March 31. A fix can bring those orders back and still let April 1 slip in—and a test that only looks for the missing order will pass. Intent asks the agent to check both sides of that boundary, plus what must stay unchanged, before calling the fix complete.

Reach for Intent when an early edit, a shallow test, or a missed constraint would waste your time; skip it for quick questions or small edits you want applied immediately. [Install Intent](#install).

## One bug, three requests

Select Intent explicitly: say `Use intent.`, use `/skill:intent` in Pi or `$intent` in Codex, or use `@intent` or `/intent` where your host supports them. A governing host can also select the skill. Direct follow-ups stay active; mentions and quoted examples do not activate it.

The same natural-language requests work wherever your host loads the skill. No Fabric service, specific command syntax, model or background process is required. In Pi, for tool-enabled work Intent checks which skills and tools the session offers. If Fabric is available, Intent also considers its workflows, agents and mesh. When a workflow requires you to start it, Intent suggests the command rather than running it for you.

Three ways to ask about the same March 31 bug:

| What you ask | Illustrative sample reply |
| --- | --- |
| `/intent Write a prompt for another agent to fix the date filter skipping March 31 orders.` | Copyable prompt: “Fix the date filter to include March 31 23:59, exclude April 1 00:00, and preserve March 1 00:00.” *(No local edits.)* |
| `$intent Review why the March report skips March 31 orders without editing anything.` | Observed: the end-date check excludes March 31; time-zone handling is unverified. No files were edited. |
| `Use intent. Fix the March report filter to include March 31 without changing the March 1 start date.` | Plan 1: update the end-date check, preserve the March 1 start date, and verify all three boundaries. Approve Plan 1? |

The difference between **"write a prompt to fix this"** and **"fix this"** is deliberate. Asking for a prompt prepares a handoff for another agent or session: your current agent writes self-contained instructions without editing local files or passing along approval. Asking to fix it starts a read-only investigation, proposes a numbered plan, and waits for your consent.

![Three routes for missing March 31 orders: write a handoff prompt, review without edits, or propose a fix plan and wait for approval.](docs/images/intent-routes.svg)

## Improve a prompt without running it

`Use intent. Improve this prompt: Maybe cache this? Search feels slow. Keep the order.`

> Can we speed up search without changing the result order? Caching is one option.

The default is **adaptive**: inspect permitted sources only if a fact would change the rewrite. Say **“wording only”** for a tool-free edit or **“check the checkout first”** for a grounded rewrite. A verified setting can go into the prompt; the behavior of an unseen function cannot. If essential evidence is unavailable, ask for the relevant excerpt.

| Request | Intended output |
| --- | --- |
| Improve the wording only: make search more fast | Make search faster. |
| Improve if needed: List the open invoices. Keep their IDs. | List the open invoices. Keep their IDs. |
| In this prompt replace only “CSV” with “JSON”: Export CSV. | Export JSON. |

**Would the original fail at what the user asked for?** If not, an optional edit should return just the original text. For example, “Summarize the attached report in three bullets.” is a complete prompt even without the report. Editing it doesn't require the report, a placeholder, or a request to upload it. An explicit change, such as replacing “three” with “two”, still applies.

Intent checks each change against the request before replying. Keep requested quotes, whitespace and literals; don't add wrappers. Routine edits need only `SKILL.md`. These are instructions, not a guarantee of exact model output. The [evaluation protocol](scripts/benchmark.md#supplemental-rewrite-and-cli-trials) separates delivery from answer quality and tool use.

For decisions, consider an order dated March 15 in both UTC and New York. Checking that one order doesn't require picking a zone. An order dated April 1 UTC but March 31 in New York does: use the governing rule or ask the owner.

## Approval before edits

For code changes, Intent normally follows a gated loop: investigate read-only, propose **Plan 1**, wait for your approval, and only then edit and verify within that scope.

![Approval loop: investigate and propose a plan, wait for approval, then edit and verify within scope; a material scope change pauses affected work until a revised plan is approved.](docs/images/approval-loop.svg)

- **Questions keep the plan pending.** Asking *"Why check March 1 too?"* gets an answer without approving or cancelling `Plan 1`.
- **Material scope changes need fresh approval.** The agent pauses affected work and its dependents, presents a complete `Plan 2` for that scope, and waits for new consent. Independent grants continue separately. Rejecting `Plan 2` or delivering one part does not close unrelated work.
- **Switching from advice or a prompt starts fresh.** Approving a handoff prompt’s wording or agreeing with a read-only plan does not authorize edits; asking the agent to implement instead opens a new numbered plan. Replacing an active change task with a handoff stops affected work and cancels the old approval.
- **A handoff preserves the recipient’s scope.** If you authorize your engineer to run a staging dry run with synthetic data, the prompt says so. It doesn't transfer the agent's own approval or invent a review checkpoint.
- **Discovery has limits.** Already-permitted, isolated temporary diagnostic output outside the project needs no extra approval. Other discovery writes, including persistent caches, require a separate grant. Publishing, deleting, deploying, or contacting others also require separate permission.
- **One narrow exception.** Only the opening request of an independent task with no pending plan can qualify for the [single-use exception](SKILL.md#authorize-a-change). Explicitly request one exact, inert text replacement immediately without a plan. The agent must already have independent write permission and no mandatory gate. One attempt spends it, even on failure. If permission is unknown, the agent asks for it alongside `Plan 1` and waits for both permission and approval. Repeating the waiver, switching from advice or a handoff, or resuming the task never resets it.

## Why passing tests are not enough

Returning to the March 31 bug: suppose a fix brings March 31 orders back by matching timestamps up to and including April 1 at `00:00`. A test that only checks for the missing March 31 order passes—even though midnight on April 1 now leaks into March. Checking the start boundary (March 1 at `00:00`) still matters too: a range or time-zone tweak can silently drop the opening minute of the month.

Before calling a fix complete, Intent asks the agent to check both sides of the changed boundary and the unchanged start date—illustrated below at three local times:

![Date-filter boundary checks in local time: include order A at March 1 00:00, include order B at March 31 23:59, and exclude order C at April 1 00:00.](docs/images/filter-checks.svg)

In a separate illustrated run where each boundary is checked individually, Intent reports what actually happened:

| Order (local time) | Expected | Illustrated observation | Meaning |
| --- | --- | --- | --- |
| March 1, 00:00 (A) | Included | Returned | `ACCEPT` |
| March 31, 23:59 (B) | Included | Missing | `REVISE` |
| April 1, 00:00 (C) | Excluded | Check never ran | `HOLD` |

![Sample verification results: order A returned (ACCEPT), order B missing (REVISE), and order C check did not run (HOLD).](docs/images/evidence-results.svg)

Here the fix is incomplete for two different reasons: March 31 at 23:59 is still missing, and the April 1 midnight check never ran. A missing check leaves a question open—it does not prove a bug, and it does not count as a pass. The next steps are to fix the March 31 inclusion bug, run the April 1 exclusion check, and re-verify all three boundaries together on the final code.

The `ACCEPT`, `REVISE`, and `HOLD` labels summarize what the evidence shows (demonstrated, contradicted, or unresolved). They are shorthand when helpful or requested and need not appear in every reply.

## Install

With Node.js 22.20+ and Git installed, run [Vercel’s Skills CLI](https://github.com/vercel-labs/skills) from your project directory:

```sh
npx skills add asx8678/intent
```

Choose **Project** when prompted. To install Intent across all your projects instead:

```sh
npx skills add asx8678/intent -g
```

The Skills CLI can copy the **full source tree**, including maintainer scripts and benchmark answers. Never expose that tree to a study subject. For a **runtime-only package (11 files)**, use Python 3.10+ from a trusted checkout. Set `dest` to a new `intent` directory under an existing private skills directory outside this checkout:

```sh
python3 -B scripts/intent_version.py --install "$dest"
python3 -B scripts/intent_version.py --installed "$dest"
```

To verify a Skills CLI installation, run the checker from an independent checkout of the same revision:

```sh
# Project installation: supply the actual path in the consuming project.
python3 -B scripts/intent_version.py --installed "$project/.agents/skills/intent"
# Global discovery: Agents and both Gemini locations.
python3 -B scripts/intent_version.py
```

The checker accepts only an exact runtime or, in a recognized Skills CLI layout, the complete release inventory. It recognizes `.gemini/config/skills/intent` and `.gemini/antigravity-cli/skills/intent` aliases pointing directly to the same `.agents/skills/intent` under that project or home. Separate copies, unrecognized links, missing files, extra files and changed bytes fail verification. Use `--installed` to select one independent copy. A disk match doesn't establish what a host loaded.

You can install the core skill without [gdp-wired](https://gdpwired.dev). Provide a trusted npm installation in the calling project or configure a local tool. The [adapter](references/adapters/gdp-wired.md#find-a-trusted-route) includes a temporary install command. Intent does not install packages automatically. Using the solver does not opt your project into the [dependency policy](references/policies/gdp-wired.md).

### Verify discovery and activation

`--installed` verifies one copy. The read-only audit below checks `SKILL.md` versions and hashes under explicit project and home roots (`.agents`, `.kiro` and the supported Gemini layouts). It reports missing, invalid, duplicate or conflicting copies without picking a winner. It does not inspect every possible host location or prove which copy ran.

```sh
python3 -B scripts/intent_version.py --audit "$HOME" --audit "$project"
```

**Kiro CLI V3.** [Kiro skills](https://kiro.dev/docs/cli/skills/) can be listed without their instructions being loaded. A successful process exit or a plausible answer does not prove a load. Run `/intent version` in a fresh session and check the title. For an already recorded, single-turn `--output-format stream-json` trace from the ordinary skill path, inspect it offline:

```sh
python3 -B scripts/kiro.py observe --expect version < "$trace"
```

Use `--expect load` for a task, `--expect inactive` for an inert quotation control. The observer recognizes the English V3/ACP events tested with Kiro CLI 3.14.0. It requires matching call IDs and a completed load before other tool requests or reply text. `version` also requires the exact checkout title with no extra calls. `inactive` requires a visible command and no observed load attempt. Exit 0 means the event expectation matched, 1 means mismatch and 2 means invalid or incomplete evidence. This is not a semantic grade or a write barrier. Keep original traces private.

`single_load_only` means one timely, completed load with no other tool requests. `execute_requests` counts shell requests, not successful commands or evidence of edits. Check original events and fixture bytes independently.

`delivery` distinguishes `timely`, `late`, `failed` and `absent` native loads. If the trace shows the separate `intent-brief` profile, native delivery is unknown, not an inactive control. `brief_selected` reports the last observed mode before activity, not which instructions reached the model. `unclassified_requests` counts non-load requests with no usable kind. Never infer that such calls were harmless.

#### What the host checks establish

| Path | Evidence | Limit |
| --- | --- | --- |
| Pi 1.12.0 `/skill:intent` | The installed command expander inserted the complete 2.5.3 body and kept the task text. Four other invocation spellings and two inert controls passed through unchanged. | Tests expansion, not model compliance or later discovery. |
| Codex 0.180.0 `$intent` | `debug prompt-input` listed the skill but did not include its body at this stage. An isolated workspace-instruction control did include it. | Native delivery remains unconfirmed; a later load is possible. |
| Kiro CLI 3.14.0 `/intent` | **Historical 2.5.2** pilot: timely loads on 4/4 Haiku 5.5 tasks and 0/4 Qwen3 Coder Next tasks. Both Haiku preservation trials still changed the text. | Two tasks repeated twice, not a 2.5.3 success rate. |
| Kiro `intent-brief` | The generated profile contains the current core and passed host configuration validation. | Neither validation nor a mode name proves delivery or tool enforcement. |

These are [bounded checks](scripts/benchmark.md#checking-instruction-delivery), not a cross-host reliability guarantee. If selection matters and delivery is unconfirmed, say so outside an exact-output task or choose a supported explicit path before starting. Don't assume a fallback, widen permissions or probe by writing. Kiro's `disclose_context` may load the skill while a separate guide read still fails; `--trust-tools` grants a tool beyond a single file.

**Optional tool-free briefing profile.** For drafting, advice and planning on supplied excerpts, generate a separate [Kiro custom agent](https://kiro.dev/docs/cli/v3/agent-config/) from this checkout. It embeds the current core in `prompt`, requests no tools, and never relies on the model calling a skill. The commands below stage and validate a new file; they don't install, activate or make the agent the default.

```sh
stage=$(mktemp -d)
python3 -B scripts/kiro.py profile > "$stage/intent-brief.json"
kiro-cli agent validate --path "$stage/intent-brief.json"
```

Review it and, only if authorized, place it at a **new** `~/.kiro/agents/intent-brief.json` and explicitly select `--agent intent-brief`. Regenerate and revalidate after upgrades. This is a separate host-selected mode, not a repair to slash-command handling. Verify the effective tool policy in the host. Don't score this path with the skill-disclosure observer or use it for edits. Other CLIs need neither the profile nor the observer.

## Formal verification with gdp-wired

**[GDP-Wired](references/adapters/gdp-wired.md) is mandatory for each claim where a proof, counterexample or comparison would help, or where the user or project requires it.** Intent uses the first capable, trusted route your permissions allow. The agent chooses the rest of the workflow. Purely visual or wording changes alone skip discovery. No GPU is required.

When the response format allows, Intent ends its final report with the number of GDP validation runs, the CPU/GPU split, and a short summary of what it checked, how, and what it found. It reports zero when no checks ran and lists mixed or unknown backends separately.

Without tools, Intent skips discovery and uses the evidence available. A direct argument can settle a mathematical question, but it cannot fulfill a required solver run. Intent reports that gap separately.

Take the [spending-cap example](scripts/test_proofs.mjs): starting from `$0`, the recorded total `spent` must never exceed `$100` across any sequence of nonnegative charges.

**1. Counterexample (disproving a broken rule).** Suppose a rule caps each charge instead of the running total: `spent += min(cost, 100)`. Pairs like `$20 + $30` (`$50`), `$40 + $50` (`$90`), and `$80 + $20` (`$100`) all stay within the limit—yet passing samples cannot prove the rule. Replaying two `$60` charges from `$0` yields `$0 → $60 → $120`, a counterexample `$20` over the cap.

![Illustrative GPU search (not a live run): four charge pairs tested against spent += min(cost, 100); two $60 charges replay from $0 to $60 to $120, breaking the $100 cap.](docs/images/gdp-search.svg)

**2. Proof about a model vs. evidence about running code.** The fix caps the **running total**: `spent = min(spent + cost, 100)`. Two `$60` charges now record `+$60` and `+$40`, stopping at `$100`. A proof checks two properties of the model for every nonnegative charge: the start state satisfies the cap (`0 <= 100`), and every update preserves it (`min(spent + cost, 100) <= 100`), verified by a small independent checker (the proof kernel). If neither a checked proof nor a confirmed violation is produced, the question remains unresolved.

![Illustrative model proof (not a live run): capping the running total keeps two $60 charges at $100, and an independent proof kernel checks both the start value and every step; without proof or a confirmed violation, the claim stays unresolved.](docs/images/gdp-proof.svg)

Both diagrams are illustrative, not live runs. A comparison with no new regressions can still leave the original bug intact. Replay the two `$60` charges and a valid pair such as `$40 + $50` on both revisions. A verified proof covers only the **model**; check the running code's actual results separately.

## Requirements and limits

- **To use Intent:** a coding agent that loads skills, such as Codex, Pi, or Antigravity CLI. Intent itself is skill instructions with no background service.
- **To install:** Node.js 22.20+ with `npx` and Git for the Skills CLI.
- **Host and evidence limits:** Intent is a set of instructions, not a sandbox or permission system—it cannot guarantee compliance, correctness, or performance. Your host controls file permissions, tool access, sandboxing, skill loading, and stopping in-flight actions. Reported outcomes only cover the independent evidence actually observed.

## Migration and guide selection

The [core skill](SKILL.md) works on its own. Intent loads specialized guides only when needed:

- [What changed in 2.5.4](CHANGELOG.md#254) — version update only; see [2.5.3](CHANGELOG.md#253) for prompt preservation, delivery checks and 60 new reliability cases
- [Prompt improvement](references/prompts.md) — wording, adaptive research and grounded rewrites
- [Ground truth](references/ground-truth.md) — which evidence settles a claim and when to ask
- [Handoff and revision](references/handoff.md) — complex copyable prompts and revisions
- [Verification](references/verification.md) — deeper investigation, independent expectations, measurements, and final checks
- [Consequential work](references/consequential-work.md) — shared state, delegation, interruption, and reconciliation
- [Formal verification](references/formal-verification.md) — invariants, histories, migrations, isolation, and progress
- [`gdp-wired` adapter](references/adapters/gdp-wired.md) and [opt-in dependency policy](references/policies/gdp-wired.md) — local solver routes and an opt-in project dependency policy
- [Evaluation protocol](scripts/benchmark.md) and [portability scenarios](scripts/benchmark.md#supplemental-rewrite-and-cli-trials) — maintainer checks for Kiro CLI, Codex, agy, Pi and other hosts (Python 3.10+ and Node.js 20.6+; not live compatibility claims)

For historical results and retired illustrations, see the [2.0.0 study and artwork archive](docs/implementation.md).

### Restore 1.2.0 and rehearse an upgrade

<details>
<summary>Rehearsal and rollback steps in a disposable profile</summary>

Use a disposable skills root and a [verified 1.2.0 source export](scripts/benchmark.md) (never merge versions or overwrite a live profile):

```sh
python3 -B scripts/intent_version.py --legacy --from "$export_dir" --install "$dest"
```

Set `export_dir` and `dest` to disposable locations. Verify the starting copy with `--legacy --installed "$dest"`. **Stage before switching**: choose a new `candidate` path under a private directory on the same filesystem, outside all skill roots. Leave the working copy in place.

```sh
python3 -B scripts/intent_version.py --install "$candidate"
python3 -B scripts/intent_version.py --installed "$candidate"
```

If either check fails, stop. Otherwise stop active sessions, recheck the candidate and paths, move the complete original directory to a fresh private backup outside discovery, then move the verified candidate into its vacant place. Verify `--installed "$dest"` again and check the loaded title in a fresh session. Do not merge directories or follow aliases. If promotion or validation fails, stop the host, move any new directory aside, restore the whole backup and verify the original again. Keep local files and the backup until the switch is confirmed.

</details>
