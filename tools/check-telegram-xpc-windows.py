from pathlib import Path
from xml.etree import ElementTree as ET
from collections import Counter
import os, subprocess as sp, runpy, sys

root=Path.cwd()
tool=runpy.run_path("tools/test-linux-parsers")
scratch=root/".build/fresh-xpc"
report=root/"xpc.xml"
assert not scratch.exists() and not report.exists() and sys.platform=="win32"
sp.run(["swift","--version"],check=True)
cmd=["swift","test","--enable-swift-testing","--package-path","packages/TelegramXPC","--scratch-path",str(scratch),*tool["ALLOW_NEWER_VISUAL_STUDIO"],*tool["ONE_AT_A_TIME"],"--xunit-output",str(report),"--verbose"]
print(cmd)
p=sp.run(cmd,env=dict(os.environ,WIDGET_SANDBOX_DEBUG_UNOPTIMIZED="1"),stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
passed=[]
skips=[]
for line in p.stdout.splitlines():
    if line.startswith("Test Case '") and " passed (" in line: passed.append(line)
    if line.startswith("Test Case '") and " skipped (" in line: skips.append(line)
    if any(t in line for t in ["WidgetEngineRecoveryTests.","WidgetEngineTeardownTests."," skipped (","error:","Build complete!", "Assertion failed", "Exception Code:","Stack dump", "While running pass","No matching test"," failed (","unresolved external symbol"]) and len(line)<2500:
        print(line[:590])
print(p.stdout[-1400:])
print("XCTest passed",len(passed),"skipped",len(skips))
p.check_returncode()
cases=[c for f in tool["reports"](report) if f.exists() for c in ET.parse(f).iter("testcase")]
print("XML",len(cases),Counter(c.get("classname") for c in cases))
assert not any(c.find("skipped") is not None or c.find("failure") is not None or c.find("error") is not None for c in cases)
names={(c.get("classname"),c.get("name")) for c in cases}
engines=[(s,n) for s,n in names if s.endswith(("WidgetEngineRecoveryTests","WidgetEngineTeardownTests"))]
print("Widget engine tests",len(engines))
for s,n in sorted(engines): print("case",s,n)
assert len(names)==len(cases)==len(passed) and not skips
assert len(engines)==10 and len(cases)>10
assert all(any(n in line and s.split(".")[-1] in line for line in passed) for s,n in engines)
sp.run(["git","diff","--exit-code","--","packages","third-party","tools","submodules"],check=True)
