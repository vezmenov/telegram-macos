from pathlib import Path
import os, re, runpy, shlex, sys, subprocess as sp
from xml.etree import ElementTree as ET

root=Path.cwd()
windows=sys.platform=="win32"
platform="windows" if windows else "linux"
assert not os.environ.get("TELEGRAM_ENGINE")
package=root/"packages/FoundationUtils"
updates,blur="AppUpdatesTests","FastBlurTests"
tool=root/"tools/test-linux-parsers"
defaults=runpy.run_path(str(tool))
prefix=[] if windows else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--volume",f"{root}:{root}","--workdir",str(root),os.environ["SWIFT_IMAGE"]]
python=[sys.executable,"-X","utf8","-Bu"]
scratch=root/".build"/(platform+"-parsers")
prior=root.parent/"prior-runner"
prior.write_bytes(sp.check_output(["git","show","46cd6f7f0:tools/test-linux-parsers"]))
def capture(args):
    return sp.run(args,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
def expected(suite):
    names=[n for src in (package/"Tests"/suite).glob("*.swift") for n in re.findall(r"\bfunc (test\w+)\(",src.read_text(encoding="utf-8"))]
    if suite==updates and windows:
        source=(package/"Tests"/updates/"AppUpdatesTests.swift").read_text(encoding="utf-8")
        for name in ("testRefusesLinks","testAPathThatLeavesTheFolderIsRefused"):
            assert "#if !os(Windows)\n    func "+name+"(" in source
            names.remove(name)
            print(name,"is guarded by #if !os(Windows)")
    if suite=="FoundationUtilsTests" and not windows:
        names.remove("testOldDatesFollowTheClockOfTheirYear")
        names.remove("testAnUnknownZoneAndExtremeDatesFallBackToUTC")
    assert len(set(names))==len(names)=={updates:17 if windows else 19,blur:2,"FoundationUtilsTests":54 if windows else 52}[suite]
    return set(names)
def report(path):
    cases=[c for f in defaults["reports"](path) if f.exists() for c in ET.parse(f).iter("testcase")]
    print("XML",path.name,"total",len(cases),"unsuccessful",[(c.get("name"),c[0].tag) for c in cases if len(c)])
    names=[c.get("name") for c in cases]
    assert len(names)==len(set(names)) and all(len(c)==0 for c in cases)
    return set(names)
assert not (root/"packages/Loom/Package.swift").is_file()
old=runpy.run_path(str(prior))["SUITES"]
new=defaults["SUITES"]
assert old==new[:-2]
def active(entries):
    return [s for s in entries if s.get("platform",platform)==platform]
for shard in range(4):
    a=active(old)[shard::4]
    b=active(new)[shard::4]
    modules=sorted({m for s in b for m in s["submodules"]})
    assert b[:len(a)]==a
    assert modules==sorted({m for s in a for m in s["submodules"]})
    assert sp.check_output(python+[str(tool),"--submodules","--shards","4","--shard",str(shard+1)],text=True).splitlines()==modules
    print("Shard",shard+1,len(a),"to",len(b),"same submodules",modules)
print(platform,"suite count",len(active(old)),"to",len(active(new)))
for target in (updates,blur):
    p=capture(python+[str(prior),target,"--submodules"])
    print("Before",p.returncode,p.stdout.splitlines()[-1])
    assert p.returncode==2 and "unknown suite: "+target in p.stdout
failures=[]
results={}
for name in (blur,updates):
    requested=sp.check_output(python+[str(tool),name,"--submodules"],text=True).splitlines()
    print(name,"needs",requested)
    assert requested==[]
    p=capture(python+[str(tool),name,"--prefix",shlex.join(prefix)])
    for line in p.stdout.splitlines():
        if len(line)<550 and any(x in line for x in ["error:", " failed (", " skipped (", "Build complete!", "| "+name+" |"," covers ", "Swift version"]):print(line)
    if p.returncode:
        print(p.stdout[-1800:])
        failures.append(name)
        continue
    actual=report(scratch/(name+".xml"))
    assert actual==expected(name),(expected(name)-actual,actual-expected(name))
    print("Isolated",name,len(actual),"match source",sorted(actual))
    results[name]=actual
    if name==updates:
        probes=[f for f in (scratch/name).rglob("AppUpdatesProbe"+(".exe" if windows else "")) if f.is_file()]
        print("Found update probe",probes)
        assert probes
full=root/"whole.xml"
cmd=[*prefix,"swift","test","--enable-swift-testing","--package-path",str(package),"--scratch-path",str(root/".build"/"full-foundation"),*defaults["ALLOW_NEWER_VISUAL_STUDIO"],*defaults["ONE_AT_A_TIME"],"--xunit-output",str(full),"--verbose"]
print("Whole package",cmd)
p=capture(cmd)
for line in p.stdout.splitlines():
    if len(line)<550 and any(x in line for x in ["error:", " failed (", " skipped (", "Build complete!", "Test run with"]):print(line)
if p.returncode:print(p.stdout[-1800:])
p.check_returncode()
whole=report(full)
print("Whole package names", sorted(whole))
other=expected("FoundationUtilsTests")
assert whole==expected(updates)|expected(blur)|other,(whole-(expected(updates)|expected(blur)|other),(expected(updates)|expected(blur)|other)-whole)
assert not failures,failures
assert whole-other==results[updates]|results[blur]
print("All new names match the whole package",len(whole),"passed, zero skipped")
sp.run(["git","diff","--exit-code","HEAD","--","tools","packages"],check=True)
sp.run(["git","-c","url.https://github.com/.insteadOf=git@github.com:","submodule","update","--init","--depth","1","--","packages/Loom"],check=True)
sp.run(python+["-m","unittest","tools.tests.test_linux_parsers"],check=True)
