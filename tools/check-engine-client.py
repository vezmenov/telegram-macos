from pathlib import Path
import os, re, runpy, shlex, sys, json
from xml.etree import ElementTree as ET
import subprocess as sp

root=Path.cwd()
windows=sys.platform=="win32"
platform="windows" if windows else "linux"
prefix=[] if windows else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--volume",f"{root}:{root}","--workdir",str(root),os.environ["SWIFT_IMAGE"]]
package=root/"packages/TelegramXPC"
sandbox="third-party/widget-sandbox"
client="WidgetEngineXPC"
suite=client+"Tests"
tool=runpy.run_path("tools/test-linux-parsers")
scratch=root/".build/probe-engine"
scratch.mkdir(parents=True,exist_ok=True)
if sys.argv[1]=="target":
    flags=["-Xcxx","-D_ALLOW_COMPILER_AND_STL_VERSION_MISMATCH","--disable-index-store"] if windows else []
    env=dict(os.environ,WIDGET_SANDBOX_DEBUG_UNOPTIMIZED="1") if windows else None
    sp.run([*prefix,"swift","build","--manifest-cache","none","--package-path",str(package),"--scratch-path",str(scratch/"real"),"--target",client,*flags],check=True,env=env)
    files=[f for f in (scratch/"real").rglob(client+".swiftmodule") if f.is_file()]
    print("Actual client modules",files)
    assert files
    sys.exit()

manifest=package/"Package.swift"
new=manifest.read_bytes()
old=sp.check_output(["git","show","HEAD~2:packages/TelegramXPC/Package.swift"])
for step in ["empty","populated"]:
    if step=="empty":
        assert Path(sandbox).is_dir() and not Path(sandbox,"Package.swift").exists()
    else:
        sp.run(["git","-c","url.https://github.com/.insteadOf=git@github.com:","submodule","update","--init","--depth","1","--",sandbox],check=True)
        sp.run(["git","submodule","status","packages/Loom",sandbox],check=True)
    data=[]
    try:
        for title,content in [("before",old),("after",new)]:
            manifest.write_bytes(content)
            m=tool["described"](package,scratch,prefix)
            targets={t['name']:t for t in m['targets']}
            products={p['name']:p for p in m['products']}
            print(step,title,"client present",client in products,"targets",[t for t in targets if "Widget" in t])
            assert ("WidgetEngineServer" not in targets) and "WidgetServiceServer" not in targets
            expected=step=="populated" and (not windows or title=="after")
            assert (client in products)==(client in targets)==(suite in targets)==expected
            data.append((targets,products))
    finally:
        manifest.write_bytes(new)
    for i in [0,1]:
        a,b=[d[i] for d in data]
        assert a=={k:v for k,v in b.items() if k in a}
        if not windows or step=="empty":
            assert a==b
        else:
            assert set(b)-set(a)==({client,suite} if i==0 else {client})
targets,products,packages=tool["closure"](m,suite,platform)
print("Closure",targets,packages)
assert "WidgetSandbox" in packages
before,after=([e for e in runpy.run_path('tools/'+s)["SUITES"] if e.get('platform',platform)==platform] for s in ["baseline-parsers","test-linux-parsers"])
assert [e["suite"] for e in before]==[e["suite"] for e in after if not (windows and e["suite"]==suite)]
print("Suite counts",len(before),len(after))
if windows:
    p=sp.run([sys.executable,"-X","utf8","-IB","tools/baseline-parsers","--submodules",suite],text=True,stdout=sp.PIPE,stderr=sp.STDOUT)
    print(p.stdout[-185:])
    assert p.returncode==2 and f"unknown suite: {suite}" in p.stdout
result=sp.run([sys.executable,"-X","utf8","-IBu","tools/test-linux-parsers",suite,"--prefix",shlex.join(prefix)],text=True,encoding="utf-8",errors="replace",stdout=sp.PIPE,stderr=sp.STDOUT)
if result.returncode:
    for l in result.stdout.splitlines():
        if any(s in l for s in ["error:","Assertion failed","failed (","Stack dump:","Exception Code:","While running pass","No matching test"]):
            print(l[:580])
print(result.stdout[-2700:])
result.check_returncode()
assert re.search(r"[|] WidgetEngineXPCTests [|].+[|] 10 [|] [0-9]+ [|] passed [|]",result.stdout)
files=tool["reports"](root/".build"/(platform+"-parsers")/(suite+".xml"))
cases=[c for p in files if p.exists() for c in ET.parse(p).iter("testcase")]
assert all(not any(c.find(key) is not None for key in ("failure","error","skipped")) for c in cases)
names=sorted({c.get("name") for c in cases})
print("XML",len(cases),len(names))
for n in names:print("case",n)
assert len(names)==len(cases)==10
sp.run(["git","diff","--exit-code","--","packages","third-party","tools"],check=True)
