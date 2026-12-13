---
name: break-test
description: Adversarially probe a project for realistic build and test failures (clean-checkout builds, lockfile and dependency drift, stale generated code, missing env vars, toolchain mismatches, order-dependent or flaky tests, races, timezone and locale assumptions, offline installs, permissions, resource limits), prove each one with a repro command, then apply minimal fixes as separate commits, keeping only fixes that demonstrably remove the failure and keep the build green. Use whenever the user asks to break-test, chaos-test, stress-test or harden a build, run a pre-release reliability check, hunt flaky tests, or asks "what could break our CI / our build", even if they never say "break-test". Not for debugging a single known bug or reviewing a diff.
---

## Compatibility

Any coding agent with shell and file access can use this skill. The skill does not assume vendor-specific tools. The default workflow needs Git. Section 0 gives a fallback for a project without Git.

# Break Test

## Purpose

Find the realistic ways that this project's build or test suite can fail. Show each failure with a command that reproduces it. Then apply the smallest fix that removes the failure.

Retain a fix only when both of these are true:

- The fix removes the demonstrated failure.
- The build and tests are at least as healthy as the recorded baseline.

Report each failure that you cannot fix under these conditions as a risk.

This procedure breaks things on purpose, but it must not leave anything broken. The isolation steps in section 0 make both possible. Complete them before you start a probe or a fix.

## Principles

1. **Reproduce before you report.** A failure is a finding only after you reproduce it with a command and see its output. If you only suspect a problem from the code, record it as an unverified risk, not as a finding.
2. **Do not damage the user's work.** Run probes and fix attempts in an isolated copy. Do not change the user's checkout, uncommitted changes, or environment outside the project. The only exception is the fix commits that section 0 describes.
3. **Make the minimal change.** Each fix is the smallest edit that removes the root cause. Do not add dependencies, refactor code, or change behaviour unless the user decides to.
4. **A fix is verified only when both checks pass.** The repro must pass. The gate must show no new failures against the baseline. A green gate alone shows only that you broke nothing. It does not show that you fixed something.
5. **Report exactly what you did.** Follow the Reporting standards section. Do not claim more coverage, more certainty, or more success than the evidence supports.

## Definitions

Use these terms with these meanings only. Do not use synonyms for them.

- **Gate:** the set of commands that must pass before you retain a change. Usually these are install, build, typecheck or lint, and tests.
- **Fast gate:** a subset of the gate: the build and the tests for the changed area. Use it for each fix when the full gate is slow.
- **Baseline:** the gate's results on the untouched code. Record it before you make a change.
- **Probe:** a controlled attempt to cause one specific type of failure.
- **Repro:** the command that reproduces a failure.
- **Finding:** a reproduced failure. A finding has a repro, a root cause, a severity, and a likelihood.
- **Retain:** keep a fix as a commit. The opposite is **revert**.

## Confirmation required

Ask the user and wait for an answer before you do any of these:

- Run a probe that can reach real external services. Examples: deployments, package publishing, production databases, paid APIs, email, or messaging. If an unset environment variable can make the code use a production URL or real credentials, do not run the probe. Record it as a finding.
- Apply a fix that needs a decision from the user (section 4, step 2).
- Run one probe that you expect to take more than approximately 15 minutes.
- Work on a project that is not under version control.

## Procedure

### 0. Isolate the work

Isolation has two purposes:

- Probes must not affect the user's work.
- The user must be able to review and revert each retained fix separately.

Choose the setup that achieves both purposes in the current environment.

1. Run `git status`. Tell the user that the test excludes uncommitted changes. Ask whether they want to commit first.
2. **Default setup:** do all work in a separate Git worktree on a new branch: `git worktree add ../<repo>-break-test -b break-test/<YYYY-MM-DD>`. Commit each retained fix there as its own commit. Do not change the user's checkout.
3. **Pinned-branch setup:** use this setup if the environment limits the session to one branch or does not let you create branches.
   - Run every probe and fix attempt in a temporary clone.
   - Apply each fix that passed in the clone to the current branch. Make each fix its own commit, with a message that names the finding. Do not squash fixes.
   - Before you report, run the full gate again in the real checkout. A fix can behave differently in the clone and in the checkout.
   - If the full gate fails in the checkout, revert that commit.
4. A worktree or clone does not contain local-only files, such as `.env`, credentials, build output, and installed dependencies. If the gate cannot run without them, record a clean-checkout finding. Copy these files in only when the user confirms. Never commit them.
5. Some probes corrupt state on purpose, for example lockfiles, caches, or generated files. Run these probes in a separate throwaway clone. Or, after the probe, restore your worktree or clone with `git reset --hard && git clean -fd`. You can use these commands in your own worktree or clone. Never use them in the user's checkout.
6. Do not change anything outside the project:
   - Do not install tools globally.
   - Do not change shell profiles, `~/.npmrc`, global Git configuration, system permissions, or network settings.
   - Do not clear shared caches.

   Instead, set conditions for one command at a time. Use inline environment variables, a temporary cache directory, offline flags, or `ulimit` in a subshell. If a probe needs a tool that the project does not have, install the tool only in the throwaway environment. An example is a random-order test plugin. Never add the tool to the project's manifest.
7. **No version control:** get the user's confirmation first. Then copy the project to a temporary directory and initialise a Git repository there, so that the rest of the procedure applies. Deliver fixes as a patch file, not as commits.

### 1. Map the build

Before you start to probe, record these items:

- The build system, the package manager, and the declared toolchain versions (`.nvmrc`, `engines`, `.python-version`, `go.mod`, `rust-toolchain`, Dockerfile base images). Also record the versions that CI uses.
- The exact commands for install, build, typecheck or lint, code generation or format checks, and each test tier.
  - Use the CI configuration as the source of truth, not the README.
  - If the CI configuration and the README are different, record a finding.
  - In a monorepo, record the commands for each package. Record whether the root command covers all packages.
- The services that the tests use (databases, caches, containers, emulators). Record whether the suite can run without them.
- The approximate duration of the full suite.

Define the gate from these commands. Tests alone are not sufficient. A change can pass the tests and still break the build or the type checker.

If the full gate takes more than approximately 10 minutes, also define a fast gate. Use the fast gate to check each fix. Run the full gate at checkpoints and at the end.

### 2. Record the baseline

Run the full gate on the untouched code three times. Record the result (pass or fail) of each test. You compare each later retain-or-revert decision against this record.

- **Stable and green:** retain a fix only if the gate stays green.
- **Consistent failures:** record them as findings. Retain a fix only if it adds no failures to the baseline. If you do not use this rule, you will revert every fix for a failure that the fix did not cause.
- **Intermittent failures:** record them as findings, with the failure rate that you observed. If such a test fails after a fix, run it again up to two times before you decide that the fix caused the failure.
- **The gate cannot run (install or build is broken):** this is the primary finding. Report it and ask the user how to continue. You cannot verify a fix until this failure is resolved.

### 3. Probe

Do the probes in the order of this list. The list starts with the causes that break real builds most frequently.

- If a probe does not apply, skip it. Record the skip and the reason.
- Use the commands for the project's ecosystem. The commands in parentheses are examples.
- Record the exact command for each probe, also for probes that found nothing. The user can then run them again.

1. **Clean checkout.** Make a fresh clone. Empty the caches. Build and test. This probe finds uncommitted files that the build needs, generated files that Git ignores, and dependence on cached artifacts.
2. **Lockfile and install integrity.** Do a strict install from the lockfile (`npm ci`, `pnpm install --frozen-lockfile`, `uv sync --locked`, a fresh virtualenv with `pip install --require-hashes`, `cargo build --locked`, `go mod verify` and `go mod tidy -diff`). This probe finds lockfiles that do not match their manifests, unpinned version ranges, and missing hashes.
3. **Generated code and formatting.** Run each code generation and format step that the project defines again. Then run `git diff --exit-code`. This probe finds committed output that no longer matches its source. This failure frequently occurs only in CI.
4. **Toolchain versions.** Compare the declared, CI, and local versions. If another supported version is available locally, build with it. This probe finds unpinned toolchains and code that works on only one minor version.
5. **Environment variables and configuration.** List each environment variable and configuration value that the build and tests read. Run with each required value unset, and then with each value empty. Set the values inline, for one command at a time. Obey the confirmation rules above. This probe finds crashes without a clear message, silent defaults, and tests that need secrets.
6. **Test isolation and order.** Run the tests in random order, and run them one at a time (`pytest -p randomly`, `jest --randomize`, `go test -shuffle=on`, `rspec --order random`). This probe finds shared state, files or database rows that tests leave behind, and global mocks that leak between tests.
7. **Flakiness and races.** Run the suite, or the suspect tests, many times (`go test -race -count=20`, `pytest --count=20`, or a shell loop). Also run them in parallel if the runner supports it. This probe finds timing assertions, sleeps, asynchronous work that is not awaited, and fixed ports.
8. **Locale, timezone, platform.** Run with a timezone far from UTC (`TZ=Pacific/Kiritimati`, `TZ=America/St_Johns`), with `LANG=C`, and with a non-English locale. Search for hardcoded path separators, imports whose case is different from the filename, assumptions about line endings, and scripts that need one specific shell.
9. **Network and registry.** Install offline with an empty temporary cache, to find what needs network access. Search for downloads during the build: postinstall scripts, `curl` in Makefiles, unpinned container tags, and `latest`.
10. **Permissions and filesystem.** Check the executable bits on committed scripts. Look for writes to absolute or read-only paths, temporary files that are not removed, and very long paths.
11. **Resource limits.** Limit workers and memory if the runner supports it (`--maxWorkers=1`, `NODE_OPTIONS=--max-old-space-size=512`, `ulimit -n 256` in a subshell). This probe finds tests that pass only on large machines. Never run a command that can hang the host or use all of its resources.
12. **Dependency health.** Run the ecosystem's audit tool. Look for packages that are vulnerable or deprecated, duplicate or conflicting versions, and circular imports. Usually you only report these (section 4, step 2).

Stop when you complete the list. Do not say that the search was exhaustive. The *Not probed* section of the report records the gaps.

### 4. Fix

Do these steps for each finding, one finding at a time:

1. Record the repro, the root cause, the severity, and the likelihood.
2. Decide whether you can make the fix yourself.
   - Apply the fix if the change is small, stays in the repository, and does not need a decision from the user.
   - Report the finding, and do not fix it, if the fix does one of these:
     - Adds a dependency.
     - Changes a major version.
     - Changes public behaviour or an API.
     - Changes CI secrets or infrastructure outside the repository.
     - Needs a large refactor.
3. Apply the smallest change that removes the root cause.
4. Run the repro again. If it still fails, the fix does not work. Revert the fix and record the attempt.
5. Run the gate (fast or full) and compare the results with the baseline.
   - A test can fail that did not fail in the baseline. If that test was intermittent in the baseline, run it again up to two times.
   - If the test still fails, revert the fix. Record which check failed.
6. If the repro and the gate both pass, commit the fix. Use a commit message that names the finding.

Do not retain a fix that makes the checks weaker. These changes make the checks weaker:

- Delete a test, skip it, or mark it as an expected failure.
- Make an assertion less strict.
- Increase a timeout without evidence that the old value was wrong.
- Add retries to hide flakiness.
- Disable a lint rule or a warning, instead of fixing its cause.
- Regenerate a full lockfile to correct one entry.

These changes pass the gate, but they make the build less trustworthy. If it is really correct to make a check weaker, report it as a recommendation. The user decides.

### 5. Finish

1. Run the full gate on the final state. Each fix passed separately, but the gate can still fail on the combination. If it fails, bisect the fix commits to find the combination that fails. Revert it, and run the full gate again.
2. Remove temporary clones, caches, and probe artifacts. Make sure that the user's checkout has no changes other than the fix commits, and has no probe artifacts.
3. In the default setup, leave the worktree and the branch in place for review. Tell the user how to examine them and how to remove them (`git diff <base>...break-test/<date>`, `git worktree remove <path>`).
4. Write the report.

## Severity and likelihood

**Severity:**

- **Critical:** fails on a clean checkout or in CI now, or can ship a broken artifact or affect production data.
- **High:** fails under common conditions: a new development machine, a CI cache miss, a different timezone, or a registry outage.
- **Medium:** fails under conditions that are realistic but less common, or fails intermittently at a low rate.
- **Low:** hygiene. Not likely to cause a failure, but makes failures more difficult to diagnose.

**Likelihood:**

- **Likely:** you expect it during normal operation.
- **Possible:** it needs a specific but realistic condition.
- **Unlikely:** it needs an unusual combination of conditions.

Rank the remaining risks by severity first, then by likelihood.

## Reporting standards

- Support each statement about the build with a command that you ran and output that you saw. Quote the applicable output lines. Do not paraphrase error messages.
- Keep what you observed separate from what you inferred. If you are not sure of the root cause, write "likely cause". Then tell what would confirm it.
- Report intermittent failures as numbers, for example "failed 3 of 20 runs". Do not report them as fixed or as passing.
- Call a fix verified only if the repro and the full gate both passed. If you ran only the fast gate, say so.
- List each probe that you ran, also the probes that found nothing. A probe that finds nothing is evidence of coverage.
- If the session stops early because of time, budget, or a blocker, list the steps that did not run.
- Do not invent commit identifiers, command output, test counts, or durations. If you did not record a value, say that you did not record it.
- Do not make the severity higher to make the report look more useful. Do not make it lower to make the build look healthier.

## Report template

Use this structure. Keep entries short. Start each entry with the repro.

**Overview:** the stack, the gate commands, the baseline result (with consistent and intermittent failures), the isolation setup, and the location of the fix commits (branch and commit identifiers).

**Findings:** one entry for each finding, in this form:

> **[F3] Tests fail when TZ is not UTC (High, Likely)**
> Repro: `TZ=Pacific/Kiritimati npm test -- src/billing`
> Observed: `expected "2026-10-03" to equal "2026-10-04"` in `invoice.test.ts:41`
> Cause: `invoiceDate()` constructs a date from local components; CI runs in UTC, developer machines do not.
> Action: Fixed, commit `a1b2c3d` (use `Date.UTC`).
> Verification: repro passes; full gate green, identical to baseline.

**Applied fixes:** the commit, the finding ID, and the files that changed.

**Rejected fixes:** what you tried and which check failed.

**Remaining risks:** in rank order. For each risk, give a recommended fix and the decision that the user must make. Mark each risk that you did not reproduce as unverified.

**Not probed:** each probe that you skipped, and the reason (does not apply, needs another operating system, needs credentials, too slow, session stopped).

**Summary:** two to four sentences: how resilient the build is now, the most important open risk, and how to review the changes.
