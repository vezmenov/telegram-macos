from pathlib import Path
import json, os, re, shlex, subprocess as sp, sys
from xml.etree import ElementTree as ET

root = Path.cwd()
old = sys.argv[1] == "before"
windows = sys.platform == "win32"
platform = "windows" if windows else "linux"
assert "WIDGET_SANDBOX_DEBUG_UNOPTIMIZED" not in os.environ
prefix = [] if windows else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--volume",f"{root}:{root}","--workdir",str(root),os.environ["SWIFT_IMAGE"]]
scratch = root/".build"/(platform+"-packages")/"TelegramXPC"
package = root/"packages/TelegramXPC"
assert not scratch.exists()
sp.run([sys.executable,"-X","utf8","-B","-m","unittest","tools.tests.test_linux_packages"],check=True)

def build(with_widget):
    manifest = json.loads(sp.check_output([*prefix,"swift","package","--package-path",str(package),"--manifest-cache","none","dump-package"]))
    names = {t["name"] for t in manifest["targets"]}
    expected = {"WidgetEngineXPC","WidgetEngineXPCTests"}
    print("Widget targets",sorted(expected & names))
    assert expected & names == (expected if with_widget else set())
    result=sp.run([sys.executable,"-X","utf8","-Bu","tools/test-linux-packages","TelegramXPC","--prefix",shlex.join(prefix)],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
    out=result.stdout
    print("Build status",sys.argv[1],"sandbox",with_widget,"exit",result.returncode)
    hit=[l for l in out.splitlines() if any(token in l for token in ["Swift version", "SKIPPED in TelegramXPC","| TelegramXPC |","of 1 packages build whole","- TelegramXPC:","Build complete!","error:","Assertion failed","Stack dump:","Running pass","exception code","Please submit a bug report"])]
    for l in hit[:23]:print(l[:360])
    if result.returncode:
        print(out[-1700:])
        if old and with_widget and windows and any(t in out for t in ("Assertion failed", "Stack dump:", "Please submit a bug report", "signal 6")):
            print("Observed compiler failure before the change")
            return
        result.check_returncode()
    files=[f.name for f in scratch.rglob("*") if f.is_file()]
    helpers=["AudioDecodeService","CodeHighlightService","LottieRenderService"]
    print("Helper executables",[f for f in files if f in helpers or f.removesuffix(".exe") in helpers])
    assert all(f+(".exe" if windows else "") in files for f in helpers)
    print("WidgetEngineXPC.swiftmodule present", "WidgetEngineXPC.swiftmodule" in files)
    assert ("WidgetEngineXPC.swiftmodule" in files) == with_widget
    if old:
        assert "1 of 1 packages build whole." in out and "- TelegramXPC:" in out
    elif with_widget:
        assert "1 of 1 packages build whole." in out and "- TelegramXPC:" not in out
    else:
        assert "0 of 1 packages build whole." in out and "SKIPPED in TelegramXPC:" in out

build(False)
if old:
    scratch.rename(scratch.with_name("before-no-sandbox"))
sp.run(["git","-c","url.https://github.com/.insteadOf=git@github.com:","submodule","update","--init","--depth","1","--","third-party/widget-sandbox"],check=True)
build(True)
sp.run(["git","diff","--exit-code","--","packages","third-party","tools","submodules"],check=True)
if not windows and not old:
    report = root/"all-linux-xpc.xml"
    p=sp.run([*prefix,"swift","test","--package-path",str(package),"--scratch-path",str(scratch),"--enable-swift-testing","--parallel","--num-workers","1","--xunit-output",str(report),"--verbose"],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
    for line in p.stdout.splitlines():
        if len(line)<550 and any(x in line for x in ["error:", " failed (", " skipped (", "Build complete!", "testEveryLanguageReadsEverySnippet' passed", "testLiveHelperReportedDeathOwnershipReleaseAndTimeoutCancellation' passed","Test run with 3 tests"]):print(line)
    cases=[c for f in root.glob("all-linux-xpc*.xml") for c in ET.parse(f).iter("testcase")]
    for c in cases: print("case",c.get("classname"),c.get("name"))
    bad=[(c.get("name"),c[0].tag) for c in cases if len(c)]
    print("Linux package XML",len(cases),"unsuccessful",bad)
    if p.returncode:print(p.stdout[-1800:])
    p.check_returncode()
    assert len(cases)>=138 and not bad
