# Break Test: quick start

## 1. Install and ask

Install the whole folder as the [README](README.md#install) says. Then open your project in the agent and ask:

> Break-test this pull request.

## 2. What you will be asked

The agent first reads how your project is built. Before it runs anything of yours, it asks in one message for what it needs. It asks only what applies:

- May it run this project's install scripts and tests here, if you have not run them on this machine before?
- May it copy a local `.env` into the clones? Test values are better than real ones.
- May it run steps that use Docker, or a service of yours that is already running?
- May a run go ahead that could reach a real service: a deployment, a production database, a paid API, email?
- Where the protected environment cannot be made (macOS, most containers, newer Ubuntu versions): may it run at all? On a throwaway machine that holds nothing of yours, it does not ask this.

Without an answer it leaves that part out and says so.

## 3. What happens

1. **Start.** It notes the exact commit under test, and makes a working directory outside your project.
2. **Baseline.** Your build and tests run two or three times, unchanged, to see what fails already.
3. **Probes.** The agent changes one condition at a time. It checks each failure again with the probe itself corrected, so that you do not get blamed for the probe's own faults.
4. **Claims.** For a change in behaviour, a second reader looks for ways in which it could be wrong. The agent tries each one.
5. **Fixes.** The agent tries each small fix against its failure, then against your build and tests, and once more in a new clone.
6. **Final run** in a new clone. Then the agent looks at your own copy: nothing of the run may be left in it.

## 4. What you get

- **A report:** each finding with its command, what is fixed, what was not tried, and which risks are left for you to decide.
- **A branch `break-test/DATE`** in your repository, with one commit for each fix and then the report. Your current branch and your files are not changed. The report has the commands to look at the branch and to throw it away.

Some fixes need your decision: a new dependency, a version change, another behaviour, a security setting. The agent describes these in the report and does not make them.

Some sessions may use one branch only. Then the fixes go on that branch, each as a commit of its own, and never over a file that you have changed.

This page is a summary. `SKILL.md` is the source of truth.
