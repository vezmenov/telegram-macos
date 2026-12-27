from pathlib import Path
import os, re, runpy, shlex, sys, subprocess as sp
from xml.etree import ElementTree as ET

root=Path.cwd()
windows=sys.platform=="win32"
platform="windows" if windows else "linux"
assert not os.environ.get("TELEGRAM_ENGINE")
script=root/"tools/test-linux-parsers"
tool=runpy.run_path(str(script))
prior=root/"tools/original-parsers"
prior.write_bytes(sp.check_output(["git","show","6b4c01f13:tools/test-linux-parsers"]))
prefix=[] if windows else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--env","TELEGRAM_ENGINE","--volume",f"{root}:{root}","--workdir",str(root),os.environ["SWIFT_IMAGE"]]
python=[sys.executable,"-X","utf8","-Bu"]
scratch=root/".build"/(platform+"-parsers")
exported=dict(os.environ,TELEGRAM_ENGINE=str(root/"engine not staged"))
print("TELEGRAM_ENGINE",exported["TELEGRAM_ENGINE"])
controls="MediaPlaybackControlsTests"
shortcuts="BrowserShortcutTests"
find="BrowserFindTests"
testdirs=root/"packages/WebAppUI/Tests"
files={controls:[root/"packages/TelegramMedia/Tests/TelegramMediaTests/AudioPlayerCore"/file for file in ("WindowsPlaybackOwnerTests.swift","MediaPlaybackControlCenterTests.swift")],shortcuts:list((testdirs/"WebAppUITests/Portable").glob("*.swift")),find:list((testdirs/"BrowserFindTests").glob("*.swift"))}
expected={key:sorted(n for p in paths for n in re.findall(r"\bfunc (test\w+)\(",p.read_text(encoding="utf-8"))) for key,paths in files.items()}
print("Expected names", {k:len(v) for k,v in expected.items()})
assert [len(expected[key]) for key in (controls,shortcuts,find)]==[11,12,6]
def run(runner,*suites,engine=True,options=()):
    print(runner.name,suites,"engine exported",engine,options)
    p=sp.run([*python,str(runner),*suites,"--prefix",shlex.join(prefix),*options],env=exported if engine else None,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
    print("exit",p.returncode)
    lines=[line for line in p.stdout.splitlines() if len(line)<510 and ("error:" in line or " is not a test target" in line or "is missing with" in line or "Build complete!" in line or "Tests covers" in line or "Swift version" in line or " failed (" in line or " skipped (" in line or line.startswith("| ") and "Tests |" in line)]
    print("\n".join(lines[-20:]))
    return p
def reports(name):
    cases=[c for p in tool["reports"](scratch/(name+".xml")) if p.exists() for c in ET.parse(p).iter("testcase")]
    names=sorted(c.get("name") for c in cases)
    print("Report",name,len(names),"unsuccessful",[(c.get("name"),c[0].tag) for c in cases if len(c)])
    assert all(len(c)==0 for c in cases)
    assert names==expected[name],(name,set(names)^set(expected[name]))
    return names
def modules(runner,name):
    return sp.check_output(python+[str(runner),name,"--submodules"],env=exported,text=True).splitlines()
assert not (root/"packages/Loom/Package.swift").is_file()
for name,package in ((controls,"TelegramMedia"),(shortcuts,"WebAppUI")):
    p=run(prior,name)
    assert p.returncode==1 and name+" is not a test target of "+package in p.stdout
    print(name,"previous and current submodules",modules(prior,name),modules(script,name))
    assert modules(prior,name)==[]
    assert modules(script,name)==(["packages/Loom"] if name==shortcuts else [])
p=run(prior,shortcuts,engine=False)
print("Original without Loom",p.returncode)
if p.returncode:
    assert "Loom" in p.stdout and "error:" in p.stdout,p.stdout[-1250:]
p=run(script,shortcuts)
assert p.returncode==1 and "git submodule update --init -- packages/Loom" in p.stdout,p.stdout[-700:]
p=run(script,controls)
assert p.returncode==0 and p.stdout.count("is missing with TELEGRAM_ENGINE set")==1,p.stdout[-1100:]
results={controls:reports(controls)}
sp.run(["git","-c","url.https://github.com/.insteadOf=git@github.com:","submodule","update","--init","--depth","1","--","packages/Loom"],check=True)
p=run(script,shortcuts,find)
assert p.returncode==0 and p.stdout.count("is missing with TELEGRAM_ENGINE set")==1,p.stdout[-1400:]
assert shortcuts+" is missing with TELEGRAM_ENGINE set" in p.stdout
results.update({s:reports(s) for s in (shortcuts,find)})
for name in (controls,shortcuts,find):
    print("Isolated",name,results[name])
    p=run(prior,name,engine=False)
    assert p.returncode==0,p.stdout[-1100:]
    assert reports(name)==results[name]
print("All 29 cases agree with the original command without the engine, zero skipped")
for runner in (prior,script):
    print("Four shard submodule lists",runner.name)
    mods=[sp.check_output(python+[str(runner),"--submodules","--shards","4","--shard",str(n)],text=True).splitlines() for n in range(1,5)]
    print(mods)
    if runner==prior: first=mods
    else: assert mods==first
manifest,env=tool["suite_manifest"](root/"packages/WebAppUI","NoSuchTests",scratch,prefix,exported)
try: tool["closure"](manifest,"NoSuchTests",platform)
except SystemExit as error:
    print("Still missing:",error)
    assert str(error)=="NoSuchTests is not a test target of WebAppUI"
else: raise AssertionError("ignored missing suite")
manifest,env=tool["suite_manifest"](root/"packages/WebAppUI",find,scratch,prefix,exported)
assert env==exported and "TELEGRAM_ENGINE" in env
assert "BrowserShortcutTests" not in [t["name"] for t in manifest["targets"]]
print("Existing target keeps the engine manifest")
sp.run(python+["-m","unittest","tools.tests.test_linux_parsers"],check=True)
sp.run(["git","diff","--exit-code","HEAD","--","tools","packages"],check=True)
