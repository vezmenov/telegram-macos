import os
import re
import runpy
import shutil
import subprocess
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from pathlib import Path

runner = runpy.run_path("tools/test-linux-parsers")
platform = runner["PLATFORM"]
root = str(Path.cwd())
prefix = [] if platform == "windows" else ["docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}", "--env", "HOME=/tmp", "--volume", root + ":" + root, "--workdir", root, os.environ["SWIFT_IMAGE"]]
package = runner["ROOT"] / "packages" / "TelegramCallsCore"
assert not package.with_name(package.name + "." + platform).exists()
scratch = Path(".build", platform + "-parsers").absolute()
suite = "CallRulesTests"
manifest = runner["described"](package, scratch, prefix)
target, = [t for t in manifest["targets"] if t["name"] == suite]
folder = package / "Tests" / suite
files = [p for p in folder.rglob("*.swift") if p.name not in target["exclude"]]
expected = [test for p in files for test in re.findall(r"func (test\w+)\(", p.read_text(encoding="utf-8"))]
print("Included test files", sorted(p.name for p in files))
assert len(expected) == len(set(expected)) == 31
cases = [c for path in scratch.glob(suite + "*.xml") for c in ET.parse(path).iter("testcase")]
assert sorted(expected) == sorted(case.get("name") for case in cases)
assert all(all(c.find(t) is None for t in ("failure", "error", "skipped")) for c in cases)
with ExitStack() as cleanup:
    copy = runner["sibling_keeping_relative_paths"](package, cleanup)
    shutil.copytree(package, copy, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".build"), ignore_dangling_symlinks=True)
    source = (package / "Package.swift").read_text(encoding="utf-8")
    (copy / "Package.swift").write_text(runner["portable_manifest"](source, *runner["closure"](manifest, suite, platform)), encoding="utf-8")
    command = [*prefix, "swift", "test", "--enable-swift-testing", "--package-path", str(copy), "--scratch-path", str(scratch / suite), *runner["OPTIMIZED"], *runner["ALLOW_NEWER_VISUAL_STUDIO"], *runner["ONE_AT_A_TIME"], "--skip-build", "--verbose"]
    outcome = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=180)
    results = [line for line in outcome.stdout.splitlines() if "Test Case '" in line and " started " not in line]
    print(*results, sep="\n")
    passed = [m[1] for line in results if (m := re.search(r"\.(test\w+)' passed ", line))]
    if outcome.returncode or not passed:
        print(outcome.stdout[-1500:])
    assert outcome.returncode == 0 and sorted(passed) == sorted(expected) and len(results) == len(expected)
print("All", len(passed), "portable call rules passed with no skips. Source, xUnit and XCTest names match.")
