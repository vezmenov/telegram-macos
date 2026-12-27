from pathlib import Path
from xml.etree import ElementTree as ET
import os, runpy, subprocess as sp, sys, struct

root=Path.cwd()
tool=runpy.run_path("tools/test-linux-parsers")
suite="CodeHighlightCoreTests"
test="testEveryLanguageReadsEverySnippet"
entry=next(t for t in tool["SUITES"] if t["suite"]==suite)
manifest=root/"packages/TelegramXPC/Package.swift"
tip=manifest.read_bytes()
old=sp.check_output(["git","show","HEAD~2:packages/TelegramXPC/Package.swift"])
assert sys.platform=="win32" and "WIDGET_SANDBOX_DEBUG_UNOPTIMIZED" not in os.environ
sp.run(["swift","--version"],check=True)
if len(sys.argv)>1:
    path=root/".build"/sys.argv[1]
    path.mkdir(parents=True,exist_ok=True)
    spec=dict(entry,optimized=sys.argv[1]=="release")
    print("Selected",spec)
    targets,count,result=tool["run"](spec,path,[])
    print("Result",targets,count,result)
    sys.exit(0 if result=="passed" else 1)

try:
    expected=None
    for step in ["before","after","release"]:
        manifest.write_bytes(old if step=="before" else tip)
        base=root/".build"/step
        p=sp.run([sys.executable,"-X","utf8","-IBu",__file__,step],stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace")
        print("Run",step,p.returncode)
        for l in p.stdout.splitlines():
            if any(key in l for key in ["Selected {","Build complete!","Result [","error:","Assertion failed","Exception Code:","Stack dump:","exit code","failed (","Test Case 'HighlightLanguagesTests.testEveryLanguageReadsEverySnippet'"]) and len(l)<900:
                print(l)
        cases=list(ET.parse(base/(suite+".xml")).iter("testcase"))
        names=sorted(c.get("name") for c in cases)
        failed=[c.get("name") for c in cases if any(c.find(key) is not None for key in ["failure","skipped","error"])]
        print(step,"XML",len(cases),"unsuccessful",failed)
        if expected is None: expected=names
        assert names==expected and len(names)==19 and test in names
        for f in base.rglob("*"):
            if not f.is_file() or f.suffix.lower() not in (".exe",".xctest") or 'test' not in f.name.lower():
                continue
            with f.open("rb") as stream:
                if stream.read(2)!=b"MZ": continue
                stream.seek(60)
                offset=int.from_bytes(stream.read(4),"little")
                stream.seek(offset)
                if stream.read(4)!=b"PE\0\0": continue
                stream.seek(offset+24+72)
                stack=int.from_bytes(stream.read(8),"little")
                print(step,"test executable",f.name,"stack reserve",stack)
            if step!="release":
                direct=sp.run([str(f),"HighlightLanguagesTests/"+test],cwd=f.parent,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,encoding="utf-8",errors="replace",timeout=125)
                print("direct",f.name,hex(direct.returncode & 0xffffffff),direct.stdout[:580])
        if step=="before":
            assert p.returncode!=0 and failed==[test]
        else:
            assert p.returncode==0 and not failed
finally:
    manifest.write_bytes(tip)
sp.run(["git","diff","--exit-code","--","packages","third-party","tools","submodules"],check=True)
