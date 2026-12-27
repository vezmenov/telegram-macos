import os
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys
import xml.etree.ElementTree as ET

windows = sys.platform == "win32"
platform = "windows" if windows else "linux"
args = ["LoomAppsTests"]
if not windows:
    root = str(Path.cwd())
    args += ["--prefix", shlex.join(["docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}", "--env", "HOME=/tmp", "--volume", root + ":" + root, "--workdir", root, os.environ["SWIFT_IMAGE"]])]

def run(script):
    command=[sys.executable,"-X","utf8","-IBu","tools/"+script,*args]
    print("Running",script,flush=True)
    result=sp.run(command,stdout=sp.PIPE,stderr=sp.STDOUT,encoding="utf-8",errors="replace",timeout=1200)
    if result.returncode:
        print("\n".join(line[:500] for line in result.stdout.splitlines() if "error:" in line)[:3500])
        print(result.stdout[-3800:])
        raise SystemExit(result.returncode)
    lines=result.stdout.splitlines()
    for line in lines:
        if line.startswith(("| LoomAppsTests |", "Swift version", "Build complete!", "Test Case '")):
            print(line)
    count,=[int(line.split("|")[3].strip()) for line in lines if line.startswith("| LoomAppsTests |")]
    reports=Path(".build",platform+"-parsers").glob("LoomAppsTests*.xml")
    cases=[case for report in reports for case in ET.parse(report).iter("testcase")]
    assert all(c.find("failure") is None and c.find("error") is None for c in cases)
    names=sorted((c.get("classname",""),c.get("name")) for c in cases)
    skipped=re.findall(r"^Test Case '(.+)' skipped \(",result.stdout,re.M)
    print("XML entries", len(names), "reported", count, "runtime skips", skipped)
    return names, count, skipped

before=run("baseline-parsers")
after=run("test-linux-parsers")
assert before[0]==after[0] and len(set(after[0]))==len(after[0])
assert before[1]==len(before[0]) and before[1]==after[1]+len(after[2])
if windows:
    window="testAppHasAWindowThatFollowsClicksAndEndsTheAppWhenItCloses"
    skipped={name.split(".")[-1] for name in after[2]}
    assert window in skipped and skipped<={window,"testRefusesSymlinks"}
else:
    assert not after[2]
assert after[1]>0
print("Matched all case names",platform,before[1],"to",after[1])
sp.run(["git","diff","--exit-code","--","packages","tools/test-linux-parsers"],check=True)
