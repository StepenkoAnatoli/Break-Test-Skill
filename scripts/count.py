# count.py fix NAME LINE [SECONDS] < COMMAND, or count.py condition NAME LINE [SECONDS] < COMMAND: judges a failure that comes only in
# some runs. It runs COMMAND (lines for bash) 30 times in each of two clones, 30 more of each where that is not enough, by turns in a
# random order, each run after `fresh` and in a box of its own. LINE: a pattern (Python's) for the line of output that shows the failure
#   fix: $S/NAME-plain/clone and $S/NAME-fixed/clone, which differ by the fix alone
#   condition: $S/NAME-with/clone and $S/NAME-without/clone, both of the untouched code. COMMAND reads which one it is in from BT_ARM
#     (with, without), and brings the condition about in `with` alone
#   SECONDS (600): a run that takes longer is stopped, and counts as one that did not end, which its log then says
# count.py end NAME: ends the run that outlived a count which was killed outright
# NAME is one count's own. The same command again goes on with a count that was cut short, and repeats the verdict of one that was not.
# In $S/logs/NAME: runs.txt, a log for each run, and the files that had changed in its clone when it began (.files)
# Exit: 0 SHOWN; 1 NOT SHOWN; 2 VOID, or it could not go on; 3 NOT FINISHED
import fcntl, json, math, os, random, re, signal, subprocess, sys, time, traceback


def chance(a, n, b, m):  # a one-sided Fisher exact test: how often chance alone gives a fall at least as large as from A of N to B of M
    return sum(math.comb(m, k) * math.comb(n, a + b - k) for k in range(b + 1) if k <= a + b) / math.comb(n + m, a + b)


def groups(shown): return sum(x and not (i and shown[i - 1]) for i, x in enumerate(shown))


def bunched(shown):  # do the failures depend on what the runs before left? Then many of them are one event. Two tests, each at 1 in 40: the first
    # failure comes late for the number that follow it (one that stays), or the failures stand in too few groups (one that comes again at once)
    n, a = len(shown), sum(shown)
    late = math.comb(n - shown.index(True), a) / math.comb(n, a)
    few = sum(math.comb(a - 1, k - 1) * math.comb(n - a + 1, k) for k in range(1, groups(shown) + 1)) / math.comb(n, a)
    return min(late, few) <= 0.025


def judge(runs, kind, first, second):  # runs: (arm, number, end, shown), as they came. The verdict and why, or None: go on
    name = lambda r: f"{r[0]}.{r[1]:02d}"
    ended = lambda r: "did not end" if r[2] == "none" else f"ended with status {r[2]}"
    for r in runs:
        if r[3] and r[2] == "0":
            return "VOID", (f"{name(r)} shows LINE and passed. Either the command hides the failure (a retry, a pipe), or LINE is also in the output"
                            " of a run that passes: correct it, and count again under another name")
        if kind == "fix" and r[0] == second and r[2] != "0":
            return "NOT SHOWN", f"with the fix, {name(r)} {ended(r)}" + (", and shows the failure" if r[3] else ", without the failure's line")
        if kind == "condition" and r[2] != "0" and not r[3]:  # it may not have come as far as the failure
            return "VOID", (f"{name(r)} {ended(r)}, without the failure's line: the two do not differ by the condition alone, or LINE does not cover the"
                            " failure. Correct it, and count again under another name")
    one, two = ([r[3] for r in runs if r[0] == arm] for arm in (first, second))
    n = min(len(one), len(two))
    if n not in (30, 60) or len(runs) != 2 * n: return None
    a, b = sum(one), sum(two)
    often = a >= 5 if kind == "fix" else chance(a, n, b, n) <= 0.05
    if often and not bunched(one):
        return "SHOWN", (f"gone with the fix in {n} runs, though one that is left in up to {100 * (1 - 0.05 ** (1 / n)):.0f}% of the runs is not excluded"
                         if kind == "fix" else f"the condition makes it more frequent: chance alone gives this {chance(a, n, b, n):.2g} of the time")
    if n == 30: return None
    if often:
        start = one.index(True) + 1
        return "NOT SHOWN", (f"the failure seems to depend on what the runs before left: it came first in {first}.{start:02d}, and then in {a - 1} of the {n - start} runs"
                             f" of {first} after it, in {groups(one)} group{'s'[:groups(one) > 1]} in all. Those are not {a} events")
    return "NOT SHOWN", (f"the failure came in only {a} of {n} runs without the fix, too seldom to say that it is gone" if kind == "fix" else
                         f"it is not clearly more frequent under the condition: chance alone gives this {chance(a, n, b, n):.2g} of the time")


def tally(runs, arms):
    for arm in arms:
        of = [r for r in runs if r[0] == arm]
        other = [f"{arm}.{r[1]:02d}" for r in of if r[2] != "0" and not r[3]]
        print(f"{arm}: {len(of)} runs, {sum(r[2] == '0' for r in of)} passed, {sum(r[3] for r in of)} show the failure, {len(other)} failed in another way",
              "(" + " ".join(other) + ")" if other else "")


def stop(code, text):
    print(text, flush=True)
    sys.exit(code)


# the shell around each run. Without a box, its last command ends what the run left in the process group, and itself: while it runs, the group is its own
OUTER = """. "$0/layout.sh" && { boxed < "$0/logs/$1/run.sh"; echo "$?" > "$0/logs/$1/ended"; [ "${BT_BOX-}" != agreed ] || kill -KILL 0; }"""


def outlived(S, name):  # the group of a run of this count whose count.py is gone; 0 where that is still there; None where ps does not say
    try: said = subprocess.run(["ps", "-ww", "-e", "-o", "pid=", "-o", "ppid=", "-o", "pgid=", "-o", "args="], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL).stdout
    except OSError: return None
    rows = [r for r in (x.split(None, 3) for x in said.decode(errors="replace").splitlines()) if len(r) == 4]
    args = {r[0]: r[3] for r in rows}
    for pid, parent, group, a in rows:
        if pid == group and "/layout.sh" in a and a.endswith(f" {S} {name}"):  # the shell around the run
            return 0 if re.search(r"(^|[ /])count[.]py ", args.get(parent, "")) else int(pid)


def end(name):  # a number that was printed before could be another process's by now: so it looks, and ends what it sees at once
    S = os.path.dirname(os.path.realpath(__file__))
    left = outlived(S, name)
    try: left and os.killpg(left, signal.SIGKILL)
    except ProcessLookupError: left = None  # it ended by itself just now
    stop(0 if left else 2, "ENDED. The command of the count goes on with it" if left else "NOTHING ENDED: " + (
        "ps shows no run of this count that has outlived it" if left is None else "its count.py is still running: stop that"))


def put(path, text):  # whole, or not at all
    with open(path + ".new", "w") as f: f.write(text)
    os.replace(path + ".new", path)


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
    lock = open(L + "/lock", "w")  # the shell of each run has it too: where this script is killed outright, that run can outlive it
    for _ in range(6):
        try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError: time.sleep(1)
        else: break
    else:
        left = outlived(S, name)
        stop(3, "NOT FINISHED: " + (f"a run of this count has outlived it. Wait for it, or end it: python3 -I \"$S/count.py\" end {name}" if left else
                                    "this count is running" + (", or a run that outlived it is" if left is None else "")))
    what, said = json.dumps([kind, line, command]), f"{L}/what.json"
    if not os.path.exists(said): put(said, what)
    if open(said).read() != what: stop(2, f"NOT RUN: {name} is the name of another count, with another command or LINE: take a new name, and new clones")
    done, now = L + "/runs.txt", L + "/now.json"  # now: the run that has begun, with the time that it has had, kept while it has no end here
    started, ended = L + "/started", L + "/ended"  # made in the box, just before the command; and after it, with its status
    said = open(done).read() if os.path.exists(done) else ""
    if not said.endswith("\n"): put(done, said[:said.rfind("\n") + 1])  # half a line, by a full disk or a power cut: that run is made again
    rows = [r.split() for r in said.split("\n")[:-1]]
    runs, longest = [(r[0], int(r[1]), r[2], r[3] == "shown") for r in rows], max([float(r[4]) for r in rows], default=0)

    def record(arm, i, end, took):
        nonlocal longest
        log = f"{L}/{arm}.{i:02d}.log"
        if end == "none":
            with open(log, "a") as f: f.write(f"\ncount.py: it did not end in {limit} seconds, or was cut short after far longer than the others\n")
        shown = os.path.exists(log) and any(pattern.search(x) for x in open(log, errors="replace"))
        runs.append((arm, i, end, shown))
        with open(done, "a") as f: f.write(f"{arm} {i} {end} {'shown' if shown else '-'} {took:.1f}\n")
        os.path.exists(now) and os.remove(now)
        longest = max(longest, took)

    def cut():  # the run that was cut short: its arm and number, and the seconds that it had, in all its tries; or None
        try: arm, i, had = json.load(open(now))
        except (OSError, ValueError): return None
        return (arm, i, had) if (arm, i) not in {r[:2] for r in runs} and os.path.exists(started) else None

    def status():  # of a run that ended by itself, or None
        said = open(ended).read().strip() if os.path.exists(ended) else ""
        return said if said.isdigit() else None

    asked = []  # the signals to stop that have come. A handler that stopped by itself could do so between two steps that belong together
    def check():
        if asked: stop(3, "NOT FINISHED: cut short. The same command again goes on from here")

    def kill(p):  # before the wait: once its leader has been waited for, the group's number can come to be another's
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try: os.killpg(p.pid, sig)
            except (ProcessLookupError, PermissionError): break  # macOS says the second of a group that has ended
            if sig == signal.SIGTERM: time.sleep(1)
        p.wait()

    def run(arm, i, before):
        check()
        base, waited = f"{L}/{arm}.{i:02d}", 0
        with open(L + "/run.sh", "w") as f:
            f.write(f'cd "$BT_S/{name}-{arm}/clone" && l="$BT_S/logs/{name}" && fresh 2> "$l/{arm}.{i:02d}.left" && {{ [ ! -e .git/break-test-ran.left ] ||\n'
                    f'  cp .git/break-test-ran.left "$l/{arm}.{i:02d}.files"; }} && : > "$l/started" || exit 125\n'
                    f"exec {lock.fileno()}>&-; unset F FX l; export BT_ARM={arm}\n{command}")
        while True:
            for f in (started, ended):
                if os.path.exists(f): os.remove(f)
            put(now, json.dumps([arm, i, before]))
            began = time.monotonic()  # it does not go on while the machine sleeps
            if os.path.exists(base + ".log"): os.remove(base + ".log")  # a file of its own: what a killed count left running can still write there
            with open(base + ".log", "wb") as log:
                p = subprocess.Popen(["sh", "-c", OUTER, S, name], cwd=S, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                     start_new_session=True, pass_fds=(lock.fileno(),))
                end = None
                try:
                    while end is None and not asked:
                        try: end = str(p.wait(1))
                        except subprocess.TimeoutExpired:
                            put(now, json.dumps([arm, i, before + time.monotonic() - began]))
                            if time.monotonic() - began > limit: end = "none"
                finally:
                    if p.returncode is None: kill(p)
            if end is None: check()
            if os.path.exists(started):
                if end != "none": end = status()
                if end is None: stop(3, f"NOT FINISHED: how {arm}.{i:02d} ended could not be written down. Is the disk full, or does the command end its own process group? The same command again goes on from here")
                return record(arm, i, end, time.monotonic() - began)
            os.remove(now)
            text = "".join(open(f, errors="replace").read() for f in (base + ".log", base + ".left") if os.path.exists(f))
            if "BOX BUSY" not in text or waited > limit: stop(2, f"NOT RUN: {arm}.{i:02d} " + (
                f"did not come to the command in {limit} seconds" if end == "none" else "could not be started") + f":\n{text[-1500:]}")
            if not waited: print("waiting: another box of this run is open", flush=True)
            waited += 2; time.sleep(2); check()

    for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT, signal.SIGQUIT):  # one that is ignored here (nohup, or & in a script) is caught and does
        # nothing: the runs would have it ignored too, and a test of the project's can send it
        signal.signal(s, (lambda *_: None) if signal.getsignal(s) == signal.SIG_IGN else (lambda *_: asked.append(1)))
    again = cut()
    if again:  # was it one that would not have ended?
        arm, i, had = again
        if status() and int(status()) < 128:  # it outlived this script, and ended by itself. From 128 on a signal ended it: whose, is not known
            took = os.path.getmtime(ended) - os.path.getmtime(started)
            record(arm, i, "none" if took > limit else status(), took)
            again = None
        elif had > limit or longest and had > max(10, 3 * longest):
            print(f"{arm}.{i:02d} was cut short after {had:.0f} seconds" + (f", where no other run took more than {longest:.0f}" if longest else "") +
                  ": it counts as one that did not end")
            record(arm, i, "none", 0)
            again = None
        else: print(f"{arm}.{i:02d} was cut short after {had:.0f} seconds, and is run again. In the background, no time limit on a command cuts it")
    for i in range(1, 61):
        left = [arm for arm in arms if (arm, i) not in {r[:2] for r in runs}]
        for arm in random.sample(left, len(left)):
            if judge(runs, kind, *arms): break
            run(arm, i, again[2] if again and again[:2] == (arm, i) else 0)
        if judge(runs, kind, *arms): break
        if i == 1 and left: print(f"about {30 * sum(float(r.split()[4]) for r in open(done)) / 60:.0f} minutes for 30 runs of each", flush=True)
        if i == 30 and left: print("30 of each are not enough: 30 more", flush=True)
    tally(runs, arms)
    verdict, why = judge(runs, kind, *arms)
    stop({"SHOWN": 0, "NOT SHOWN": 1, "VOID": 2}[verdict], f"{verdict}: {why}. The logs: {L}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "end": end(sys.argv[2])
    if len(sys.argv) not in (4, 5): stop(2, "count.py fix|condition NAME LINE [SECONDS] < COMMAND, or count.py end NAME")
    if not sys.argv[4:] or sys.argv[4].isdigit():
        try: main(*sys.argv[1:4], *map(int, sys.argv[4:]))
        except Exception:  # not status 1, which would be a verdict
            traceback.print_exc()
            stop(2, "NO VERDICT, by the error above")
    stop(2, "SECONDS: a number")
