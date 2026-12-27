from pathlib import Path
import shutil
import subprocess as sp
import sys
import xml.etree.ElementTree as ET

mode=sys.argv[1]
if mode.startswith("selection-"):
    selections=[sp.check_output([sys.executable,"tools/test-linux-parsers","--submodules","--shard",str(i),"--shards","4"]) for i in range(1,5)]
    print("Shard submodules",mode,selections)
    state=Path("selected.txt")
    if mode=="selection-before":
        state.write_text(repr(selections))
    else:
        assert state.read_text()==repr(selections)
elif mode=="scripts":
    print("resolved bash",shutil.which("bash"),flush=True)
    for project in ("tlottie","loom-media"):
        path=Path("core-xprojects",project,"build.sh").resolve()
        sp.run(["bash","-n",str(path)],check=True)
        result=sp.check_output(["bash","-c",'set -e; test -f "$1"; uname -s; command -v cargo; command -v rustup',"check",str(path)])
        print(project, result)
        assert result.startswith((b"MINGW",b"MSYS"))
else:
    platform="linux" if mode=="linux" else "windows"
    cases=list(ET.parse(Path(".build",platform+"-parsers","ZipArchiveTests.xml")).iter("testcase"))
    names=sorted(case.get("name") for case in cases)
    failed=sorted(c.get("name") for c in cases if any(c.find(t) is not None for t in ("failure","error")))
    skips=[c.get("name") for c in cases if c.find("skipped") is not None]
    print("RESULT",mode,"cases",len(cases),"failures",failed,"XML skips",skips)
    assert len(set(names))==len(cases)==20 and not skips
    if mode=="pwsh":
        Path("cases.txt").write_text(repr(names))
    elif mode!="linux":
        assert repr(names)==Path("cases.txt").read_text()
    assert failed==(["testADriveWithAClosedSystemFolderIsPacked","testAFolderThatCannotBeListedFailsWhereverItIsAndLeavesNoArchive","testClosedSystemFoldersAreLeftOutAtTheRootOfAVolumeOnly"] if mode=="bash" else [])
