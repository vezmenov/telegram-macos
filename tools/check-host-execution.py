import os
import pathlib
import subprocess
import sys
import xml.etree.ElementTree as ET

windows = sys.platform == "win32"
platform = "windows" if windows else "linux"
build = pathlib.Path(".build", platform + "-parsers").absolute()
suite = build / "LoomAppsTests"
root = str(pathlib.Path.cwd())
prefix = [] if windows else ["docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}", "--env", "HOME=/tmp", "--volume", root + ":" + root, "--workdir", root, os.environ["SWIFT_IMAGE"]]
helper, = [i for i in suite.rglob("loom-app-host.exe" if windows else "loom-app-host") if i.is_file()]
print("App host", helper)
print("GPUI", [str(i) for i in suite.rglob("loom_gpui.*")])
print("Test products", sorted(i.name for i in helper.parent.iterdir() if "test" in i.name.lower()))
cases = [c for path in build.glob("LoomAppsTests*.xml") for c in ET.parse(path).iter("testcase")]
print("SwiftPM xUnit cases", len(cases), "recorded skips", [c.get("name") for c in cases if c.find("skipped") is not None])
expected = {c.get("classname") + "/" + c.get("name") for c in cases if c.get("name", "").startswith("test")}
assert len(expected) == (43 if windows else 44)
from contextlib import ExitStack
import runpy
import shutil

runner = runpy.run_path("tools/test-linux-parsers")
entry, = [entry for entry in runner["SUITES"] if entry["suite"] == "LoomAppsTests"]
package = runner["ROOT"] / "packages" / entry["package"]
manifest = (package / "Package.swift").read_text(encoding="utf-8")
targets, products, packages = runner["closure"](runner["described"](package, build, prefix), entry["suite"], platform)
with ExitStack() as cleanup:
    copy = runner["sibling_keeping_relative_paths"](package, cleanup)
    shutil.copytree(package, copy, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".build"), ignore_dangling_symlinks=True)
    manifest = runner["redirected"](manifest, runner["staged_app_data"](entry, products, build, prefix, cleanup))
    (copy / "Package.swift").write_text(runner["portable_manifest"](manifest, targets, products, packages), encoding="utf-8")
    command = [*prefix, "swift", "test", "--enable-swift-testing", "--package-path", str(copy), "--scratch-path", str(suite), *runner["ALLOW_NEWER_VISUAL_STUDIO"], *runner["ONE_AT_A_TIME"], "--skip-build", "--verbose"]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=380)
    lines = result.stdout.splitlines()
    for line in lines:
        if "Test Case " in line or "skipped" in line.lower() or "error:" in line or "Test run with " in line:
            print(line[:550])
    if result.returncode:
        print(result.stdout[-2000:])

def outcome(test, lines):
    for line in lines:
        if test in line and "Test Case " in line:
            for state in ("passed", "skipped", "failed"):
                if " " + state + " " in line:
                    return state

names = {name.split("/")[-1]: name for name in expected}
assert len(names) == len(expected)
results = {test: outcome(test, lines) for test in names}
if None in results.values():
    print("Seeking missing results directly", [test for test in results if not results[test]])
    files = [p for p in helper.parent.rglob("*") if p.is_file() and "test" in p.name.lower() and (p.suffix == ".exe" if windows else os.access(p, os.X_OK) and ".so" not in p.name)]
    print("Test executables", list(map(str, files)))
    for binary in files:
        listing = subprocess.run([*prefix, str(binary), "--list-tests"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=45)
        if "LoomAppsSmokeTests" not in listing.stdout:
            print(listing.stdout[:300])
            continue
        for test, name in sorted(names.items()):
            if results[test]:
                continue
            replay = subprocess.run([*prefix, str(binary), name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=60)
            print(replay.stdout[:900])
            results[test] = outcome(test, replay.stdout.splitlines()) if not replay.returncode else "failed"
        break
passed = sorted(test for test in results if results[test] == "passed")
skipped = sorted(test for test in results if results[test] == "skipped")
failed = sorted(set(names) - set(passed) - set(skipped))
print("XCTest runtime", len(passed), "passed", len(skipped), "skipped", len(failed), "failed or unverified")
print("Skipped", skipped)
print("Failed or unverified", failed)
assert not failed and len(passed) + len(skipped) == len(expected)
allowed = {"testAppHasAWindowThatFollowsClicksAndEndsTheAppWhenItCloses", "testRefusesSymlinks"} if windows else set()
assert set(skipped) <= allowed
assert {"testThemeChangeReachesTheRunningApp", "testDemoAppReadsTheChatListThroughTelegramAndOpensAChat", "testDeveloperToolsCreateRunEditInspectAndStopAnApp", "testRunningAChangedAppAsksAgainAndRestartsIt", "testUngrantedReadsGetNothingAndACrashedAppLeavesTelegramRunning"} <= set(passed)
