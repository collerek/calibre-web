"""Runs one share of the calibre-web-test suite, every test class in its own process.

usage: run_shard.py <test folder> <shard index> <number of shards> <workers> <output folder>
"""
import ast
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CLASS_TIMEOUT = 45 * 60
TIMINGS = Path(__file__).with_name("timings.json")
# All optional requirements are installed, so the tests must not add and uninstall them for single classes
RUN_TESTS = """
import unittest, helper_func
helper_func.add_dependency = helper_func.remove_dependency = lambda *args, **kwargs: None
unittest.main(module=None)
"""


def find_classes(test_dir):
    """Yields (name, number of tests) without importing the modules."""
    for file in sorted(test_dir.glob("test_*.py")):
        if "gdrive" in file.stem:  # needs a real Google account
            continue
        for node in ast.parse(file.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.ClassDef):
                tests = sum(isinstance(n, ast.FunctionDef) and n.name.startswith("test") for n in node.body)
                if tests:
                    yield f"{file.stem}.{node.name}", tests


def split(classes, shards):
    """Longest first, always to the shard with the least work. Without a measured time 40 s per test are assumed."""
    timings = json.loads(TIMINGS.read_text()) if TIMINGS.exists() else {}
    work = sorted(((timings.get(name, 40 * tests), name) for name, tests in classes), reverse=True)
    result = [[0, []] for _ in range(shards)]
    for seconds, name in work:
        target = min(result, key=lambda shard: shard[0])
        target[0] += seconds
        target[1].append(name)
    return [names for _, names in result]


def run_class(name, test_dir, out_dir, worker):
    env = {**os.environ, "TEST_WORKER_ID": str(worker), "TESTRUN": "1", "PYTHONUNBUFFERED": "1"}
    start = time.monotonic()
    with open(out_dir / f"{name}.log", "w", encoding="utf-8") as log:
        try:
            code = subprocess.run([sys.executable, "-W", "ignore", "-c", RUN_TESTS, "-v", name], cwd=test_dir, env=env,
                                  stdout=log, stderr=subprocess.STDOUT, timeout=CLASS_TIMEOUT).returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
    result = {"class": name, "exit": code, "seconds": round(time.monotonic() - start)}
    # unittest exits with 5 if every test was skipped
    print(f"{'ok' if code in (0, 5) else 'FAILED'} {name} {result['seconds']} s (exit {code})", flush=True)
    if code not in (0, 5):
        text = (out_dir / f"{name}.log").read_text(encoding="utf-8", errors="replace")
        details = text[text.find("=" * 70):] if "=" * 70 in text else text[-3000:]
        print(f"::group::Details of {name}\n{details[:20000]}\n::endgroup::", flush=True)
    return result


def main():
    test_dir, out_dir = Path(sys.argv[1]).resolve(), Path(sys.argv[5]).resolve()
    shard, shards, workers = (int(value) for value in sys.argv[2:5])
    out_dir.mkdir(parents=True, exist_ok=True)
    names = split(list(find_classes(test_dir)), shards)[shard]
    print(f"{len(names)} classes: {', '.join(names)}", flush=True)
    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(lambda job: run_class(job[1], test_dir, out_dir, job[0]), enumerate(names)))
    (out_dir / f"shard-{shard}.json").write_text(json.dumps(results, indent=1))
    sys.exit(any(result["exit"] not in (0, 5) for result in results))


if __name__ == "__main__":
    main()
