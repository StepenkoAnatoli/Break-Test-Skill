#!/usr/bin/env python3
"""Light STE-style checker for Markdown instruction files.

Based on the writing rules of ASD-STE100 (Simplified Technical English).
It is a heuristic: it reports candidates for a person to review. It never
fails the build. Exit code is always 0.

Checks:
  - sentence length: max 20 words in list items (steps), 25 elsewhere
  - passive voice ("is/are/was/were/be/been" + past participle)
  - two instructions joined with ';'
  - one concept written with different words (synonym groups)

Skips frontmatter, fenced code, inline code, headings, tables and
blockquotes (examples).

Usage:
  python3 tools/ste_check.py SKILL.md [MORE.md ...]
On GitHub Actions (GITHUB_ACTIONS=true) each issue is also printed as a
::warning annotation, so it shows on the changed lines of a pull request.
"""
import os
import re
import sys
from collections import Counter

BE = r"\b(is|are|was|were|be|been|being)\b"
PART = r"\b(\w+ed|done|run|made|kept|written|given|taken|shown|found|built|set|known)\b"
PASSIVE = re.compile(BE + r"\s+(?:\w+ly\s+)?" + PART, re.I)
SYNONYMS = [
    ("retain", "keep"),
    ("verify", "validate"),
    ("repro", "reproduction"),
    ("approximately", "roughly"),
]
GITHUB = os.environ.get("GITHUB_ACTIONS") == "true"


def sentences(text):
    lines = text.splitlines()
    skip_until = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                skip_until = i + 1
                break
    in_code = False
    for n, line in enumerate(lines, 1):
        if n <= skip_until:
            continue
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code or not line.strip() or line.lstrip().startswith(("#", "|", ">")):
            continue
        procedural = bool(re.match(r"\s*(\d+\.|-)\s", line))
        clean = re.sub(r"`[^`]*`", "CODE", line)
        clean = re.sub(r"\*\*|\[|\]\([^)]*\)", "", clean)
        clean = re.sub(r"^\s*(\d+\.|-)\s+", "", clean)
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", clean):
            if s.strip():
                yield n, procedural, s.strip()


def warn(path, line, msg):
    print(f"  {path}:{line}: {msg}")
    if GITHUB:
        print(f"::warning file={path},line={line},title=STE::{msg}")


def check(path):
    text = open(path, encoding="utf-8").read()
    words = Counter()
    total = issues = 0
    for n, proc, s in sentences(text):
        total += 1
        wc = len(s.split())
        limit = 20 if proc else 25
        if wc > limit:
            warn(path, n, f"sentence has {wc} words (limit {limit}): {s[:80]}")
            issues += 1
        if PASSIVE.search(s):
            warn(path, n, f"passive voice, say who does it: {s[:80]}")
            issues += 1
        if ";" in s:
            warn(path, n, f"';' joins two statements, split them: {s[:80]}")
            issues += 1
        for w in re.findall(r"[a-z]+", s.lower()):
            words[w] += 1
    for group in SYNONYMS:
        used = {g: sum(c for w, c in words.items() if w.startswith(g)) for g in group}
        used = {k: v for k, v in used.items() if v}
        if len(used) > 1:
            warn(path, 1, f"one concept, several words, pick one: {used}")
            issues += 1
    print(f"{path}: {total} sentences, {issues} STE warnings")


def main(paths):
    if not paths:
        print(__doc__)
        return
    for p in paths:
        check(p)


if __name__ == "__main__":
    main(sys.argv[1:])
    sys.exit(0)
