import os, sys, re, shlex, json, subprocess as sp
from pathlib import Path
import xml.etree.ElementTree as ET

root = Path.cwd()
windows = sys.platform == "win32"
platform = "windows" if windows else "linux"
prefix = [] if windows else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--volume",f"{root}:{root}","--workdir",str(root),os.environ["SWIFT_IMAGE"]]
package = root / "packages/WidgetRenderXPC"
scratch = root / ".build" / (platform+"-packages") / package.name
listed = root / "tools/test-linux-packages.json"
flags = ["-Xcxx", "-D_ALLOW_COMPILER_AND_STL_VERSION_MISMATCH", "--disable-index-store"] if windows else []
paths = ["--package-path",str(package),"--scratch-path",str(scratch)]
required = {"WidgetRenderXPC","WidgetRenderProcessTests","WidgetServiceProbe"}
swift = [*prefix,"swift"]

def fetch(module):
    sp.run(["git","-c","url.https://github.com/.insteadOf=git@github.com:","submodule","update","--init","--depth","1","--",module],check=True)
    sp.run(["git","submodule","status",module],check=True)

def build(label, expected, whole):
    manifest = json.loads(sp.check_output([*swift,"package","--manifest-cache","none",*paths,"dump-package"]))
    names = {t["name"] for t in manifest["targets"]}
    print(label, "targets", sorted(names),flush=True)
    assert (required & names) == (required if expected else set())
    result=sp.run([sys.executable,"-X","utf8","-IB","tools/test-linux-packages",package.name,"--prefix",shlex.join(prefix)],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
    if result.returncode:
        print(result.stdout)
        result.check_returncode()
    for line in result.stdout.splitlines():
        if line.startswith(("| WidgetRenderXPC", "SKIPPED in WidgetRenderXPC", "Swift version", "Build complete")) or "of 1 packages build whole." in line:
            print(label,line)
    modules=[p for p in scratch.rglob("WidgetRenderXPC.swiftmodule") if p.is_file()]
    print(label,"client",modules)
    if expected and not modules:
        print(result.stdout[-3600:])
        print("modules:",[str(p.relative_to(scratch)) for p in scratch.rglob("*.swiftmodule")][:25])
    assert bool(modules)==expected
    assert (str(int(whole))+" of 1 packages build whole.") in result.stdout
    assert ("SKIPPED in WidgetRenderXPC" in result.stdout) != whole

if len(sys.argv)==1:
    assert "WIDGET_SANDBOX_DEBUG_UNOPTIMIZED" not in os.environ
    new=listed.read_bytes()
    try:
        listed.write_bytes(sp.check_output(["git","show","HEAD~4:tools/test-linux-packages.json"]))
        build("before-clean",False,True)
    finally:
        listed.write_bytes(new)
    build("after-clean",False,False)
    fetch("packages/Loom")
    build("after-loom",False,False)
    fetch("third-party/widget-sandbox")
    build("after-both",True,True)
    build("after-warm",True,True)
    sp.run(["git","diff","--exit-code","--","packages","third-party","tools"],check=True)
else:
    if windows:
        os.environ["WIDGET_SANDBOX_DEBUG_UNOPTIMIZED"]="1"
    def run_tests(label,extra):
        report = scratch/(label+".xml")
        args = [*swift,"test","--enable-swift-testing","--manifest-cache","none","--disable-build-manifest-caching",*paths,*extra,"--parallel","--num-workers","1","--xunit-output",str(report),"--verbose"]
        test = sp.run(args,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
        for line in test.stdout.splitlines():
            if any(p in line for p in ["Test Case 'WidgetHelperProcessTests."," skipped (","error:","Build complete!", "Assertion failed", "Exception Code:","Stack dump", "While running pass"]):
                print(label,line[:650])
        print(label,"exit",test.returncode,"tail",test.stdout[-1300:])
        if test.returncode:
            test.check_returncode()
        reports=list(scratch.glob(label+"*.xml"))
        print(label, "reports",reports)
        cases=[(t.get("classname",""),t.get("name")) for path in reports for t in ET.parse(path).iter("testcase")]
        helpers=[(c,t) for c,t in cases if "WidgetHelperProcessTests" in c]
        print(label,"XML count",len(cases),"process tests",len(helpers))
        outcomes=[l for l in test.stdout.splitlines() if l.startswith("Test Case '") and " passed (" in l]
        print(label, "passed",len(outcomes),"process tests passed",sum("WidgetHelperProcessTests" in l for l in outcomes))
        return len(cases),len(helpers),len(outcomes)
    run_tests("without-index",flags)
    counts=run_tests("with-index",[v for v in flags if v!="--disable-index-store"])
    assert counts[0]>0 and counts[1]==6 and counts[0]==counts[2],counts
