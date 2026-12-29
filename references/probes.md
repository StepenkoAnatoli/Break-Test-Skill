# Recipes for the environment probes

Each runs in the box, in a clone that is set up, `fresh` first (the blocks of the count, below, are run outside it, and open it themselves). Words in capitals are the project's own (`PREPARE`, `GENERATOR`), and
vitest stands for its test runner. Read the section of the probe you are at.

## Order and flakiness

The order probe has a clone of its own (`mkclone order/clone`) where a plugin does the shuffling: pytest-randomly shuffles every later
run of the environment that it is installed in, the control's too.

```sh
# --retry=0: a configured retry would hide the failures looked for here; so does one written on a test itself: switch it
# off in the clone too, or say that it was on
fresh && npx vitest run --retry=0 --sequence.shuffle --sequence.seed=1
fresh && npx vitest run --retry=0 --sequence.shuffle --sequence.seed=20261003
mkdir "$L" && {  # L: a new directory under $S/logs, or nothing is run or counted
  for i in $(seq 1 10); do rc=0
    fresh && npx vitest run tests/a.test.ts tests/b.test.ts --retry=0 --reporter=json --outputFile="$L/t$i.json" || rc=$?
    python3 -I "$S/summarize.py" "$L/t$i.json" "$L/flaky$i.txt" || rc="$rc, no report"
    [ "$rc" = 0 ] || [ -s "$L/flaky$i.txt" ] || echo "(the run itself: exit $rc)" > "$L/flaky$i.txt"; done
  echo "$(ls "$L" | grep -c '^flaky') of 10 runs are on record; how many of them each failure appeared in:"
  for f in "$L"/flaky*.txt; do sort -u "$f"; done | sort | uniq -c | sort -rn; }
```

Run one suite at a time on the machine. If two must overlap, any new failure is reproduced alone before it counts.

Whether a check that runs only sometimes now runs less often (`rare-cases.md`, *A check that runs only sometimes*): how often
chance alone would give a fall at least this large if the change made no difference, from the four counts (a one-sided
Fisher exact test):

```sh
python3 -I -c 'import sys; from math import comb
a, n, b, m = map(int, sys.argv[1:])  # it ran in A of N runs of the untouched code, and in B of M of the changed
if not (0 <= a <= n > 0 and 0 <= b <= m > 0): sys.exit("not counts: A of N, B of M")
p = sum(comb(m, k) * comb(n, a + b - k) for k in range(b + 1) if k <= a + b) / comb(n + m, a + b)
print(round(p, 4), "weakened" if p <= 0.05 else "not shown")' 20 30 10 30
```

It prints `0.0097 weakened`: with no real change, a fall this large or larger comes about 1 time in 100. At 0.05 or less,
before rounding, it says `weakened`: treat the gate so. That is evidence that the check runs less often, not proof, and it does not say why. The test
takes the runs to be independent and alike but for the change, so alternate the two, give each run a fresh state, and
look for what else differs between them (a warm cache, the machine's load, the time of day) before blaming the change.
`2 3 1 3` gives `0.5`, `20 30 18 30` gives `0.3946` (a fall, unresolved), and `3 3 0 3` gives `0.05`, the least that
three runs of each can give.

Extended once, to 60 of each, when the first 30 leave a fall unresolved, the comparison finds a true fall from 9 in 10
to 1 in 2, or from 2 in 3 to 1 in 3, more than 19 times in 20, and one from 5 in 10 to 4 in 10 about 3 times in 10
(computed exactly). A check that did not change is called weakened about 1 time in 20 and left unresolved about 1 time
in 4. That is for each such check: with three of them, about 6 in 10 fixes that change nothing leave at least one
unresolved. No fall in the counts is therefore no proof that there is none: report the counts.

## A failure that comes only in some runs

One pass, or three, says little about it: a test that fails in 3 of 20 runs passes twice in a row 72% of the time. So count, with
`count.py`: it runs one command 30 times in each of two clones, and 30 more of each where that is not enough, by turns in a random order,
each time in a box of its own (where there is one), and judges. The failure is known by the repro's line of output: `LINE` is a pattern for
it (Python's, not grep's, and without a `'`) that leaves open what changes from run to run (a time, a path, a port, an id).

**Is it gone with a fix?** Count after the gate and before the commit (SKILL.md, section 4, step 6), in two new clones that differ by the
fix alone. `F` is a name for this count that no other has, such as the finding's:

```sh
F=F3 FX="$S/fix/clone"  # pinned-branch setup: "$S/probe/clone". The fix is in its files, and not committed yet
( FIX=$FX HEAD_SHA=$(git -C "$FX" rev-parse HEAD) && mkclone "$F-plain/clone" && mkclone "$F-fixed/clone" ) && export F FX && boxed <<'END'
cd "$FX" && export GIT_INDEX_FILE="$S/$F.index" && git read-tree HEAD &&  # an index of its own: nothing is staged there
  git add -A -- FILES && git diff-index --cached --binary --no-ext-diff HEAD > "$S/$F.patch" && unset GIT_INDEX_FILE &&  # FILES: every
  [ -s "$S/$F.patch" ] && git -C "$S/$F-fixed/clone" apply "$S/$F.patch" && git -C "$S/$F-fixed/clone" status --short  # file of the fix
END
```

Set both clones up, each with whatever the repro needs changed in its clone (a retry written on the test switched off). Then, with the
project's own command for `REPRO`, which ends with the test's own status (no pipe after it, no retry):

```sh
python3 -I "$S/count.py" fix F3 'LINE' <<'END'
REPRO
END
```

Run it in the background where it can outlast the time limit on your commands; the same command goes on with a count that was cut short.
Where the count was killed outright and a run outlived it, it says so, with the command that ends that run. A run that takes more than 10
minutes is stopped, as one that does not end (a number of seconds after `LINE` sets another limit). Without a box, it ends after each run
what that run left in its process group; what left that group (for a group or a session of its own) stays: look for it after the count
(SKILL.md, *Where the box cannot be made*), and where there is something, count again under another name, with a command that ends it. Where
the 60 runs, or the 120 that it can come to, would take more than about 15 minutes, ask first (SKILL.md, *Decisions that are the user's*):
without a yes, make the patch with the first block all the same, report the failure with the counts that there are, and leave the fix out.
The verdict:

- `SHOWN`: all runs with the fix passed, and at least 5 without it show the failure. The count is passed.
- `NOT SHOWN`: a run with the fix failed or did not end, or the failure came too seldom without it. Take the fix out of the clone
  (pinned-branch setup: `probe/clone`; where the patch does not apply, since the gate rewrote one of its files, reset the clone as
  `pinned-branch.md` does):
  `boxed git -C "${S:?}/fix/clone" apply -R "$S/F3.patch"`.
  A copy of the patch goes with the report, with both counts and the line of output. A failure that never came a second time is reported as
  seen once in N runs.
- `NOT SHOWN`, since the failure seems to depend on what the runs before left: those are not as many events as runs that show it. Find what
  the first run that failed left, before the fix is taken out: `ARM.NN.files` lists what had changed in the clone when that run began, so
  look at what the next run's list has more, and then at the files that every run rewrites. Have the command remove it first, and count
  again under another name. Where the failure comes whenever that is there, it is not one of only some runs: judge it by single runs
  (SKILL.md, section 4), with that in place. Where nothing is found, leave the fix out, as above.
- `VOID`: the command hides the failure, or `LINE` is wrong; the verdict says which run shows it. Correct it, and count again under another
  name.

The counts name the runs that failed in another way. Look at those without the fix: where it is the same failure in other words, `LINE` is
too narrow: widen it, and count again under another name, in new clones. A different failure is a finding of its own.

**Does a probe's condition cause it?** Make and set up `TZ-with/clone` and `TZ-without/clone`, both of the untouched code, and bring the
condition about in the first alone:

```sh
python3 -I "$S/count.py" condition TZ 'LINE' <<'END'
[ "$BT_ARM" = without ] || export TZ=Asia/Tokyo
REPRO
END
```

`SHOWN` says that the failure comes more often under the condition than chance explains (it says so of a condition that does nothing about 5
times in 100). Where the probe has a mechanism of its own (a shim, a wrapper), it is in both, and only what it does is missing in `without`.
Whether the probe's setup is at fault is the same count, with the condition in both and the setup corrected in `without`: `SHOWN` is then a
probe defect. `NOT SHOWN` says that the condition is not shown to be the cause. Where a mechanism is in both, count once more with the
mechanism in `with` alone, and the condition in neither: `SHOWN` is then the mechanism's failure, a probe defect. What is left is an
intermittent failure of the project's (section 2), reported with its rate. A run that fails in another way makes the count `VOID`: it may
not have come as far as the failure.

What the count of a fix shows: a fix that does nothing passes about 1 time in 100, and a real fix for a failure that comes in 15% of the
runs passes 93 times in 100 (by simulation, for runs that do not depend on one another). Where the failure stays in the clone for some runs,
or comes again right after itself, a fix that does nothing passes up to about 14 times in 100, and a condition that does nothing is taken
for the cause up to about 16 times in 100 (the worst of the patterns tried): say so where the clone's own state can bring the failure back.
The random order is for a failure that comes in every second run, by what the run before left in `/tmp` or the home. Such a failure can also
come with the fix, by what a run without it left; and one that needs what an earlier run left running does not come at all, since what a run
started is ended after it: a real fix is then not shown, and is left out. No count shows that the failure can never come. `SHOWN` names the
rate that it does not exclude, and the report repeats it. If the same failure comes in any later run with the fix, the gate's or the final
one's, the fix is no longer verified: revert its commit, as after a recheck that fails, and report it with those left out. Section 2's rule
for intermittent failures is not for the test that the fix was made for.

Script: `scripts/count.py`

## Timezone, locale, bare environment, limits

```sh
# +1400, then -0330 or -0230: +0000 is a zone that is missing here, but for programs with zones of their own (Node)
for z in Pacific/Kiritimati America/St_Johns; do TZ=$z date +%z; done
locale -a | grep -iE '^de_DE\.utf-?8$' || echo "no de_DE here: NOT PROBED, but for programs with locales of their own (Node)"
fresh && TZ=Pacific/Kiritimati LANG=C LC_ALL=C npx vitest run
fresh && TZ=America/St_Johns LANG=de_DE.UTF-8 LC_ALL=de_DE.UTF-8 npx vitest run
# HOME below a file: not even root can make it. A read there answers ENOTDIR, where a missing home answers ENOENT: a
# failure that a HOME which is only absent does not give is this probe's own. TMPDIR stays, or the tests write in /tmp
fresh && env -i PATH="$PATH" TMPDIR="$TMPDIR" CI="$CI" COMPOSE_PROJECT_NAME="$COMPOSE_PROJECT_NAME" HOME="${S:?}/layout.sh/none" npx vitest run
fresh && ( ulimit -n 256 && NODE_OPTIONS=--max-old-space-size=512 npx vitest run )
```

## No network, loopback up

`unshare -rn` gives a network namespace with no external route, but its loopback interface starts **down**. Tests that use a local fake server then fail for a reason the project does not have. Bring `lo` up first (no `ip` binary needed):

Script: `scripts/lo-up.py`

```sh
fresh && ( newhome || exit 2  # a download that an earlier run kept would hide here.
# Where the install step keeps things at home (Go, Cargo, Maven, a browser for the tests), run it again at this line, while
# still online: without them, or without a tool of yours that lives at home, the run fails for the probe's reason.
# Use a clone that has had its install and nothing else: where the gate ran, a step that fetches once has its file already
unshare -rn bash -c "python3 $S/lo-up.py || exit 2
  command -v curl >/dev/null || { echo 'NOT PERFORMED: no curl for the control'; exit 2; }
  if curl -sS --max-time 5 https://registry.npmjs.org/ >/dev/null 2>&1; then echo 'NOT PERFORMED: the network is reachable'; exit 2; fi
  echo offline: the report goes to $TMPDIR/offline.json; PREPARE && npx vitest run --reporter=json --outputFile=$TMPDIR/offline.json" )
```

For an ordinary user these tests run as root of a namespace, who may read a file of mode 000, and whom a test can skip: run
what fails or is skipped here alone again under `unshare -r`, which leaves the network. What stays is this probe's own.

`PREPARE` is each set-up step of the project's but the install. The `curl` line is the control that the probe is actually offline: if it reaches the registry, nothing else runs. `npm ci --offline --cache "$S/emptycache"` fails for every project (`ENOTCACHED`) and is not informative; what matters is whether provisioning and tests work once dependencies are installed.

## Another toolchain

The oldest version that a CI job uses, for example `( export UV_PYTHON=3.10 UV_PYTHON_INSTALL_DIR="$S/py" UV_CACHE_DIR="$S/uv-cache" UV_PYTHON_INSTALL_BIN=0; uv python install 3.10 && JOB )`, JOB being that job's commands: inside the `( )`, since a uv command without these variables can put a Python in the user's own store, and one that has them outside it would take this Python for every later gate.

Why the newest release and pre-release: a later runtime can change what the tests rely on with no change to the project, for example by deciding once at import what a test changes later, or by importing a module of its own later than before. A failure on a pre-release alone is classified by its cause, once the control has shown it is that version's: where the project's code relies on something the pre-release changes on purpose (its changelog or documentation says so, an external fact), it is a finding of likelihood Unlikely until that version ships; where the pre-release itself is at fault, or its documentation does not say, it is a prospective risk under *Remaining risks*.

```sh
# a version outside package.json#engines; the clone is named, since npm ci anywhere else replaces the node_modules there
(cd "${S:?}/node22/clone" && export PATH="/opt/node22/bin:$PATH" && node --version && npm ci --cache "$S/npm-cache" && ... full gate ...)
```

Success here is a finding (the constraint is not enforced). The fix, `engine-strict=true` in a repository `.npmrc`, stops the install of everyone who has another version: it is the user's to decide (SKILL.md, section 4, step 2). Report it with its verification, both ways: the unsupported version must then fail at install with `EBADENGINE`, and the declared version must still install, twice.

## Generated files and line endings

```sh
fresh && true > "$TMPDIR/at" && was=$(git rev-parse HEAD) && sleep 1 && {  # in the throwaway clone, or nothing is run
  g() { git -c core.excludesFile=/dev/null "$@"; }  # with the project's ignore rules alone: CI does not have yours
  GENERATOR && OTHER_GENERATOR; rc=$?
  find . -path ./.git -prune -o ! -type d -cnewer "$TMPDIR/at" -print | g check-ignore --stdin | sed 's/^/WRITTEN, BUT IGNORED: /'
  [ "$rc" = 0 ] && g diff --exit-code "$was" && st=$(g status --porcelain --untracked-files=normal) && [ -z "$st" ] ||
    { g status --porcelain --untracked-files=normal; echo "DRIFT, or a generator that failed" >&2; false; }; }  # against
  # the commit it started from: a generator can commit what it writes
```

A file that the project has git ignore is not drift, since it is not meant to be committed, and does not change the
status: it is named because no new clone has it, and the clean-checkout probe shows whether the build needs it.

```sh
git -C "$S/autocrlf/clone" ls-files --eol | awk '{print $2}' | sort | uniq -c   # how many files became CRLF
```

Then run, in the autocrlf clone, every check that hashes or byte-compares committed files.
