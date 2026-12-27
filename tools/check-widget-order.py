from pathlib import Path
from xml.etree import ElementTree as ET
import os,sys,runpy,shlex,shutil,subprocess as sp
from contextlib import ExitStack
root=Path.cwd()
tool=runpy.run_path("tools/test-linux-parsers")
windows=sys.platform=="win32"
platform="windows" if windows else "linux"
prefix=[] if windows else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--volume",f"{root}:{root}","--workdir",str(root),os.environ["SWIFT_IMAGE"]]
suite="WidgetEngineXPCTests"
problem="testLiveHelperReportedDeathOwnershipReleaseAndTimeoutCancellation"
package=root/"packages/TelegramXPC"
entry=next(e for e in tool["SUITES"] if e["suite"]==suite)
scratch=root/".build"/(platform+"-parsers")
cmd=[sys.executable,"-X","utf8","-IBu","tools/test-linux-parsers",suite,"--prefix",shlex.join(prefix)]
sp.run(cmd,check=True)
def checked(report):
    cases=[c for f in tool["reports"](report) if f.exists() for c in ET.parse(f).iter("testcase")]
    names=sorted(c.get("name") for c in cases if not len(c))
    assert len(names)==len(cases)==len(set(names))==10 and problem in names
    return names
expected=checked(scratch/(suite+".xml"))
print("initial",expected)
desc=tool["described"](package,scratch,prefix)
with ExitStack() as stack:
    copy=tool["sibling_keeping_relative_paths"](package,stack)
    shutil.copytree(package,copy,dirs_exist_ok=True,ignore=shutil.ignore_patterns(".build"),ignore_dangling_symlinks=True)
    (copy/"Package.swift").write_text(tool["portable_manifest"]((package/"Package.swift").read_text(encoding="utf-8"),*tool["closure"](desc,suite,platform)),encoding="utf-8")
    env=dict(os.environ,WIDGET_SANDBOX_DEBUG_UNOPTIMIZED="1") if windows else None
    def run(label,build=False):
        report=scratch/(label+".xml")
        assert not report.exists()
        cmd=[*prefix,"swift","test","--enable-swift-testing","--package-path",str(copy),"--scratch-path",str(scratch/suite),*(tool["OPTIMIZED"] if entry.get("optimized",True) else []),*tool["ALLOW_NEWER_VISUAL_STUDIO"],*tool["ONE_AT_A_TIME"],"--xunit-output",str(report),"--verbose"]
        if not build: cmd.append("--skip-build")
        p=sp.run(cmd,env=env,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
        for l in p.stdout.splitlines():
            if len(l)<620 and any(t in l for t in ["error:", " failed (","skipped (","Index out of range","Forced acceptance",problem+"' passed","Build complete!"]):
                print(l)
        if p.returncode: print(p.stdout[-1400:])
        p.check_returncode()
        assert checked(report)==expected
        print(label,"10 tests passed")
    for n in range(1,6):run("repeat"+str(n))
    path=copy/"Tests/WidgetEngineXPCTests/WidgetEngineTeardownTests.swift"
    lines=path.read_text(encoding="utf-8").splitlines(True)
    for var,needle in [("index","let channel = WidgetEngineXPCChannel(channels: helper.rig.channels"),("idx","let ch = WidgetEngineXPCChannel(channels: helper.rig.channels")]:
        i,=[i for i,l in enumerate(lines) if needle in l]
        lines.insert(i+1, f'        pumpMain {{ self.helper.count > {var} }}\n        XCTAssertEqual(helper.count, {var} + 1)\n        print("Forced acceptance before attach: {var}", {var}, helper.count)\n')
    path.write_text(''.join(lines),encoding="utf-8")
    run('accepted-first',build=True)
sp.run(["git","diff","--exit-code","--","packages","third-party","tools"],check=True)
