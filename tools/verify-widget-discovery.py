from pathlib import Path
import os, re, runpy, shlex, sys
import subprocess as sp
from xml.etree import ElementTree as ET
root=Path.cwd()
windows=sys.platform=="win32"
platform="windows" if windows else "linux"
prefix=[] if windows else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--volume",f"{root}:{root}","--workdir",str(root),os.environ["SWIFT_IMAGE"]]
package=root/"packages/WidgetRenderXPC"
suite="WidgetRenderProcessTests"
helper="WidgetHelperProcessTests"
runner=[sys.executable,"-X","utf8","-IBu","tools/test-linux-parsers"]
assert "WIDGET_SANDBOX_DEBUG_UNOPTIMIZED" not in os.environ
old,new=([e for e in runpy.run_path("tools/"+file)["SUITES"] if e.get("platform",platform)==platform] for file in ("baseline-parsers","test-linux-parsers"))
print("Suites",platform,len(old),len(new),"shard",next(i%4+1 for i,e in enumerate(new) if e["suite"]==suite))
assert [e["suite"] for e in old]==[e["suite"] for e in new if not (windows and e["suite"]==suite)]
command=runner.copy()
command[-1]="tools/baseline-parsers"
prior=sp.run([*command,"--submodules",suite],text=True,stdout=sp.PIPE,stderr=sp.STDOUT)
print("Before",prior.returncode,prior.stdout[-160:])
assert (prior.returncode==2 and f"unknown suite: {suite}" in prior.stdout) if windows else prior.returncode==0
sources=sp.check_output([*runner,"--submodules",suite],text=True).splitlines()
print("After",sources)
assert sources==["packages/Loom","third-party/widget-sandbox"]

def verify(path,expected):
    files=[f for f in (path,path.with_name(path.stem+"-swift-testing.xml")) if f.exists()]
    cases=[c for p in files for c in ET.parse(p).iter("testcase")]
    print("XML cases",len(cases),"from",files)
    for c in cases:
        if helper in c.get("classname","") or len(c):
            print(c.get("classname"),c.get("name"),[t.tag for t in c])
    names={(c.get("classname"),c.get("name")) for c in cases}
    assert not any(c.find("skipped") is not None or c.find("failure") is not None or c.find("error") is not None for c in cases)
    assert len(cases)==len(names)==expected and sum(helper in n[0] for n in names)==6

if __name__=="__main__":
    test=sp.run([*runner,suite,"--prefix",shlex.join(prefix)],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
    if test.returncode:
        for line in test.stdout.splitlines():
            if any(t in line for t in ["error:", "failed (","Assertion failed", "Exception Code:","Stack dump","While running pass", "No matching test"," skipped ("]):
                print(line[:590])
    print(test.stdout[-3000:])
    test.check_returncode()
    assert re.search(r"[|] WidgetRenderProcessTests [|].+[|] 6 [|] [0-9]+ [|] passed [|]",test.stdout)
    verify(root/".build"/(platform+"-parsers")/(suite+".xml"),6)
sp.run(["git","diff","--exit-code","--","packages","third-party","tools"],check=True)
