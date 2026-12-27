from pathlib import Path
from xml.etree import ElementTree as ET
from collections import Counter
import os, subprocess as sp, runpy, sys

root=Path.cwd()
tool=runpy.run_path("tools/test-linux-parsers")
scratch=root/".build/fresh-xpc"
report=root/"xpc.xml"
assert not scratch.exists() and not report.exists() and sys.platform=="win32"
mode=sys.argv[1]
print("Testing",mode)
sp.run(["swift","--version"],check=True)
cmd=["swift","test","--enable-swift-testing","--package-path","packages/TelegramXPC","--scratch-path",str(scratch),*tool["ALLOW_NEWER_VISUAL_STUDIO"],*tool["ONE_AT_A_TIME"],"--xunit-output",str(report),"--verbose"]
print(cmd)
assert "WIDGET_SANDBOX_DEBUG_UNOPTIMIZED" not in os.environ
p=sp.run(cmd,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
lines=p.stdout.splitlines()
passed=[l for l in lines if l.startswith("Test Case '") and " passed (" in l]
skips=[l for l in lines if l.startswith("Test Case '") and " skipped (" in l]
begun=[l.split("'")[1] for l in lines if l.startswith("Test Case '") and " started" in l]
finished=[l.split("'")[1] for l in passed+skips]
print("exit",p.returncode,"started",len(begun),"passed",len(passed),"skipped",len(skips),"unfinished",sorted(set(begun)-set(finished)))
in_tests=False
for line in lines:
    if 'Build complete!' in line: in_tests=True
    if in_tests or "error:" in line:
        if len(line)<900 and line.strip() and not any(x in line for x in ["0 tests in 0 suites","→ Swift","→ Testing","→ Target Platform","→ OS Version"]):
            print(line)
for f in tool["reports"](report):
    if not f.exists():
        print("Missing report",f.name)
        continue
    cases=list(ET.parse(f).iter("testcase"))
    print(f.name,"XML cases",len(cases),"classes",Counter(c.get("classname") for c in cases))
    for c in cases:
        if len(c):
            print("Detail",ET.tostring(c,encoding="unicode")[:900])
        print("case",c.get("classname"),c.get("name"))
sp.run(["git","diff","--exit-code","HEAD","--","packages","third-party","tools/test-linux-parsers","submodules"],check=True)
cases=[c for f in tool["reports"](report) if f.exists() for c in ET.parse(f).iter("testcase")]
bad=[c.get("name") for c in cases if len(c)]
print("Whole package",mode,len(cases),"unsuccessful",bad)
assert not skips and passed and len(cases)==len({(c.get("classname"),c.get("name")) for c in cases})==128
if mode=="before" and p.returncode!=0:
    assert bad==["testEveryLanguageReadsEverySnippet"]
    print("Reproduced the highlighting failure")
else:
    p.check_returncode()
    assert not bad
    print("Whole package",len(cases),"passed, zero skipped")
