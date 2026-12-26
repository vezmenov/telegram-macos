import runpy
import subprocess
from pathlib import Path
from collections import Counter

tool = "tools/test-linux-parsers"
before = Path("tools/test-linux-parsers-original")
before.write_bytes(subprocess.check_output(["git","show","d3b037ae8ef8d2c7a22c3bc09031fe639a7759d4:" + tool]))
try:
    original = runpy.run_path(str(before))["SUITES"]
finally:
    before.unlink()
current = runpy.run_path(tool)["SUITES"]
for system in ["linux","windows"]:
    def enabled(entries):
        return [s['suite'] for s in entries if s.get('platform',system)==system]
    old, new = enabled(original), enabled(current)
    shards = [new[n::4] for n in range(4)]
    positions = [n+1 for n,part in enumerate(shards) if "LoomWidgetsTests" in part]
    print(system, "before", len(old), "after", len(new), "per shard", list(map(len,shards)), "widgets on", positions, flush=True)
    assert len(positions)==1, f"Expected one {system} shard with LoomWidgetsTests"
    assert Counter(sum(shards,[])) == Counter(old) + Counter(["LoomWidgetsTests"] if system == "windows" else [])
    assert len(new)==len(set(new))
    if system == "linux":
        assert old == new
    else:
        assert old == [x for x in new if x != "LoomWidgetsTests"]
