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
    new=listed.read_bytes()
    try:
        listed.write_bytes(sp.check_output(["git","show","HEAD~3:tools/test-linux-packages.json"]))
        build("before-clean",False,True)
    finally:
        listed.write_bytes(new)
    build("after-clean",False,False)
    fetch("packages/Loom")
    build("after-loom",False,False)
    fetch("third-party/widget-sandbox")
    try:
        build("after-both",True,True)
    except (sp.CalledProcessError,AssertionError):
        for label,folder in (("original-clean",scratch.parent/"OriginalWidgets"), ("short-clean",Path(os.environ["RUNNER_TEMP"])/"w")):
            print("Independent clean build:", label, folder, flush=True)
            result=sp.run([*swift,"build","--package-path",str(package),"--scratch-path",str(folder),*flags])
            print(label, "status", result.returncode, "client",list(folder.rglob("WidgetRenderXPC.swiftmodule")),flush=True)
        raise
    build("after-warm",True,True)
    sp.run(["git","diff","--exit-code","--","packages","third-party","tools"],check=True)
else:
    report = scratch/"widget.xml"
    test = sp.run([*swift,"test","--enable-swift-testing",*paths,*flags,"--parallel","--num-workers","1","--xunit-output",str(report),"--verbose"],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
    for line in test.stdout.splitlines():
        if "Test Case 'WidgetHelperProcessTests." in line or " skipped (" in line or " error:" in line or "Build complete!" in line:
            print(line[:650])
    if test.returncode:
        print(test.stdout[-3100:])
        test.check_returncode()
    cases=[(t.get("classname",""),t.get("name")) for path in scratch.glob("widget*.xml") for t in ET.parse(path).iter("testcase")]
    print("XML count",len(cases),"process tests",[(c,t) for c,t in cases if "WidgetHelperProcessTests" in c])
    assert len([c for c,t in cases if "WidgetHelperProcessTests" in c])==6
