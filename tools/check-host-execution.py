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
binaries = sorted({p.resolve() for p in suite.rglob("*PackageTests*" + (".exe" if windows else ".xctest")) if p.is_file()})
print("XCTest binaries", list(map(str, binaries)))
print("GPUI", [str(i) for i in suite.rglob("loom_gpui.*")])
print("Helpers", [str(i) for i in suite.rglob("loom-app-host.exe" if windows else "loom-app-host") if i.is_file()])
binary, = binaries
env = os.environ.copy()
env["PATH"] = str(binary.parent) + os.pathsep + env["PATH"]
cases = [c for path in build.glob("LoomAppsTests*.xml") for c in ET.parse(path).iter("testcase")]
print("SwiftPM xUnit cases", len(cases), "recorded skips", [c.get("name") for c in cases if c.find("skipped") is not None])
expected = {c.get("classname") + "/" + c.get("name") for c in cases if c.get("name", "").startswith("test")}
assert len(expected) == (43 if windows else 44)
passed, skipped, failed = [], [], []
for name in sorted(expected):
    test = name.split("/")[-1]
    result = subprocess.run([*prefix, str(binary), name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=90, env=env)
    lines = result.stdout.splitlines()
    matches = [s for s in lines if test in s and ("passed" in s or "skipped" in s)]
    if not result.returncode and matches:
        print(*matches, sep="\n")
        (skipped if any("skipped" in s for s in matches) else passed).append(test)
    else:
        print("Unexpected result", name, result.returncode, result.stdout[:1500])
        failed.append(test)
        if len(failed) == 3:
            break
print("Direct XCTest", len(passed), "passed", len(skipped), "skipped", len(failed), "failed")
print("Skipped", skipped)
print("Failed", failed)
assert not failed and len(passed) + len(skipped) == len(expected)
allowed = {"testAppHasAWindowThatFollowsClicksAndEndsTheAppWhenItCloses", "testRefusesSymlinks"} if windows else set()
assert set(skipped) <= allowed
assert {"testThemeChangeReachesTheRunningApp", "testDemoAppReadsTheChatListThroughTelegramAndOpensAChat", "testDeveloperToolsCreateRunEditInspectAndStopAnApp", "testRunningAChangedAppAsksAgainAndRestartsIt", "testUngrantedReadsGetNothingAndACrashedAppLeavesTelegramRunning"} <= set(passed)
