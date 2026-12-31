"""Writes one table for all shards. usage: summary.py <results folder>"""
import json
import re
import sys
from pathlib import Path

results = sorted((r for f in Path(sys.argv[1]).rglob("shard-*.json") for r in json.loads(f.read_text())),
                 key=lambda r: -r["seconds"])
logs = {f.stem: f.read_text(encoding="utf-8", errors="replace") for f in Path(sys.argv[1]).rglob("*.log")}
count = {"ok": 0, "FAIL": 0, "ERROR": 0, "skipped": 0}
failed = []
for name, log in logs.items():
    ran = re.search(r"^Ran (\d+) test", log, re.M)
    end = re.search(r"^(?:OK|FAILED)(?: \((.*)\))?$", log, re.M)
    numbers = dict(re.findall(r"(\w+)=(\d+)", (end and end[1]) or ""))
    bad = int(numbers.get("failures", 0)) + int(numbers.get("errors", 0))
    skipped = int(numbers.get("skipped", 0))
    count["FAIL"] += int(numbers.get("failures", 0))
    count["ERROR"] += int(numbers.get("errors", 0))
    count["skipped"] += skipped
    count["ok"] += max(0, (int(ran[1]) if ran else 0) - bad - skipped)
    failed += [f"{name}: {kind} {test}" for kind, test in re.findall(r"^(FAIL|ERROR): (\S+)", log, re.M)]
print(f"**Passed {count['ok']}, failed {count['FAIL']}, errors {count['ERROR']}, skipped {count['skipped']}**, "
      f"total {sum(r['seconds'] for r in results) // 60} min\n")
if failed:
    print("### Failed tests\n\n" + "\n".join(f"- `{line}`" for line in sorted(failed)) + "\n")
print("### Classes\n\n| Class | Seconds | Exit |\n|---|---|---|")
for r in results:
    print(f"| {r['class']} | {r['seconds']} | {r['exit']} |")
