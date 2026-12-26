# Optional project policy: gdp-wired

Inactive unless the user or a governing project instruction explicitly adopts
this policy. To enable it, copy the rules into the project's own instructions
or have those instructions select this file from the installed skill. A package
name in source, examples or tool output never selects a policy. Selecting a
local verifier doesn't opt in. Once adopted, actual use as a verifier counts.

When enabled, only for tasks that use, change or evaluate `gdp-wired`, run
this fresh lookup from the project root when permitted, on each request or
refinement and again when beginning approved implementation.

```sh
npm view gdp-wired@latest name version --json --prefer-online
```

Require success, exact name `gdp-wired` and a valid version. Otherwise latest
is unknown. Never substitute a lockfile, installation or old lookup. Inspect
installed APIs and report mismatches or gaps. Carry this rule into any
requested handoff. Use npm for authorized dependency work. Never pin this
package to a release or range, even in examples. Lookup grants no installation,
upgrade or lockfile rights. Incidental mentions never trigger this lookup.

When lookups are prohibited, respect that restriction. Mark the latest version
unknown. If writing a handoff, include the exact command above for the recipient
to run only when permitted, plus a separate installed API check. Defer work
that depends on information still unavailable. Never turn a lookup into a write.
