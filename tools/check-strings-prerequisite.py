from pathlib import Path
import os,json,re,runpy,shlex,sys,subprocess as sp
from xml.etree import ElementTree as ET
root=Path.cwd()
windows=sys.platform=="win32"
platform="windows" if windows else "linux"
assert not os.environ.get("TELEGRAM_ENGINE")
script=root/"tools/test-linux-parsers"
prior=script.with_name("prior-runner")
prior.write_bytes(sp.check_output(["git","show","e0e294a87:tools/test-linux-parsers"]))
tool=runpy.run_path(str(script))
original=runpy.run_path(str(prior))
prefix=[] if windows else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--volume",f"{root}:{root}","--workdir",str(root),os.environ["SWIFT_IMAGE"]]
python=[sys.executable,"-X","utf8","-Bu"]
scratch=root/".build"/(platform+"-parsers")
folders={"SettingsUIAccountResetTests":"SettingsUI/Tests/SettingsUIAccountResetTests/SearchRouting","BrowserShortcutTests":"WebAppUI/Tests/WebAppUITests/Portable","ColorPaletteTests":"ColorPalette/Tests/ColorPaletteTests"}
def cmd(runner,*args):
    return [*python,str(runner),*args]
def modules(runner,*args):
    return sp.check_output(cmd(runner,*args,'--submodules'),text=True).splitlines()
def run(runner,name):
    result=sp.run(cmd(runner,name,'--prefix',shlex.join(prefix)),stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
    print(runner.name,name,"exit",result.returncode)
    for line in result.stdout.splitlines():
        if len(line)<620 and any(t in line for t in ('Swift version','error:','git submodule update','Build complete!',' failed (',' skipped (','| '+name+' |','Tests covers')):print(line)
    return result
assert not (root/"packages/Loom/Package.swift").is_file()
assert [dict(s,submodules=[]) if s["suite"] in folders else s for s in tool["SUITES"]]==original["SUITES"]
for i in range(1,5):
    args=['--shards','4','--shard',str(i)]
    assert modules(prior,*args)==modules(script,*args)
    print("Shard",i,"unchanged",modules(script,*args))
for name in folders:
    print(name,"before",modules(prior,name),"after",modules(script,name))
    assert modules(prior,name)==[] and modules(script,name)==["packages/Loom"]
    before=run(prior,name)
    assert before.returncode==1 and any("error:" in line and "Loom" in line for line in before.stdout.splitlines()),before.stdout[-900:]
    early=run(script,name)
    assert early.returncode==1 and "git submodule update --init -- packages/Loom" in early.stdout and "Swift version" not in early.stdout
for control in ("SettingsStateTests","BrowserFindTests"):
    if any(entry["suite"]==control for entry in tool["SUITES"]):
        assert modules(script,control)==modules(prior,control)==[]
        print(control,"still needs no submodule")
required=modules(script,*folders)
assert required==["packages/Loom"]
print("Fetching only",required)
sp.run(["git","-c","url.https://github.com/.insteadOf=git@github.com:","submodule","update","--init","--depth","1","--",*required],check=True)
sp.run(python+["-m","unittest","-v","tools.tests.test_linux_parsers"],check=True)
skipname="testAPaletteOnAShareIsImported"
total=0
for name,subdir in folders.items():
    expected=sorted(n for p in (root/"packages"/subdir).glob("*.swift") for n in re.findall(r"\bfunc (test\w+)\(",p.read_text(encoding="utf-8")) if n!=skipname or windows)
    assert len(expected)=={"ColorPaletteTests":54 if windows else 53,"BrowserShortcutTests":12,"SettingsUIAccountResetTests":1}[name]
    p=run(script,name)
    assert p.returncode==0,p.stdout[-1200:]
    cases=[c for f in tool["reports"](scratch/(name+".xml")) if f.exists() for c in ET.parse(f).iter("testcase")]
    names=sorted(c.get("name") for c in cases)
    print("XML",name,len(names),"with result elements",[(c.get("name"),c[0].tag) for c in cases if len(c)])
    assert names==expected,(set(names)^set(expected),len(names))
    assert all(not len(c) or (windows and c.get("name")==skipname and c[0].tag=="skipped") for c in cases)
    count=tool["executed"](scratch/(name+".xml"),p.stdout.encode().splitlines())
    if count!=len(names):
        assert windows and name=="ColorPaletteTests" and count==len(names)-1
        assert any(skipname in l and " skipped (" in l for l in p.stdout.splitlines()) or any(c.get("name")==skipname and c.find("skipped") is not None for c in cases)
    print("Verified",name,count,"executed out of",len(names),"names",names)
    total+=count
print("Total executed",total)
sp.run(["git","diff","--exit-code","HEAD","--","tools","packages"],check=True)
