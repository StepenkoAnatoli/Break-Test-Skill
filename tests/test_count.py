"""Tests of scripts/count.py, the count that judges a failure that comes only in some runs. Run: python3 tests/test_count.py
Not part of the skill. The runs use small random programs, in a repository made in a temporary directory. With no argument, the tests run
several at a time, each in a process of its own; with names (Count.test_a_condition), those run here."""
import os, random, re, shutil, signal, subprocess, sys, tempfile, time, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE + "/scripts")
import count  # noqa: E402

FLAKY = 'import random, sys\nif random.random() < {}: sys.exit("boom")\n'


def simulate(kind, first, second, seed):
    """One count with the real judge: first and second give (end, shown) for a run, from the runs of that clone before it."""
    rng, runs, arms = random.Random(seed), [], {"fix": ("plain", "fixed"), "condition": ("with", "without")}[kind]
    for i in range(1, 61):
        for k in rng.sample((0, 1), 2):
            if not count.judge(runs, kind, *arms):
                runs.append((arms[k], i, *(first, second)[k](rng, [r for r in runs if r[0] == arms[k]])))
        verdict = count.judge(runs, kind, *arms)
        if verdict: return verdict[0]


fails = lambda q: lambda rng, past: ("1", True) if rng.random() < q else ("0", False)
stays = lambda q, p: lambda rng, past: ("1", True) if rng.random() < (p if any(r[3] for r in past) else q) else ("0", False)  # p: how often then
again = lambda q, p: lambda rng, past: ("1", True) if rng.random() < (p if past and past[-1][3] else q) else ("0", False)  # p: right after one


class Judge(unittest.TestCase):
    def rate(self, kind, first, second, n=4000):
        return sum(simulate(kind, first, second, seed) == "SHOWN" for seed in range(n)) / n

    def test_a_fix_that_does_nothing_passes_about_1_time_in_100(self):
        for q in (0.02, 0.058, 0.15, 0.5): self.assertLess(self.rate("fix", fails(q), fails(q)), 0.02)

    def test_a_real_fix_passes(self):
        self.assertGreater(self.rate("fix", fails(0.15), fails(0)), 0.91)
        self.assertGreater(self.rate("fix", fails(0.5), fails(0)), 0.97)
        self.assertEqual(self.rate("fix", fails(1), fails(0), 5), 1)

    def test_failures_that_depend_on_the_runs_before_are_not_many_events(self):
        for g in (stays(0.02, 1), stays(0.02, 0.9), stays(0.01, 0.9), again(0.03, 0.8), again(0.02, 0.9)):
            self.assertLess(self.rate("fix", g, g, 2000), 0.045)
            self.assertLess(self.rate("condition", g, g, 2000), 0.06)
        worst = stays(0.02, 0.2)  # of the patterns tried: what references/probes.md says
        self.assertLess(self.rate("fix", worst, worst), 0.16)
        self.assertLess(self.rate("condition", worst, worst), 0.18)

    def test_a_condition(self):
        self.assertGreater(self.rate("condition", fails(0.4), fails(0)), 0.97)
        self.assertLess(self.rate("condition", fails(0.3), fails(0.3)), 0.07)
        self.assertEqual(self.rate("condition", fails(1), fails(0), 5), 1)

    def test_what_ends_the_count_at_once(self):
        self.assertEqual(count.judge([("plain", 1, "0", True)], "fix", "plain", "fixed")[0], "VOID")
        for end, shown in (("1", True), ("1", False), ("none", False)):
            self.assertEqual(count.judge([("fixed", 1, end, shown)], "fix", "plain", "fixed")[0], "NOT SHOWN")
        self.assertIsNone(count.judge([("plain", 1, "1", False), ("plain", 2, "none", True)], "fix", "plain", "fixed"))
        for arm in ("with", "without"): self.assertEqual(count.judge([(arm, 1, "3", False)], "condition", "with", "without")[0], "VOID")


class Count(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="count test."))  # with a space
        self.addCleanup(shutil.rmtree, self.d, ignore_errors=True)
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", BT_DIR=self.d)
        self.sh('git init -q -b main co && cd co && echo ok > t.py && git add . && git -c user.name=u -c user.email=u@x commit -qm 1')
        self.S = re.search(r"(?m)^scratch +(.*)$", self.sh(f'sh "{HERE}/scripts/pin.sh" start "$PWD/co"'))[1]

    def sh(self, text, ok=True):
        r = subprocess.run(["bash", "-c", text], cwd=self.d, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertTrue(r.returncode == 0 or not ok, r.stdout)
        return r.stdout

    def clones(self, name, *programs, arms=("plain", "fixed")):
        for arm, program in zip(arms, programs):
            self.sh(f'. "{self.S}/layout.sh" && mkclone {name}-{arm}/clone')
            with open(f"{self.S}/{name}-{arm}/clone/t.py", "w") as f: f.write(program)

    def start(self, name, command="python3 -I t.py", kind="fix", line="boom", limit=600, env={}):
        p = subprocess.Popen([sys.executable, "-I", self.S + "/count.py", kind, name, line, str(limit)], env={**self.env, **env}, cwd=self.d, text=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        p.stdin.write(command + "\n"); p.stdin.close(); p.stdin = None
        return p

    def count(self, *a, **k):
        p = self.start(*a, **k)
        return p.communicate()[0], p.returncode

    def the_way_to_end_it(self, out, rc):  # as it says it
        way = re.search(r'python3 -I "\$S/count.py" end \w+$', out)
        self.assertEqual((rc, "has outlived it" in out, bool(way)), (3, True, True), out)
        return f'S="{self.S}"; {way[0]}'

    def begun(self, name):  # waits for the command of a run
        for _ in range(300):
            if os.path.exists(f"{self.S}/logs/{name}/started"): return time.sleep(0.5)
            time.sleep(0.1)
        self.fail(f"no run of {name} has begun")

    def runs(self, name):
        return Path(f"{self.S}/logs/{name}/runs.txt").read_text().splitlines()

    def test_a_real_fix_and_the_same_command_again(self):
        self.clones("F1", FLAKY.format(0.5), FLAKY.format(0))
        out, rc = self.count("F1")
        self.assertEqual((rc, "\nSHOWN: " in out, len(self.runs("F1"))), (0, True, 60), out)
        again, rc = self.count("F1")
        self.assertEqual((rc, again.splitlines()[-1], len(self.runs("F1"))), (0, out.splitlines()[-1], 60), again)
        other, rc = self.count("F1", command="true")
        self.assertEqual((rc, "the name of another count" in other), (2, True), other)

    def test_no_fix_and_a_hidden_failure(self):
        self.clones("F1", FLAKY.format(0.5), FLAKY.format(0.5))
        out, rc = self.count("F1")
        self.assertEqual((rc, "and shows the failure" in out, len(self.runs("F1")) < 60), (1, True, True), out)
        self.clones("F2", FLAKY.format(0.5), FLAKY.format(0.5))
        out, rc = self.count("F2", command="python3 -I t.py 2>&1 | cat")
        self.assertEqual((rc, "VOID: " in out), (2, True), out)

    def test_a_failure_of_every_second_run(self):
        every2 = f'import os, sys\nm = "{self.S}/tmp/mark"\nif os.path.exists(m):\n    os.remove(m); sys.exit("boom")\nopen(m, "w").close()\n'
        self.clones("F1", every2, every2)
        Path(f"{self.S}/tmp/mark").touch()  # by fixed turns, plain first, each run of plain would fail, and none of fixed
        out, rc = self.count("F1")
        self.assertEqual((rc, "NOT SHOWN: with the fix" in out), (1, True), out)

    def test_a_failure_that_stays_in_the_clone(self):
        once = 'import os, sys\nn = len(open(".n").read()) if os.path.exists(".n") else 0\nopen(".n", "a").write("x")\nif n >= 9: sys.exit("boom")\n'
        self.clones("F1", once, "")
        out, rc = self.count("F1")
        self.assertEqual((rc, "it came first in plain.10, and then in 50 of the 50 runs of plain after it, in 1 group in all" in out), (1, True), out)
        self.assertIn("./.n", Path(f"{self.S}/logs/F1/plain.11.files").read_text())

    def test_a_run_that_does_not_end(self):
        self.clones("F1", FLAKY.format(0.5), "import time; time.sleep(99)")
        out, rc = self.count("F1", limit=2)
        self.assertEqual((rc, "fixed.01 did not end" in out), (1, True), out)

    def test_a_condition(self):
        self.clones("TZ", *['import os, random, sys\nif os.environ.get("TZ") == "Asia/Tokyo" and random.random() < 0.6: sys.exit("boom")\n'] * 2,
                    arms=("with", "without"))
        out, rc = self.count("TZ", kind="condition", command='[ "$BT_ARM" = without ] || export TZ=Asia/Tokyo\npython3 -I t.py')
        self.assertEqual((rc, "without: 30 runs, 30 passed" in out), (0, True), out)

    def test_a_count_that_is_cut_short_goes_on(self):
        self.clones("F1", FLAKY.format(0.5), FLAKY.format(0))
        for sig in (signal.SIGTERM, signal.SIGKILL):
            p = self.start("F1"); time.sleep(4); p.send_signal(sig); out = p.communicate()[0]
            if sig == signal.SIGTERM: self.assertEqual((p.returncode, "NOT FINISHED" in out), (3, True), out)
        before = self.runs("F1")
        self.assertTrue(4 < len(before) < 60, str(before))
        out, rc = self.count("F1")
        self.assertEqual((rc, self.runs("F1")[:len(before)], len(self.runs("F1"))), (0, before, 60), out)

    def test_a_cut_that_hides_a_run_that_does_not_end(self):
        self.clones("F1", "", "import os, time\nif os.path.exists('hang'): time.sleep(99)\n")
        p = self.start("F1"); time.sleep(4); open(f"{self.S}/F1-fixed/clone/hang", "w").close(); time.sleep(14); p.kill(); p.wait()
        out, rc = self.count("F1")
        self.sh(self.the_way_to_end_it(out, rc))
        out, rc = self.count("F1")
        self.assertEqual((rc, "it counts as one that did not end" in out, "NOT SHOWN: with the fix" in out), (1, True, True), out)

    def test_what_a_run_that_was_cut_short_counts_as(self):
        for name, had, begun, ends in (("F1", 700, False, False), ("F2", 700, True, True), ("F3", 400, True, False)):  # more than the limit: it did not end
            self.clones(name, "print('boom')", "")  # the first run of plain ends the count
            L = Path(f"{self.S}/logs/{name}"); L.mkdir(parents=True)
            (L / "now.json").write_text(f'["fixed", 1, {had}]')
            if begun: (L / "started").touch()
            out, rc = self.count(name)
            self.assertEqual(("NOT SHOWN: with the fix, fixed.01 did not end" in out, "VOID" in out), (ends, not ends), out)

    def test_a_killed_count_leaves_no_two_runs_at_once(self):
        for name, env in (("F1", {"BT_BOX": "agreed"}), ("F2", {})):
            alone = f'import os, sys, time\nbusy = "{self.S}/tmp/busy-{name}"\ntry: os.close(os.open(busy, os.O_CREAT | os.O_EXCL))\n' \
                    'except OSError: sys.exit("two at once")\ntime.sleep(4); os.remove(busy)\n'
            self.clones(name, alone, alone)
            p = self.start(name, env=env); time.sleep(3); p.kill(); p.wait()
            p = self.start(name, env=env); time.sleep(11); p.terminate(); out = p.communicate()[0]
            self.assertTrue(self.runs(name) and all(r.split()[2] == "0" for r in self.runs(name)), out + str(self.runs(name)))

    def test_no_verdict_by_an_error(self):
        self.clones("F1", "print('boom')", "print('boom')")
        out, rc = self.count("F1", limit="ten")
        self.assertEqual((rc, "SECONDS" in out), (2, True), out)
        L = Path(f"{self.S}/logs/F1"); L.mkdir(parents=True); (L / "now.json").write_text(""); (L / "runs.txt").write_text("plain 1 x\n")
        out, rc = self.count("F1")
        self.assertEqual((rc, "NO VERDICT, by the error above" in out), (2, True), out)
        (L / "runs.txt").write_text("plain 1")  # half a line, and an empty now.json: a full disk, or a power cut
        for _ in "12":
            out, rc = self.count("F1")
            self.assertEqual((rc, "VOID: " in out), (2, True), out)

    def test_a_run_gets_the_signals_that_a_background_job_ignores(self):
        self.clones("F1", "print('boom')", "")  # the first run of plain ends the count
        out = self.sh(f'cd "{self.d}" && {{ nohup "{sys.executable}" -I "{self.S}/count.py" fix F1 boom <<< "python3 -I t.py; grep SigIgn /proc/self/status" > out 2>&1 & }}; wait; cat out "{self.S}"/logs/F1/plain.01.log')
        self.assertEqual(int(re.search(r"SigIgn:\s*(\w+)", out)[1], 16) & 0b111, 0, out)

    def test_what_a_run_leaves_running_is_ended_without_a_box_too(self):
        long = f"{random.uniform(90, 99):.6f}"  # its own, so that what another run of these tests left is not taken for this one's
        leaves = f"import subprocess; subprocess.Popen(['sleep', '{long}']); print('boom')\n"
        for name, env in (("F1", {"BT_BOX": "agreed"}), ("F2", {})):
            self.clones(name, leaves, leaves)
            out, rc = self.count(name, env=env)
            self.assertEqual((rc, "VOID" in out, self.sh(f"pgrep -xf 'sleep {long}' | wc -l").strip()), (2, True, "0"), out)

    def test_a_run_that_outlives_the_count_has_its_own_end(self):
        self.clones("F1", "import time; time.sleep(4)", "import time; time.sleep(4)")
        p = self.start("F1"); self.begun("F1"); p.kill(); p.wait(); time.sleep(5)
        p = self.start("F1"); time.sleep(3); p.terminate(); p.communicate()
        self.assertEqual([r.split()[2] for r in self.runs("F1")], ["0"])

    def test_a_run_that_outlives_the_count_and_is_ended_by_a_signal_is_made_again(self):
        for name, env in (("F1", {"BT_BOX": "agreed"}), ("F2", {})):
            self.clones(name, "import time; time.sleep(60)", "import time; time.sleep(60)")
            p = self.start(name, env=env); self.begun(name); p.kill(); p.wait()
            out, rc = self.count(name, env=env)
            self.the_way_to_end_it(out, rc)
            self.sh("for p in $(pgrep -f 'python3 -I t[.]py'); do case $(readlink /proc/$p/cwd) in \"$PWD\"/*) kill $p ;; esac; done; sleep 1")  # not that way
            self.assertEqual(Path(f"{self.S}/logs/{name}/ended").read_text().strip(), "143")
            p = self.start(name, env=env); time.sleep(3); p.terminate(); out = p.communicate()[0]
            self.assertEqual(([] if not os.path.exists(f"{self.S}/logs/{name}/runs.txt") else self.runs(name), "is run again" in out), ([], True), out)

    def test_a_run_that_outlives_the_count_has_a_time_limit_too(self):
        self.clones("F1", "import time; time.sleep(8)", "import time; time.sleep(8)")
        p = self.start("F1", limit=5); self.begun("F1"); p.kill(); p.wait(); time.sleep(8)
        p = self.start("F1", limit=5); time.sleep(3); p.terminate(); p.communicate()
        self.assertEqual(self.runs("F1")[0].split()[2], "none")

    def test_a_status_that_cannot_be_written_is_no_pass(self):
        for name, env in (("F1", {"BT_BOX": "agreed"}), ("F2", {})):
            self.clones(name, "", "")
            out, rc = self.count(name, env=env, command='ln -s "$BT_S/no such directory/x" "$BT_S/logs/%s/ended"; exit 7' % name)
            self.assertEqual((rc, "could not be written down" in out, os.path.exists(f"{self.S}/logs/{name}/runs.txt") and self.runs(name)), (3, True, []), out)

    def test_two_signals_still_end_the_run(self):
        long = f"{random.uniform(90, 99):.6f}"
        self.clones("F1", "", "")
        p = self.start("F1", env={"BT_BOX": "agreed"}, command=f"trap '' TERM; sleep {long}")
        self.begun("F1"); p.terminate(); time.sleep(0.4); p.terminate(); out = p.communicate()[0]
        self.assertEqual((p.returncode, "NOT FINISHED: cut short" in out, self.sh(f"pgrep -xf 'sleep {long}' | wc -l").strip()), (3, True, "0"), out)

    def test_what_is_ended_and_what_is_not(self):
        self.clones("F1", "import time; time.sleep(60)", "import time; time.sleep(60)")
        end = f'python3 -I "{self.S}/count.py" end F1; echo "status $?"'
        self.assertIn("NOTHING ENDED", self.sh(end))
        p = self.start("F1", env={"BT_BOX": "agreed"}); self.begun("F1")
        out = self.sh(end)  # its count.py runs
        self.assertEqual(("still running" in out, "status 2" in out, p.poll()), (True, True, None), out)
        p.kill(); p.wait()
        os.mkdir(self.d + "/no ps"); Path(self.d + "/no ps/ps").write_text("#!/bin/sh\nexit 127\n"); os.chmod(self.d + "/no ps/ps", 0o755)
        out, rc = self.count("F1", env={"BT_BOX": "agreed", "PATH": self.d + "/no ps:" + os.environ["PATH"]})
        self.assertEqual((rc, "this count is running, or a run that outlived it is" in out), (3, True), out)
        out = self.sh(end)
        self.assertEqual(("ENDED. " in out, "status 0" in out), (True, True), out)
        self.assertIn("NOTHING ENDED", self.sh(end))

    def test_a_time_limit_before_the_command_is_said(self):
        self.clones("F1", "", "")
        out, rc = self.count("F1", limit=0)
        self.assertEqual((rc, "did not come to the command in 0 seconds" in out), (2, True), out)

    def test_another_box_and_two_counts_at_once(self):
        self.clones("F1", FLAKY.format(0.5), FLAKY.format(0))
        p = self.start("F1"); time.sleep(2)
        out, rc = self.count("F1")
        self.assertEqual((rc, "this count is running" in out), (3, True), out)
        self.sh(f'. "{self.S}/layout.sh"; for i in $(seq 40); do boxed sleep 3 2> /dev/null && break; sleep 0.05; done', ok=False)
        out = p.communicate()[0]
        self.assertEqual((p.returncode, "fixed: 30 runs, 30 passed" in out), (0, True), out)

    def test_what_is_not_run(self):
        self.assertIn("is not a clone made with mkclone", self.count("F1")[0])
        self.clones("F1", "", "")
        for bad in ({"command": ""}, {"line": "("}, {"kind": "both"}):
            out, rc = self.count("F1", **bad)
            self.assertEqual((rc, os.path.exists(f"{self.S}/logs/F1/runs.txt")), (2, False), out)


def alone(test):
    r = subprocess.run([sys.executable, __file__, test], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print("ok  " if r.returncode == 0 else "FAIL", test, "" if r.returncode == 0 else "\n" + r.stdout, flush=True)
    return r.returncode


if __name__ == "__main__":
    if len(sys.argv) > 1: unittest.main()
    tests = [f"{c.__name__}.{n}" for c in (Judge, Count) for n in unittest.defaultTestLoader.getTestCaseNames(c)]
    with ThreadPoolExecutor(min(8, 2 * (os.cpu_count() or 1))) as pool: sys.exit(any(list(pool.map(alone, tests))))
