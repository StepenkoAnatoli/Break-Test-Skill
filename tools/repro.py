"""Validate a recorded regression experiment without running the supplied commands."""
import json
import sys


def check(r):
    if not all(isinstance(r[k],str) and r[k].strip() for k in ("probe","gate","signature","input")):
        raise ValueError("Describe the commands, input and observed failure")
    expected = {"baseline_gate":0,"repro":1,"repeat":1,"fixed":0,"fixed_gate":0}
    for key,code in expected.items():
        row = r[key]
        if type(row["exit"]) is not int or row["exit"]!=code:
            return False
        if not isinstance(row["evidence"],str) or not row["evidence"].strip():
            return False
        if row["command"]!=r["gate" if key.endswith("gate") else "probe"]:
            return False
        if code and r["signature"] not in row["evidence"]:
            return False
    return True


if __name__=="__main__":
    sys.exit(0 if check(json.load(sys.stdin)) else 1)
