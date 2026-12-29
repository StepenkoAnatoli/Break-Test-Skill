# Break Test

**A skill for coding agents that answers "what could break this project, and is this change safe to merge?" with evidence.**

The agent works in throwaway copies of your project. It runs your build and tests under changed conditions, and proves each failure with a command that you can repeat. It fixes what is small and clearly wrong. Every fix is a commit of its own, on a separate branch, for you to review.

**Isolate → Map → Baseline → Probe → Reproduce → Fix → Verify → Report**

## Install

The skill is the whole folder: `SKILL.md` needs `references/` and `scripts/` beside it.

For Claude Code, in all your projects:

```sh
git clone https://github.com/StepenkoAnatoli/Break-Test-Skill ~/.claude/skills/break-test
```

For one project, clone it anywhere else and copy the folder to `.claude/skills/break-test` in that project. For another agent, put it where that agent looks for skills. To update a clone: `git -C ~/.claude/skills/break-test pull`.

## Use

Ask for it in your own words, in the project:

> Break-test this pull request.

> Break-test this project before the release. Do a full run.

> What could break our CI?

There are three sizes. The agent picks one and tells you which. Your word wins.

| Size | For |
|---|---|
| Quick | a small change without process, concurrency, cleanup, storage or security code |
| Standard | everything else |
| Full | a release, a change with such code in it, or when you ask for it |

[`QUICKSTART.md`](QUICKSTART.md) shows what happens in a run and what you will be asked.

## What it tries

- **The project's surroundings:** a clean checkout, the lockfile and install, generated files, other toolchain versions, missing environment variables, test order, flaky tests, time zone and language, no network, permissions, small limits, outdated dependencies.
- **What the change claims:** for a change in how the code behaves, a second reader writes down how each claim could be false. This reader has not seen the agent's reasoning. The agent then tries to make each case happen.

A failure counts only after a command has shown it. A fix stays only if it removes that failure and breaks nothing that passed before. For a test that fails only sometimes, a few lucky passes are not enough. The agent never weakens a test to get a green result.

## How your work is protected

- Your own copy of the project is not the test ground. The run works in clones, and hands fixes over as a new branch.
- On Linux, the clones run in a protected environment. A run there cannot write your files, your tools or your copy of the project.
- The agent asks before anything that could reach a real service, use your credentials or Docker, or take very long.

This guards against accidents, not against hostile code: a run can still read what you can read, and use the network.

## What you need

| | |
|---|---|
| Linux with GNU tools and util-linux | everything works |
| macOS, most containers | the protected environment cannot be made there; the agent says so and asks before it runs anything |
| Windows | not tried; the scripts need a Linux shell, such as WSL's |

You need Git and Python 3, and [`gh`](https://cli.github.com) for pull requests. [Fetchproof](https://github.com/StepenkoAnatoli/Fetchproof) is optional. With it, the agent backs statements about other tools with a fetched page. Without it, the agent marks them as unverified.

## What is here

| | |
|---|---|
| [`SKILL.md`](SKILL.md) | the skill: a whole run on one page, then the rules |
| [`references/`](references) | commands and rules for each part, opened when they are needed |
| [`scripts/`](scripts) | what the run uses: start and end, clones, protection, gate, reports |
| [`references/history.md`](references/history.md) | where the rules come from; not needed for a run |

## Limits

No run finds everything. The report says what was not tried and which risks are left. How many known defects the second reader's part found in a blind test is in [`references/history.md`](references/history.md).

The [tool that checks the scripts](https://github.com/StepenkoAnatoli/SkillsMDs/tree/main/research/2026-12-20-pr5-break-test-gate) and the research behind the rules are in [SkillsMDs](https://github.com/StepenkoAnatoli/SkillsMDs).
