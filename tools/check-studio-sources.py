from pathlib import Path
import os, re, runpy, shlex, subprocess as sp, sys
from xml.etree import ElementTree as ET

root = Path.cwd()
win = sys.platform == "win32"
platform = "windows" if win else "linux"
assert not os.getenv("TELEGRAM_ENGINE")
script = root/"tools/test-linux-parsers"
prior = script.with_name("prior-studio-runner")
prior.write_bytes(sp.check_output(["git","show","951954f84:tools/test-linux-parsers"]))
original = runpy.run_path(str(prior))
tool = runpy.run_path(str(script))
suite = "AssistantStudioTests"
scratch = root/".build"/(platform+"-parsers")
python = [sys.executable,"-X","utf8","-Bu"]
def modules(runner,*args):
    return sp.check_output([*python,str(runner),*args,"--submodules"],text=True).splitlines()
def run(runner,image=None):
    prefix=[] if win else ["docker","run","--rm","--network","none","--user",f"{os.getuid()}:{os.getgid()}","--env","HOME=/tmp","--volume",f"{root}:{root}","--workdir",str(root),image or os.environ["SWIFT_IMAGE"]]
    result = sp.run([*python,str(runner),suite,"--prefix",shlex.join(prefix)],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
    print(runner.name,image or platform,"exit",result.returncode)
    lines = result.stdout.splitlines()
    hits = [l for l in lines if len(l)<1100 and any(t in l for t in ("Swift version","error:","git submodule update","Build complete!"," failed ("," skipped (","| "+suite+" |","Tests covers", "python3:", "fatal error:", "Assertion failed", "Stack dump:", "GuestAddons", "no such file or directory", "No such file or directory"))]
    for l in dict.fromkeys(hits[:40]+hits[-15:]): print(l[:430])
    if result.returncode: print(result.stdout[-1250:])
    return result

assert [dict(s,submodules=[]) if s["suite"]==suite else s for s in tool["SUITES"]]==original["SUITES"]
assert modules(prior,suite)==[]
required=modules(script,suite)
print("Before [] after",required)
assert required==["packages/Loom","tools/agent-harness"]
assert modules(script,"StudioCoreTests")==modules(prior,"StudioCoreTests")==["packages/Loom"]
different=[]
for i in range(1,5):
    args=["--shards","4","--shard",str(i)]
    old,new=map(lambda r:modules(r,*args),(prior,script))
    if old!=new:
        print("Shard",i,"before",old,"after",new)
        different.append(i)
        assert sorted(old+["tools/agent-harness"])==new
assert len(different)==1
before=run(prior)
assert before.returncode==1 and any("error:" in line and "Loom" in line for line in before.stdout.splitlines())
early=run(script)
assert early.returncode==1 and "git submodule update --init -- packages/Loom tools/agent-harness" in early.stdout and "Swift version" not in early.stdout
for submodule in required:
    sp.run(["git","-c","url.https://github.com/.insteadOf=git@github.com:","submodule","update","--init","--depth","1","--",submodule],check=True)
    if submodule=="packages/Loom":
        half=run(script)
        assert half.returncode==1 and "git submodule update --init -- tools/agent-harness" in half.stdout and "Swift version" not in half.stdout
sp.run(["git","submodule","status",*required],check=True)
sp.run([*python,"-m","unittest","tools.tests.test_linux_parsers"],check=True)
assert (root/"tools/agent-harness/Sources/HarnessCore/GuestAddons.generated.swift").is_file()
assert (root/"tools/agent-harness/docs/assistant-capability-guide.md").is_file()
result=run(script)
if not win and result.returncode and "python3" in result.stdout and ("No such file" in result.stdout or "not found" in result.stdout or "no such file" in result.stdout or "doesn't exist" in result.stdout or "No such process" in result.stdout):
    print("Retry with python3 in the same pinned Swift image")
    sp.run(["docker","build","--tag","swift-with-python","-"],input="FROM "+os.environ["SWIFT_IMAGE"]+"\nRUN apt-get update && apt-get install -y --no-install-recommends python3\n",text=True,check=True)
    result=run(script,"swift-with-python")
reports = tool["reports"](scratch/(suite+".xml"))
cases = [c for f in reports if f.exists() for c in ET.parse(f).iter("testcase")]
for c in cases: print("case",c.get("classname"),c.get("name"),[node.tag for node in c])
result.check_returncode()
folder = root/"packages/AssistantStudio/Tests/AssistantStudioTests"
expected = sorted(n for p in folder.rglob("*.swift") if p.name not in ("FailureTests.swift","LoomDeveloperEditorTests.swift") for n in re.findall(r"\bfunc (test\w+)\(",p.read_text(encoding="utf-8")) if n!="testAgentWritesBecomeTheOpenDraftUntilApplied")
names = sorted(c.get("name") for c in cases)
print("Expected",len(expected),"reported",len(names),"diff",sorted(set(expected)^set(names)))
assert names==expected and len(names)==47
key="testHarnessGuideIsGeneratedFromTheCurrentCode"
assert key in names and not any(len(c) for c in cases if c.get("name")==key)
assert not any(key in line and " skipped (" in line for line in result.stdout.splitlines())
count=tool["executed"](reports[0],result.stdout.encode().splitlines())
print("Verified",key,"executed. Total",count,"of",len(names))
assert count>0 and all(not len(c) or c[0].tag=="skipped" for c in cases)
sp.run(["git","diff","--exit-code","HEAD","--","tools","packages"],check=True)
