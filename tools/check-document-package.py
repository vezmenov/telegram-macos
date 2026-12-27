from pathlib import Path
import os, runpy, sys, shlex
import subprocess as sp
from xml.etree import ElementTree as ET
from collections import Counter

root=Path.cwd()
windows=sys.platform=="win32"
platform="windows" if windows else "linux"
prefix=[] if windows else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--volume",f"{root}:{root}","--workdir",str(root),"swift-packages"]
package="DocumentXPC"
tool=runpy.run_path("tools/test-linux-parsers")
report=root/"document.xml"

if sys.argv[1]=="build":
    scratch=root/".build"/(platform+"-packages")/package
    assert not scratch.exists()
    cmd=[sys.executable,"-X","utf8","-IBu","tools/test-linux-packages",package,"--base","HEAD^","--prefix",shlex.join(prefix)]
else:
    scratch=root/".build/fresh-document"
    assert not scratch.exists()
    cmd=[*prefix,"swift","test","--enable-swift-testing","--package-path","packages/"+package,"--scratch-path",str(scratch),*tool["ALLOW_NEWER_VISUAL_STUDIO"],*tool["ONE_AT_A_TIME"],"--xunit-output",str(report),"--verbose"]
print(shlex.join(cmd))
p=sp.run(cmd,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
lines=p.stdout.splitlines()
passed=[l for l in lines if l.startswith("Test Case '") and " passed (" in l]
skips=[l for l in lines if l.startswith("Test Case '") and " skipped (" in l]
for line in lines:
    if any(t in line for t in [" skipped (","error:","Build complete!", "Assertion failed", "Exception Code:","Stack dump", "While running pass","No matching test"," failed (","unresolved external symbol","Swift version","| DocumentXPC |"]) and len(line)<2500:
        print(line[:590])
print(p.stdout[-1800:])
p.check_returncode()
if sys.argv[1]=="build":
    assert "1 of 1 packages build whole." in p.stdout
    for target in ["DocumentService","DocumentFastService","DocumentRecognitionService","DocumentXPC","DocumentPortableServer","DocumentIcons","DocumentPDF"]:
        filename=target+((".exe" if windows else "") if target.endswith("Service") else ".swiftmodule")
        files=[f for f in scratch.rglob(filename) if f.is_file() and f.stat().st_size>0]
        print("Built",target,[(str(f.relative_to(scratch)),f.stat().st_size) for f in files][:2])
        assert files
else:
    cases=[c for f in tool["reports"](report) if f.exists() for c in ET.parse(f).iter("testcase")]
    print("XML cases",len(cases),"passed individually",len(passed),"skips",len(skips))
    print("Test classes",Counter(c.get("classname") for c in cases))
    assert not any(c.find("failure") is not None or c.find("error") is not None for c in cases)
    assert len(cases)>0 and passed
sp.run(["git","diff","--exit-code","--","packages","third-party","tools"],check=True)
