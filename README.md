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

To update it: `git -C ~/.claude/skills/break-test pull`.

For one project, copy the skill without the clone's own `.git`, and commit the copy, so that everybody who works on the project has it:

```sh
git clone https://github.com/StepenkoAnatoli/Break-Test-Skill ../Break-Test-Skill
mkdir -p .claude/skills/break-test
cp -R ../Break-Test-Skill/.gitattributes ../Break-Test-Skill/LICENSE ../Break-Test-Skill/SKILL.md ../Break-Test-Skill/references ../Break-Test-Skill/scripts .claude/skills/break-test/
```

Run these at the top of the project. If your CI formats or lints the whole tree, tell it to skip `.claude/skills/break-test`.

For another agent, put the folder where that agent looks for skills.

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
- **What the change claims:** for a change in how the code behaves, a second reader writes down how each claim could be false. This is a separate agent, where yours can start one, so it does not share the first one's reasoning. The agent then tries to make each case happen.

A failure counts only after a command has shown it. A fix stays only if it removes that failure and breaks nothing that passed before. For a test that fails only sometimes, a few lucky passes are not enough: the agent compares 30 runs with the fix and 30 without. The agent never weakens a test to get a green result.

## How your work is protected

- Your own copy of the project is not the test ground. The run works in clones, and hands fixes over as a new branch.
- On Linux, the clones run in a protected environment. A run there cannot write in your home directory, your tools or your copy of the project.
- The agent asks before anything that could reach a real service, copy your `.env`, use Docker, or take very long.

This guards against accidents, not against hostile code. A run can still

- read what you can read, and use the network;
- write in the machine's temporary directories (`/tmp`, `/var/tmp`, `/dev/shm`, `/run`), where a running copy of your project can have files;
- reach a service that runs on your machine. The agent looks for those first, and asks.

## What you need

| | |
|---|---|
| Linux with GNU tools and util-linux, as root or where you may make user namespaces | everything works |
| macOS, most containers, and a Linux that restricts user namespaces (Ubuntu does, from 24.04 on, for ordinary users) | the protected environment cannot be made. The agent says so, and asks before it runs anything, unless the machine is a throwaway one that holds nothing of yours |
| Windows | not tried; the scripts need a Linux shell, such as WSL's |

You need Git and Python 3, and [`gh`](https://cli.github.com) for pull requests. [Fetchproof](https://github.com/StepenkoAnatoli/Fetchproof) is optional. With it, the agent backs statements about other tools with a fetched page. Without it, the agent marks them as unverified.

## What is here

| | |
|---|---|
| [`SKILL.md`](SKILL.md) | the skill: a whole run on one page, then the rules |
| [`references/`](references) | commands and rules for each part, opened when they are needed |
| [`scripts/`](scripts) | what the run uses: start and end, clones, protection, gate, reports |
| [`tests/`](tests) | tests of the count that judges fixes for flaky tests: `python3 tests/test_count.py`, on Linux with util-linux; not needed for a run |
| [`references/history.md`](references/history.md) | where the rules come from; not needed for a run |

## Limits

No run finds everything. The report says what was not tried and which risks are left. How many known defects the second reader's part found in a blind test is in [`references/history.md`](references/history.md).

The [tool that checks the scripts](https://github.com/StepenkoAnatoli/SkillsMDs/tree/main/research/2026-12-20-pr5-break-test-gate) and the research behind the rules are in [SkillsMDs](https://github.com/StepenkoAnatoli/SkillsMDs).

## License

[Apache License 2.0](LICENSE): you may use, change and share this skill, also in commercial work, if you pass the license on with it and mark the files that you changed. The license has the exact terms.
