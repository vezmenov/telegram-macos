import os
import re
import runpy
import shutil
import subprocess as sp
import sys
import xml.etree.ElementTree as ET
from contextlib import ExitStack
from pathlib import Path

runner=runpy.run_path("tools/test-linux-parsers")
platform=runner["PLATFORM"]
root=str(Path.cwd())
prefix=[] if platform=="windows" else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--volume",root+":"+root,"--workdir",root,os.environ["SWIFT_IMAGE"]]
suite=sys.argv[1]
entry,=[s for s in runner["SUITES"] if s["suite"]==suite]
package=runner["ROOT"]/"packages"/entry["package"]
library="tlottie" if entry.get("tlottie") else "loom_media"
path=Path("core-xprojects",library.replace("_","-"),"build",library+".lib" if platform=="windows" else "lib"+library+".a")
print("Native library",path,path.stat().st_size)
assert path.stat().st_size>0
scratch=Path(".build",platform+"-parsers").absolute()
report=scratch/(suite+".xml")
cases=[case for f in runner["reports"](report) if f.exists() for case in ET.parse(f).iter("testcase")]
print("Results in XML",len(cases))
assert cases and all(c.find("error") is None and c.find("failure") is None for c in cases)
manifest=runner["described"](package,scratch,prefix)
with ExitStack() as cleanup:
    copy=runner["sibling_keeping_relative_paths"](package,cleanup)
    shutil.copytree(package,copy,dirs_exist_ok=True,ignore=shutil.ignore_patterns(".build"),ignore_dangling_symlinks=True)
    source=(package/"Package.swift").read_text(encoding="utf-8")
    (copy/"Package.swift").write_text(runner["portable_manifest"](source,*runner["closure"](manifest,suite,platform)),encoding="utf-8")
    command=[*prefix,"swift","test","--enable-swift-testing","--package-path",str(copy),"--scratch-path",str(scratch/suite),*runner["OPTIMIZED"],*runner["ALLOW_NEWER_VISUAL_STUDIO"],*runner["ONE_AT_A_TIME"],"--skip-build","--verbose"]
    result=sp.run(command,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace",timeout=420)
    tests=re.findall(r"^Test Case '([^']+)' (passed|failed|skipped) ",result.stdout,re.M)
    for name,status in tests:
        print("OUTCOME",status,name)
    print("XCTest",suite,[(key,sum(t[1]==key for t in tests)) for key in ("passed","failed","skipped")])
    if result.returncode or not tests:
        print(result.stdout[-1900:])
    assert not result.returncode and tests
    assert sorted(t[0].split(".")[-1] for t in tests)==sorted(c.get("name") for c in cases)
