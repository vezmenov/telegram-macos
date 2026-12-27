from pathlib import Path
import runpy
import subprocess
import tempfile

source = Path("tools/test-linux-parsers")
base = "2619f0ee4c922f8c907ffa25ee96da1b6d573e83"
with tempfile.TemporaryDirectory() as temp:
    before = Path(temp, source.name)
    before.write_bytes(subprocess.check_output(["git", "show", base + ":" + str(source.as_posix())]))
    old = runpy.run_path(str(before))["SUITES"]
new = runpy.run_path(str(source))["SUITES"]
suite = "CallRulesTests"
for system in ("windows", "linux"):
    def shards(data):
        selected = [s for s in data if s.get("platform", system) == system]
        return [selected[i::4] for i in range(4)]
    def modules(groups):
        return [sorted(set(p for e in part for p in e["submodules"])) for part in groups]
    def names(data):
        return [s["suite"] for s in data if s.get("platform", system) == system]
    original, changed = names(old), names(new)
    groups = shards(new)
    found = [i for i, part in enumerate(groups, 1) if suite in [s["suite"] for s in part]]
    print(system, "before", len(original), "after", len(changed), "per shard", list(map(len,groups)), suite, found)
    assert changed.count(suite) == len(found) == 1
    assert len(changed) == len(set(changed))
    assert modules(shards(old)) == modules(groups)
    if system == "linux":
        assert original == changed
    else:
        assert original == [s for s in changed if s != suite]
print("All other suites retain their relative order. No shard needs an additional submodule.")
