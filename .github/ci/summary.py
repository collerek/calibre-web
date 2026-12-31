"""Writes one table for all shards. usage: summary.py <results folder>"""
import json
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

folder = Path(sys.argv[1])
classes = sorted((r for f in folder.rglob("shard-*.json") for r in json.loads(f.read_text())), key=lambda r: -r["seconds"])
count = {"passed": 0, "failed": 0, "skipped": 0}
failed, tests = [], []
for file in folder.rglob("*.xml"):
    names = {}
    for case in ElementTree.parse(file).iter("testcase"):
        # A test which fails and whose teardown fails as well is listed twice
        state = "failed" if case.find("failure") is not None or case.find("error") is not None else \
            "skipped" if case.find("skipped") is not None else "passed"
        name = f"{file.stem}.{case.get('name')}"
        if names.get(name) != "failed":
            names[name] = state
        tests.append((float(case.get("time", 0)), name))
    for name, state in names.items():
        count[state] += 1
        if state == "failed":
            failed.append(name)
missing = [r["class"] for r in classes if not list(folder.rglob(f"{r['class']}.xml"))]
print("**" + ", ".join(f"{state} {number}" for state, number in count.items()) + "**, "
      f"total {sum(r['seconds'] for r in classes) // 60} min\n")
if missing:
    print("No results: " + ", ".join(missing) + "\n")
if failed:
    print("### Failed tests\n\n" + "\n".join(f"- `{name}`" for name in sorted(failed)) + "\n")
print("### Slowest tests\n\n| Test | Seconds |\n|---|---|")
for seconds, name in sorted(tests, reverse=True)[:15]:
    print(f"| {name} | {seconds:.0f} |")
print("\n### Classes\n\n| Class | Seconds | Exit |\n|---|---|---|")
for r in classes:
    print(f"| {r['class']} | {r['seconds']} | {r['exit']} |")
