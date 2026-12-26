import runpy
import subprocess
from pathlib import Path
from collections import Counter

tool = "tools/test-linux-parsers"
before = Path("tools/test-linux-parsers-original")
before.write_bytes(subprocess.check_output(["git","show","38ec580c8062125a154114f7789dc124a7e13459:" + tool]))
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
    positions = [n+1 for n,part in enumerate(shards) if "LoomAppsTests" in part]
    print(system, "before", len(old), "after", len(new), "per shard", list(map(len,shards)), "app hosts on", positions, flush=True)
    assert len(positions)==1, f"Expected one {system} shard with LoomAppsTests"
    assert Counter(sum(shards,[])) == Counter(old) + Counter(["LoomAppsTests"] if system == "windows" else [])
    assert len(new)==len(set(new))
    if system == "linux":
        assert old == new
    else:
        assert old == [x for x in new if x != "LoomAppsTests"]
