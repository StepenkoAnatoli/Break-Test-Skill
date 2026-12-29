# count.py fix NAME LINE [SECONDS] < COMMAND, or count.py condition NAME LINE [SECONDS] < COMMAND: judges a failure that comes only in
# some runs. It runs COMMAND (lines for bash) 30 times in each of two clones, 30 more of each where that is not enough, by turns in a
# random order, each run after `fresh` and in a box of its own. LINE: a pattern (Python's) for the line of output that shows the failure
#   fix: $S/NAME-plain/clone and $S/NAME-fixed/clone, which differ by the fix alone
#   condition: $S/NAME-with/clone and $S/NAME-without/clone, both of the untouched code. COMMAND reads which one it is in from BT_ARM
#     (with, without), and brings the condition about in `with` alone
#   SECONDS (600): a run that takes longer is stopped, and counts as one that did not end, which its log then says
# NAME is one count's own. The same command again goes on with a count that was cut short, and repeats the verdict of one that was not.
# In $S/logs/NAME: runs.txt, a log for each run, and what `fresh` found that the runs before had left in the clone (.left)
# Exit: 0 SHOWN; 1 NOT SHOWN; 2 VOID, or nothing was run; 3 NOT FINISHED
import fcntl, json, os, random, re, signal, subprocess, sys, time
from math import comb


def chance(a, n, b, m):  # a one-sided Fisher exact test: how often chance alone gives a fall at least as large as from A of N to B of M
    return sum(comb(m, k) * comb(n, a + b - k) for k in range(b + 1) if k <= a + b) / comb(n + m, a + b)


def judge(runs, kind, first, second):  # runs: (arm, number, end, shown), as they came. The verdict and why, or None: go on
    name = lambda r: f"{r[0]}.{r[1]:02d}"
    ended = lambda r: "did not end" if r[2] == "none" else f"ended with status {r[2]}"
    for r in runs:
        if r[3] and r[2] == "0":
            return "VOID", (f"{name(r)} shows LINE and passed. Either the command hides the failure (a retry, a pipe), or LINE is also in the output"
                            " of a run that passes: correct it, and count again under another name")
        if kind == "fix" and r[0] == second and r[2] != "0":
            return "NOT SHOWN", f"with the fix, {name(r)} {ended(r)}" + (", and shows the failure" if r[3] else ", without the failure's line")
    one, two = ([r for r in runs if r[0] == arm] for arm in (first, second))
    n = min(len(one), len(two))
    if n not in (30, 60) or len(runs) != 2 * n: return None
    a, b = (sum(r[3] for r in arm) for arm in (one, two))
    if (a >= 5 if kind == "fix" else chance(a, n, b, n) <= 0.05):
        start = next(k for k, r in enumerate(one) if r[3])
        if all(r[3] for r in one[start:]):  # one event, not many: no two runs after it are independent
            return "NOT SHOWN", (f"from {name(one[start])} on, every run of {first} shows the failure: it stays in the clone once it has come, or it comes"
                                 " every time")
        return "SHOWN", (f"gone with the fix in {n} runs, though one that is left in up to {100 * (1 - 0.05 ** (1 / n)):.0f}% of the runs is not excluded"
                         if kind == "fix" else f"the condition makes it more frequent: chance alone gives this {chance(a, n, b, n):.2g} of the time")
    if n == 30: return None
    return "NOT SHOWN", (f"the failure came in only {a} of {n} runs without the fix, too seldom to say that it is gone" if kind == "fix" else
                         f"it is not clearly more frequent under the condition: chance alone gives this {chance(a, n, b, n):.2g} of the time")


def tally(runs, arms):
    for arm in arms:
        of = [r for r in runs if r[0] == arm]
        other = [f"{arm}.{r[1]:02d}" for r in of if r[2] != "0" and not r[3]]
        print(f"{arm}: {len(of)} runs, {sum(r[2] == '0' for r in of)} passed, {sum(r[3] for r in of)} show the failure, {len(other)} failed in another way",
              "(" + " ".join(other[:5]) + ")" if other else "")


def stop(code, text):
    print(text, flush=True)
    sys.exit(code)


def main(kind, name, line, limit=600):
    S = os.path.dirname(os.path.realpath(__file__))
    arms = {"fix": ("plain", "fixed"), "condition": ("with", "without")}.get(kind) or stop(2, "fix or condition, NAME, LINE")
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", name): stop(2, "NAME: letters, digits, and - . _")
    if not os.path.exists(S + "/provenance.txt"): stop(2, 'NOT RUN: start the copy in the scratch directory, "$S/count.py"')
    try: pattern = re.compile(line)
    except re.error as e: stop(2, f"LINE is not a pattern of Python's: {e}")
    command, L = sys.stdin.read(), f"{S}/logs/{name}"
    if not command.strip(): stop(2, "NOT RUN: no command on the input")
    for arm in arms:
        if not os.path.exists(f"{S}/{name}-{arm}/clone/.git/break-test-clone"): stop(2, f"NOT RUN: {S}/{name}-{arm}/clone is not a clone made with mkclone")
    os.makedirs(L, exist_ok=True)
    lock = open(L + "/lock", "w")
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: stop(3, "NOT FINISHED: this count is running")
    what, said = json.dumps([kind, line, command]), f"{L}/what.json"
    if not os.path.exists(said): open(said, "w").write(what)
    if open(said).read() != what: stop(2, f"NOT RUN: {name} is the name of another count, with another command or LINE: take a new name, and new clones")
    done, now = L + "/runs.txt", L + "/now.json"  # now: the run that has begun, kept while it has no end; touched each second
    rows = [r.split() for r in open(done)] if os.path.exists(done) else []
    runs, longest = [(r[0], int(r[1]), r[2], r[3] == "shown") for r in rows], max([float(r[4]) for r in rows], default=0)

    def record(arm, i, end, took):
        nonlocal longest
        log = f"{L}/{arm}.{i:02d}.log"
        shown = os.path.exists(log) and any(pattern.search(x) for x in open(log, errors="replace"))
        runs.append((arm, i, end, shown))
        with open(done, "a") as f: f.write(f"{arm} {i} {end} {'shown' if shown else '-'} {took:.1f}\n")
        os.path.exists(now) and os.remove(now)
        longest = max(longest, took)

    def kill(p):
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try: os.killpg(p.pid, sig)
            except ProcessLookupError: pass
            try: p.wait(2)
            except subprocess.TimeoutExpired: pass

    def run(arm, i, tries):
        base, started, waited = f"{L}/{arm}.{i:02d}", L + "/started", 0
        with open(L + "/run.sh", "w") as f:
            f.write(f'cd "$BT_S/{name}-{arm}/clone" && fresh 2> "$BT_S/logs/{name}/{arm}.{i:02d}.left" && : > "$BT_S/logs/{name}/started" || exit 125\n'
                    f"export BT_ARM={arm}\n{command}")
        while True:
            if os.path.exists(started): os.remove(started)
            began = time.time()
            with open(now, "w") as f: json.dump([arm, i, began, tries], f)
            if os.path.exists(base + ".log"): os.remove(base + ".log")  # a file of its own: what a killed count left running can still write there
            with open(base + ".log", "wb") as log:
                p = subprocess.Popen(["sh", "-c", '. "$0/layout.sh" && boxed < "$0/logs/$1/run.sh"', S, name], cwd=S, stdin=subprocess.DEVNULL,
                                     stdout=log, stderr=log, start_new_session=True)
                end = None
                try:
                    while end is None:
                        try: end = str(p.wait(1))
                        except subprocess.TimeoutExpired:
                            os.utime(now)
                            if time.time() - began > limit: end = "none"
                finally:
                    if end in (None, "none"): kill(p)
                if end == "none": log.write(f"\ncount.py: stopped after {limit} seconds: it did not end\n".encode())
            if os.path.exists(started): return record(arm, i, end, time.time() - began)
            os.remove(now)
            text = "".join(open(f, errors="replace").read() for f in (base + ".log", base + ".left") if os.path.exists(f))
            if "BOX BUSY" not in text or waited > limit: stop(2, f"NOT RUN: {arm}.{i:02d} could not be started:\n{text[-1500:]}")
            if not waited: print("waiting: another box of this run is open", flush=True)
            waited += 2; time.sleep(2)

    for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT): signal.signal(s, lambda *_: stop(3, "NOT FINISHED: cut short. The same command again goes on from here"))
    again = {}
    if os.path.exists(now):  # cut short in a run: was that one that would not have ended?
        arm, i, began, tries = json.load(open(now))
        lasted = os.path.getmtime(now) - began
        if tries > 1 or longest and lasted > max(10, 3 * longest):
            print(f"{arm}.{i:02d} was cut short {'twice' if tries > 1 else f'after {lasted:.0f} seconds, where no other run took more than {longest:.0f}'}: it counts as one that did not end")
            record(arm, i, "none", 0)
        else: again[arm, i] = tries + 1
    for i in range(1, 61):
        left = [arm for arm in arms if (arm, i) not in {r[:2] for r in runs}]
        for arm in random.sample(left, len(left)):
            if judge(runs, kind, *arms): break
            run(arm, i, again.get((arm, i), 1))
        if judge(runs, kind, *arms): break
        if i == 1 and left: print(f"about {30 * sum(float(r.split()[4]) for r in open(done)) / 60:.0f} minutes for 30 runs of each", flush=True)
        if i == 30 and left: print("30 of each are not enough: 30 more", flush=True)
    tally(runs, arms)
    verdict, why = judge(runs, kind, *arms)
    stop({"SHOWN": 0, "NOT SHOWN": 1, "VOID": 2}[verdict], f"{verdict}: {why}. The logs: {L}")


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5): stop(2, "count.py fix|condition NAME LINE [SECONDS] < COMMAND")
    main(*sys.argv[1:4], *map(int, sys.argv[4:]))
